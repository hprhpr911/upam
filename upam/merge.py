"""Offline merge of two quiescent UPAM copies into a new store."""
from __future__ import annotations

import os
from pathlib import Path
import shutil
import tempfile

from .core import SIGNPOST, Store


def _index(store: Store) -> dict[str, dict]:
    if not (store.root / ".upam" / "config.json").is_file():
        raise ValueError(f"not a UPAM store: {store.root}")
    for path in store.root.rglob("*"):
        if path.is_symlink() or not (path.is_file() or path.is_dir()):
            raise ValueError(f"unsupported file: {path}")
    rows = {}
    for row in store.records():
        if not isinstance(row, dict) or row.get("type") not in ("note", "link"):
            raise ValueError("unsupported manifest record")
        key = row.get("id")
        if not isinstance(key, str) or not key or key in rows:
            raise ValueError(f"invalid or duplicate record ID: {key}")
        if row["type"] == "note":
            if any(c in key for c in "/\\:") or row.get("blob") != f"blobs/{key}.bin":
                raise ValueError(f"unexpected blob path for {key}")
        rows[key] = row
    store.verify()
    return rows


def _documents(store: Store) -> dict[Path, Path]:
    return {
        path.relative_to(store.root): path
        for folder in ("共识", "整理者")
        for path in (store.root / folder).rglob("*.md") if path.is_file()
    }


def merge(base: Store, incoming: Store, dest: str | os.PathLike | None = None) -> dict:
    """Preview when dest is omitted. Publish a verified copy only after all checks."""
    if base.root in incoming.root.parents or incoming.root in base.root.parents:
        raise ValueError("stores must not be nested")
    existing = _index(base)
    incoming_rows = _index(incoming)
    additions = []
    for key, row in incoming_rows.items():
        if key in existing:
            if existing[key] != row:
                raise ValueError(f"record conflict: {key}")
            continue
        if row["type"] == "note" and (base.root / "留言" / row["blob"]).exists():
            raise ValueError(f"blob already exists: {key}")
        additions.append(row)

    docs = _documents(incoming)
    for rel in (Path(SIGNPOST), Path(".upam/config.json")):
        docs[rel] = incoming.root / rel
    new_docs = {}
    for rel, path in docs.items():
        current = base.root / rel
        if not current.exists():
            new_docs[rel] = path
        elif current.read_bytes() != path.read_bytes():
            raise ValueError(f"document conflict: {rel}")

    report = {
        "added_notes": sum(r["type"] == "note" for r in additions),
        "added_links": sum(r["type"] == "link" for r in additions),
        "shared_records": len(incoming_rows) - len(additions),
        "added_documents": [p.as_posix() for p in sorted(new_docs)],
        "dry_run": dest is None,
    }
    if dest is None:
        return report

    out = Path(dest).expanduser()
    if out.exists() or out.is_symlink():
        raise FileExistsError(f"destination already exists: {out}")
    out = out.resolve()
    if any(out.is_relative_to(s.root) for s in (base, incoming)):
        raise ValueError("destination must be outside both stores")
    out.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=out.parent) as tmp:
        result = base.copy(Path(tmp) / "merged")
        for rel, path in new_docs.items():
            target = result.root / rel
            target.parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(path, target)
        if additions:
            manifest = result.root / "留言" / "manifest.jsonl"
            with manifest.open("rb+") as stream:
                if stream.seek(0, os.SEEK_END):
                    stream.seek(-1, os.SEEK_END)
                    if stream.read(1) != b"\n":
                        stream.write(b"\n")
        for row in additions:
            if row["type"] == "note":
                rel = Path("留言") / row["blob"]
                (result.root / rel).parent.mkdir(parents=True, exist_ok=True)
                shutil.copyfile(incoming.root / rel, result.root / rel)
            result._append_manifest(row)
        if additions or new_docs:
            result._log_op("merge", ids=[r["id"] for r in additions], documents=report["added_documents"])
        report["verified"] = result.verify()
        result.root.rename(out)
    return report
