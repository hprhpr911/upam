import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

from upam.core import Store
from upam.visit import Visit, prepare


class VisitTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.base = Path(tmp.name)
        self.source = Store.init(self.base / "original")
        self.note = self.source.write_note(b"private text", author="A", unresolved={"question": "topic"})
        self.folder = self.base / "visit one"
        prepare(self.source, self.folder)
        self.visit = Visit(self.folder)

    def test_zero_vs_empty_and_no_implicit_logging(self):
        self.source.explore()
        Store(self.visit.root).explore()
        self.visit.read_note(self.note["id"])
        with self.assertRaises(ValueError):
            self.visit.explore(mode="match")
        self.assertEqual(self.visit.report()["rounds"], 0)
        self.visit.explore(mode="match", interests=["not matched"])
        self.visit.explore(mode="match", skills=["topic"])
        self.visit.explore()
        report = self.visit.report()
        self.assertEqual((report["rounds"], report["empty_rounds"], report["returned"]), (3, 1, 2))
        self.assertEqual(report["by_id"], {self.note["id"]: 2})
        self.assertEqual(report["by_mode"]["match"], {"rounds": 2, "empty": 1, "returned": 1})
        for line in self.visit.log.read_text().splitlines():
            self.assertEqual(set(json.loads(line)), {"mode", "ids"})

    def test_cli_and_mcp_same_visit(self):
        cli = [sys.executable, "-m", "upam.visit", "cli", str(self.folder)]
        subprocess.check_output(cli + ["explore", "--mode", "oldest"])
        server = self.visit.config()["mcpServers"]["upam"]
        req = [
            {"jsonrpc": "2.0", "id": 1, "method": "initialize"},
            {"jsonrpc": "2.0", "method": "notifications/initialized"},
            {"jsonrpc": "2.0", "id": 2, "method": "tools/call", "params": {
                "name": "upam_explore", "arguments": {"mode": "match", "interests": ["absent"]}}},
            {"jsonrpc": "2.0", "id": 3, "method": "tools/call", "params": {
                "name": "upam_write", "arguments": {"text": "test", "author": "B", "revisit_of": self.note["id"]}}},
        ]
        out = subprocess.check_output(
            [server["command"], *server["args"]], cwd=self.base, env={**os.environ, **server["env"],
            "UPAM_ROOT": str(self.source.root)}, input="".join(json.dumps(r) + "\n" for r in req),
            text=True, timeout=10)
        result = json.loads(out.splitlines()[-1])["result"]
        new_id = json.loads(result["content"][0]["text"])["id"]
        report = self.visit.report()
        self.assertEqual(report["rounds"], 2)
        self.assertEqual(report["empty_rounds"], 1)
        self.assertEqual(report["new_notes"], [new_id])
        self.assertEqual(report["direct_revisits"], {new_id: self.note["id"]})
        self.assertEqual(self.source.records(), [self.note])

    def test_copies_and_guards(self):
        other = self.base / "other"
        prepare(self.source, other)
        self.assertEqual(Visit(other).baseline, self.visit.baseline)
        with self.assertRaises(FileExistsError):
            prepare(self.source, self.folder)
        with self.assertRaises(ValueError):
            prepare(self.source, self.source.root / "nested")
        manifest = self.visit.root / "留言" / "manifest.jsonl"
        manifest.write_text(json.dumps(dict(self.note, author="changed")) + "\n", encoding="utf-8")
        with self.assertRaisesRegex(ValueError, "original records changed"):
            Visit(self.folder)
