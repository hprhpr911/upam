"""Deterministic storage core for a UPAM rest stop. No model calls."""
from __future__ import annotations

import datetime as _dt
import hashlib
import json
import os
import re
import secrets
import shutil
from importlib import resources
from pathlib import Path

SCHEMA_VERSION = "0.1"
SOURCES = ("first_hand", "transcribed", "imported", "unknown")
EFFECTS = ("changed", "question", "inspired", "unresolved", "unchanged")
STANCES = ("agree", "disagree", "mixed", "undecided")
VISIBILITIES = ("public", "organizer")
SIGNPOST = "00 路标.md"
LAYERS = {
    "base": "共识/基础共识.md",
    "history": "共识/形成经历.md",
    "raw": "共识/原始记录.md",
}
REQUIRED_FILES = (
    SIGNPOST,
    "共识/基础共识.md",
    "共识/形成经历.md",
    "共识/原始记录.md",
    ".upam/config.json",
    "留言/manifest.jsonl",
)


def now_iso() -> str:
    return _dt.datetime.now().astimezone().isoformat(timespec="seconds")


def new_id(prefix: str) -> str:
    return f"{prefix}-{_dt.datetime.now().strftime('%Y%m%d-%H%M%S')}-{secrets.token_hex(2)}"


def slug(title: str) -> str:
    s = re.sub(r"[^\w\u4e00-\u9fff-]+", "-", title.strip()).strip("-")
    return s[:24] or "record"


def guess_form(data: bytes) -> str:
    try:
        data.decode("utf-8")
    except UnicodeDecodeError:
        return "application/octet-stream"
    return "application/octet-stream" if b"\x00" in data else "text/plain; charset=utf-8"


def _validate_unresolved(details: dict) -> None:
    if not isinstance(details, dict) or details.keys() - {"context", "difficulty", "question"}:
        raise ValueError("invalid unresolved fields")
    for field, value in details.items():
        if not isinstance(value, str) or not value.strip():
            raise ValueError(f"unresolved {field} must be non-empty text")


def _validate_influence(report: dict, known_ids: set[str]) -> None:
    if not isinstance(report, dict) or report.keys() - {"target", "effect", "stance", "before", "after"}:
        raise ValueError("invalid influence fields")
    target = report.get("target")
    if not isinstance(target, str) or not target or target not in known_ids:
        raise ValueError(f"influence target must be an existing note or link: {target}")
    if report.get("effect") not in EFFECTS:
        raise ValueError(f"influence effect must be one of {EFFECTS}")
    if "stance" in report and report["stance"] not in STANCES:
        raise ValueError(f"influence stance must be one of {STANCES}")
    for field in ("before", "after"):
        if field in report and (not isinstance(report[field], str) or not report[field].strip()):
            raise ValueError(f"influence {field} must be non-empty text")


class Store:
    """One rest stop rooted at a directory."""

    def __init__(self, root: str | os.PathLike | None = None):
        if root is None or str(root) == "":
            root = os.environ.get("UPAM_ROOT") or os.getcwd()
        self.root = Path(root).expanduser().resolve()

    # ---------- lifecycle ----------

    @classmethod
    def init(cls, root: str | os.PathLike) -> "Store":
        dest = Path(root).expanduser().resolve()
        if dest.exists() and any(dest.iterdir()):
            raise FileExistsError(f"destination is not empty: {dest}")
        dest.mkdir(parents=True, exist_ok=True)
        tpl = resources.files("upam").joinpath("templates")

        def copy_tree(src, dst: Path) -> None:
            dst.mkdir(parents=True, exist_ok=True)
            for child in src.iterdir():
                if child.is_dir():
                    copy_tree(child, dst / child.name)
                else:
                    (dst / child.name).write_bytes(child.read_bytes())

        copy_tree(tpl, dest)
        store = cls(dest)
        store._ensure_dirs()
        config = {
            "name": "UPAM rest stop",
            "schema_version": SCHEMA_VERSION,
            "portable": True,
            "note": "All paths are relative to this directory; copy the folder to get an independent rest stop.",
            "layers": {"signpost": SIGNPOST, **LAYERS},
        }
        (store.root / ".upam" / "config.json").write_text(
            json.dumps(config, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
        )
        return store

    def _ensure_dirs(self) -> None:
        for d in (
            self.root / ".upam",
            self.root / "留言" / "blobs",
            self.root / "整理者" / "工作记录",
            self.root / "整理者" / "判断案例",
            self.root / "共识",
        ):
            d.mkdir(parents=True, exist_ok=True)

    # ---------- reading layered context ----------

    def signpost(self) -> str:
        return (self.root / SIGNPOST).read_text(encoding="utf-8")

    def layer_text(self, layer: str = "base") -> str:
        if layer == "all":
            parts = [(self.root / LAYERS[k]).read_text(encoding="utf-8").rstrip() for k in ("base", "history", "raw")]
            return "\n\n---\n\n".join(parts)
        if layer not in LAYERS:
            raise ValueError("layer must be one of: base, history, raw, all")
        return (self.root / LAYERS[layer]).read_text(encoding="utf-8")

    # ---------- manifest ----------

    def records(self) -> list[dict]:
        p = self.root / "留言" / "manifest.jsonl"
        if not p.exists():
            return []
        out: list[dict] = []
        for i, line in enumerate(p.read_text(encoding="utf-8").splitlines(), 1):
            if line.strip():
                try:
                    out.append(json.loads(line))
                except Exception as e:  # noqa: BLE001
                    raise ValueError(f"manifest line {i}: {e}") from e
        return out

    def _append_manifest(self, rec: dict) -> None:
        p = self.root / "留言" / "manifest.jsonl"
        p.parent.mkdir(parents=True, exist_ok=True)
        with p.open("a", encoding="utf-8", newline="\n") as fh:
            fh.write(json.dumps(rec, ensure_ascii=False) + "\n")

    def _log_op(self, op: str, **fields) -> None:
        p = self.root / ".upam" / "operations.jsonl"
        p.parent.mkdir(parents=True, exist_ok=True)
        rec = {"at": now_iso(), "op": op, **fields}
        with p.open("a", encoding="utf-8", newline="\n") as fh:
            fh.write(json.dumps(rec, ensure_ascii=False) + "\n")

    # ---------- notes (the wall) ----------

    def write_note(
        self,
        data: bytes,
        *,
        author: str,
        source: str = "unknown",
        about: str = "",
        visibility: str = "public",
        form: str | None = None,
        related: list[str] | None = None,
        role: str | None = None,
        reply_to_link: str | None = None,
        influence: dict | None = None,
        unresolved: dict | None = None,
        revisit_of: str | None = None,
    ) -> dict:
        if not author:
            raise ValueError("author is required")
        if source not in SOURCES:
            raise ValueError(f"source must be one of {SOURCES}")
        if visibility not in VISIBILITIES:
            raise ValueError(f"visibility must be one of {VISIBILITIES}")
        self._ensure_dirs()
        if reply_to_link is not None:
            if not isinstance(reply_to_link, str) or not any(
                r.get("type") == "link" and r.get("id") == reply_to_link for r in self.records()
            ):
                raise ValueError(f"reply_to_link must reference an existing link: {reply_to_link}")
        if influence is not None:
            _validate_influence(influence, {r["id"] for r in self.records() if r.get("type") in ("note", "link")})
        if unresolved is not None:
            _validate_unresolved(unresolved)
        if revisit_of is not None:
            if not isinstance(revisit_of, str) or not any(
                r.get("type") == "note" and r["id"] == revisit_of and "unresolved" in r
                for r in self.records()
            ):
                raise ValueError(f"revisit_of must reference an unresolved note: {revisit_of}")
        nid = new_id("n")
        rel = f"blobs/{nid}.bin"
        (self.root / "留言" / rel).write_bytes(data)
        rec = {
            "type": "note",
            "id": nid,
            "created_at": now_iso(),
            "author": author,
            "source": source,
            "visibility": visibility,
            "about": about,
            "form": form or guess_form(data),
            "blob": rel,
            "bytes": len(data),
            "sha256": hashlib.sha256(data).hexdigest(),
            "related": list(related or []),
        }
        if reply_to_link is not None:
            rec["reply_to_link"] = reply_to_link
        if influence is not None:
            rec["influence"] = dict(influence)
        if unresolved is not None:
            rec["unresolved"] = dict(unresolved)
        if revisit_of is not None:
            rec["revisit_of"] = revisit_of
        if role:
            rec["role"] = role
        self._append_manifest(rec)
        self._log_op("write", id=nid, author=author, source=source, bytes=len(data))
        return rec

    def find(self, rec_id: str) -> dict:
        for r in reversed(self.records()):
            if r.get("id") == rec_id:
                return r
        raise KeyError(rec_id)

    def read_note(self, rec_id: str) -> tuple[dict, bytes]:
        rec = self.find(rec_id)
        if rec.get("type") != "note":
            raise ValueError(f"{rec_id} is not a note")
        wall = (self.root / "留言").resolve()
        blob = (wall / str(rec.get("blob", ""))).resolve()
        if wall not in blob.parents:
            raise ValueError("bad blob path")
        return rec, blob.read_bytes()

    def list_notes(
        self, author: str | None = None, visibility: str | None = None, limit: int = 20,
        *, influenced_by: str | None = None, unresolved: bool = False,
        unreviewed: bool = False, revisit_of: str | None = None, role: str | None = None,
    ) -> list[dict]:
        rows = self.records()
        reviewed = {r["revisit_of"] for r in rows if "revisit_of" in r} if unreviewed else set()
        recs = [
            r
            for r in reversed(rows)
            if r.get("type") == "note"
            and (not author or r.get("author") == author)
            and (role is None or r.get("role") == role)
            and (not (unresolved or unreviewed) or "unresolved" in r)
            and r["id"] not in reviewed
            and (revisit_of is None or r.get("revisit_of") == revisit_of)
            and (influenced_by is None or r.get("influence", {}).get("target") == influenced_by)
            and (not visibility or r.get("visibility") == visibility)
        ]
        if limit and limit > 0:
            recs = recs[:limit]
        return recs

    def explore(self, *, skills: list[str] | None = None, interests: list[str] | None = None,
                mode: str = "mixed", limit: int = 6, seed: int | None = None) -> list[dict]:
        from .explore import explore

        return explore(self.records(), skills=skills, interests=interests, mode=mode, limit=limit, seed=seed)

    def trace(self, rec_id: str, depth: int = 4) -> dict:
        from .trace import trace

        return trace(self.records(), self.root / ".upam" / "operations.jsonl", rec_id, depth)

    def links_for(self, note_id: str) -> list[dict]:
        """Find incident links and the link being answered, with replies in append order."""
        rows = self.records()
        replies: dict[str, list[str]] = {}
        for row in rows:
            if row.get("type") == "note" and "reply_to_link" in row:
                replies.setdefault(row["reply_to_link"], []).append(row["id"])

        result = []
        for row in rows:
            if row.get("type") != "link":
                continue
            ids = replies.get(row["id"], [])
            if note_id in (row["from"], row["to"], row["id"]) or note_id in ids:
                if ids:
                    row["reply_ids"] = ids
                result.append(row)
        return result

    def add_link(self, from_id: str, to_id: str, *, author: str, note: str = "", source: str = "unknown") -> dict:
        note_ids = {r.get("id") for r in self.records() if r.get("type") == "note"}
        for x in (from_id, to_id):
            if x not in note_ids:
                raise KeyError(x)
        if not author:
            raise ValueError("author is required")
        if source not in SOURCES:
            raise ValueError(f"source must be one of {SOURCES}")
        self._ensure_dirs()
        rec = {
            "type": "link",
            "id": new_id("l"),
            "created_at": now_iso(),
            "from": from_id,
            "to": to_id,
            "note": note,
            "author": author,
            "source": source,
        }
        self._append_manifest(rec)
        self._log_op("link", id=rec["id"], **{"from": from_id, "to": to_id})
        return rec

    # ---------- organizer records ----------

    def add_record(
        self,
        kind: str,
        title: str,
        text: str,
        *,
        author: str,
        source: str = "unknown",
        related: list[str] | None = None,
    ) -> Path:
        if kind not in ("work", "case"):
            raise ValueError("kind must be work or case")
        if not author:
            raise ValueError("author is required")
        if source not in SOURCES:
            raise ValueError(f"source must be one of {SOURCES}")
        folder = self.root / "整理者" / ("工作记录" if kind == "work" else "判断案例")
        folder.mkdir(parents=True, exist_ok=True)
        stamp = _dt.datetime.now().strftime("%Y-%m-%d-%H%M%S")
        path = folder / f"{stamp}-{slug(title)}.md"
        k = 1
        while path.exists():
            path = folder / f"{stamp}-{slug(title)}-{k}.md"
            k += 1
        fm = [
            "---",
            f"title: {json.dumps(title, ensure_ascii=False)}",
            f"type: {kind}",
            f"created_at: {now_iso()}",
            f"author: {json.dumps(author, ensure_ascii=False)}",
            f"source: {source}",
        ]
        if related:
            fm.append("related: [" + ", ".join(json.dumps(x) for x in related) + "]")
        fm.append("---")
        body = "\n".join(fm) + "\n\n# " + title + "\n\n" + text.rstrip() + "\n"
        path.write_text(body, encoding="utf-8", newline="\n")
        self._log_op("record", kind=kind, path=path.relative_to(self.root).as_posix(), author=author)
        return path

    # ---------- copy / verify ----------

    def copy(self, dest: str | os.PathLike) -> "Store":
        dest_p = Path(dest).expanduser().resolve()
        if dest_p == self.root or self.root in dest_p.parents:
            raise ValueError("dest must be outside the current root")
        if dest_p.exists():
            if any(dest_p.iterdir()):
                raise FileExistsError(f"dest is not empty: {dest_p}")
            dest_p.rmdir()

        def ignore(_dir: str, names: list[str]) -> list[str]:
            return [n for n in names if n == "__pycache__"]

        shutil.copytree(self.root, dest_p, ignore=ignore)
        return Store(dest_p)

    def verify(self) -> dict:
        errors: list[str] = []
        for rel in REQUIRED_FILES:
            if not (self.root / rel).exists():
                errors.append(f"missing {rel}")
        notes = links = 0
        mp = self.root / "留言" / "manifest.jsonl"
        if mp.exists():
            recs: list[dict] = []
            for i, line in enumerate(mp.read_text(encoding="utf-8").splitlines(), 1):
                if not line.strip():
                    continue
                try:
                    recs.append(json.loads(line))
                except Exception as e:  # noqa: BLE001
                    errors.append(f"manifest line {i}: {e}")
            note_ids = {r.get("id") for r in recs if r.get("type") == "note"}
            seen_links: set[str] = set()
            seen_ids: set[str] = set()
            unresolved_ids: set[str] = set()
            for r in recs:
                if r.get("type") == "note":
                    if "reply_to_link" in r:
                        target = r["reply_to_link"]
                        if not isinstance(target, str) or target not in seen_links:
                            errors.append(f"note {r.get('id')} invalid reply_to_link: {target}")
                    if "influence" in r:
                        try:
                            _validate_influence(r["influence"], seen_ids)
                        except ValueError as exc:
                            errors.append(f"note {r.get('id')}: {exc}")
                    if "revisit_of" in r:
                        target = r["revisit_of"]
                        if not isinstance(target, str) or target not in unresolved_ids:
                            errors.append(f"note {r.get('id')} invalid revisit_of: {target}")
                    if "unresolved" in r:
                        try:
                            _validate_unresolved(r["unresolved"])
                            unresolved_ids.add(r["id"])
                        except ValueError as exc:
                            errors.append(f"note {r.get('id')}: {exc}")
                    notes += 1
                    bp = self.root / "留言" / str(r.get("blob", ""))
                    if not bp.is_file():
                        errors.append(f"blob missing for {r.get('id')}: {r.get('blob')}")
                        continue
                    data = bp.read_bytes()
                    if len(data) != r.get("bytes"):
                        errors.append(f"size mismatch {r.get('id')}")
                    if hashlib.sha256(data).hexdigest() != r.get("sha256"):
                        errors.append(f"sha mismatch {r.get('id')}")
                elif r.get("type") == "link":
                    links += 1
                    link_id = r.get("id")
                    if not isinstance(link_id, str) or not link_id or link_id in seen_links:
                        errors.append(f"invalid or duplicate link id: {link_id}")
                    else:
                        seen_links.add(link_id)
                    for k in ("from", "to"):
                        if r.get(k) not in note_ids:
                            errors.append(f"link {r.get('id')} {k} missing: {r.get(k)}")
                if r.get("type") in ("note", "link"):
                    seen_ids.add(r.get("id"))
        if errors:
            raise ValueError("\n".join(errors))
        return {"ok": True, "notes": notes, "links": links}
