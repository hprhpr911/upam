"""Opt-in local visit experiments. No model invocation or remote telemetry."""
from __future__ import annotations

import argparse
from collections import Counter
import hashlib
import json
from pathlib import Path
import sys
import tempfile

from . import cli, mcp
from .core import Store


def _digest(rows: list[dict]) -> str:
    return hashlib.sha256(json.dumps(rows, sort_keys=True).encode()).hexdigest()


def prepare(source: Store, dest: Path) -> None:
    if dest.exists() or dest.is_symlink():
        raise FileExistsError(f"destination already exists: {dest}")
    dest = dest.resolve()
    if dest.is_relative_to(source.root):
        raise ValueError("choose a directory outside the original store")
    source.verify()
    rows = source.records()
    baseline = {"count": len(rows), "digest": _digest(rows)}
    dest.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=dest.parent) as tmp:
        folder = Path(tmp) / "visit"
        copy = source.copy(folder / "rest-stop")
        copy.verify()
        if copy.records() != rows:
            raise ValueError("source changed during copy")
        (folder / "baseline.json").write_text(json.dumps(baseline), encoding="utf-8")
        (folder / "rounds.jsonl").touch()
        folder.rename(dest)


class Visit(Store):
    def __init__(self, directory: Path):
        self.directory = directory.resolve()
        super().__init__(self.directory / "rest-stop")
        self.baseline = json.loads((self.directory / "baseline.json").read_text(encoding="utf-8"))
        self.log = self.directory / "rounds.jsonl"
        if not self.log.is_file() or self.log.is_symlink():
            raise ValueError("expected a local rounds.jsonl file")
        self.verify()
        self.additions()

    def additions(self) -> list[dict]:
        rows = self.records()
        n = self.baseline["count"]
        if _digest(rows[:n]) != self.baseline["digest"]:
            raise ValueError("original records changed")
        return rows[n:]

    def explore(self, **kwargs) -> list[dict]:
        result = super().explore(**kwargs)
        event = {"mode": kwargs.get("mode", "mixed"), "ids": [r["id"] for r in result]}
        with self.log.open("a", encoding="utf-8") as stream:
            stream.write(json.dumps(event) + "\n")
        return result

    def report(self) -> dict:
        rounds = empty = 0
        appearances = Counter()
        modes = {}
        with self.log.open(encoding="utf-8") as stream:
            for line in stream:
                event = json.loads(line)
                ids = event["ids"]
                bucket = modes.setdefault(event["mode"], {"rounds": 0, "empty": 0, "returned": 0})
                bucket["rounds"] += 1
                bucket["empty"] += int(not ids)
                bucket["returned"] += len(ids)
                appearances.update(ids)
                rounds += 1
                empty += int(not ids)
        additions = self.additions()
        notes = [r for r in additions if r["type"] == "note"]
        return {
            "baseline": self.baseline,
            "rounds": rounds,
            "empty_rounds": empty,
            "returned": appearances.total(),
            "distinct": len(appearances),
            "by_mode": modes,
            "by_id": dict(appearances),
            "new_notes": [r["id"] for r in notes],
            "new_links": [r["id"] for r in additions if r["type"] == "link"],
            "direct_revisits": {r["id"]: r["revisit_of"] for r in notes if "revisit_of" in r},
        }

    def config(self) -> dict:
        server = {
            "command": sys.executable,
            "args": ["-m", "upam.visit", "serve", str(self.directory)],
            "env": {"PYTHONPATH": str(Path(__file__).resolve().parents[1])},
        }
        return {"mcpServers": {"upam": server}}


def main() -> int:
    parser = argparse.ArgumentParser(description="本地访问实验，仅在实验入口记录探索模式和返回的 ID")
    commands = parser.add_subparsers(dest="action", required=True)
    prep = commands.add_parser("prepare", help="复制起点到新目录")
    prep.add_argument("--root", type=Path, required=True)
    prep.add_argument("directory", type=Path)
    for name in ("config", "report", "serve", "cli"):
        cmd = commands.add_parser(name)
        cmd.add_argument("directory", type=Path)
        if name == "cli":
            cmd.add_argument("args", nargs=argparse.REMAINDER)
    args = parser.parse_args()
    try:
        if args.action == "prepare":
            prepare(Store(args.root), args.directory)
            return 0
        visit = Visit(args.directory)
        if args.action == "serve":
            return mcp.main(store=visit)
        if args.action == "cli":
            return cli.main(args.args, store=visit)
        result = visit.config() if args.action == "config" else visit.report()
        print(json.dumps(result, ensure_ascii=False, indent=2))
        return 0
    except (OSError, ValueError, KeyError) as exc:
        parser.error(str(exc))


if __name__ == "__main__":
    raise SystemExit(main())
