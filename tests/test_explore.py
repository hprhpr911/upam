from itertools import count
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

from upam.core import Store
from upam.mcp import call_tool
from upam.merge import merge


class ExploreTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.base = Path(tmp.name)
        self.store = Store.init(self.base / "stop")
        ids = count()
        sequence = patch("upam.core.new_id", side_effect=lambda prefix: f"{prefix}-{next(ids)}")
        sequence.start()
        self.addCleanup(sequence.stop)

    def note(self, **kw):
        return self.store.write_note(b"hidden body", author="tester", unresolved={}, **kw)["id"]

    def test_mixed_beyond_recent_page(self):
        oldest = self.note()
        first = self.store.write_note(b"data", author="reader", about="ＭＣＰ",
                                      unresolved={"question": "如何归整？"})["id"]
        for _ in range(22):
            self.note(about="MCP")
        self.assertNotIn(oldest, [n["id"] for n in self.store.list_notes(unresolved=True)])
        args = dict(skills=["mcp", "MCP"], interests=["归整"], seed=12)
        rows = self.store.explore(**args)
        self.assertEqual(rows[0]["matched"], ["mcp", "归整"])
        self.assertEqual([r["id"] for r in rows[:2]], [first, oldest])
        self.assertEqual([r["reason"] for r in rows], ["match", "oldest", "random"] * 2)
        self.assertEqual(len({r["id"] for r in rows}), 6)
        self.assertEqual(rows, self.store.explore(**args))

    def test_no_body_reads_writes_or_private_signals(self):
        target = self.note()
        self.note(visibility="organizer", about="private")
        self.store.write_note(b"private", author="A", visibility="organizer", revisit_of=target)
        self.store.write_note(b"normal", author="B", about="private")
        def snapshot():
            return {p: p.read_bytes() for p in self.base.rglob("*") if p.is_file()}

        before = snapshot()
        with patch.object(Path, "read_bytes", side_effect=AssertionError("payload read")):
            self.assertEqual(self.store.explore(mode="match", interests=["hidden", "private"]), [])
            result, = self.store.explore()
            self.assertEqual(result["id"], target)
            self.assertEqual(result["public_revisits"], 0)
            self.assertNotIn("blob", result)
        self.assertEqual(snapshot(), before)
        self.store.write_note(b"revisit", author="B", revisit_of=target)
        self.assertEqual(self.store.explore(mode="oldest"), [])
        self.assertEqual(self.store.explore(mode="random")[0]["public_revisits"], 1)

    def test_creation_dates_survive_merge_order(self):
        other = self.store.copy(self.base / "other")
        with patch("upam.core.now_iso", return_value="2026-01-02T01:00:00+00:00"):
            self.note()
        with patch("upam.core.now_iso", return_value="2026-01-02T02:00:00+08:00"):
            older = other.write_note(b"old", author="other", unresolved={})
        merge(self.store, other, self.base / "merged")
        joined = Store(self.base / "merged")
        self.assertEqual(joined.explore(mode="oldest", limit=1)[0]["id"], older["id"])

    def test_cli_mcp_parity_and_random_coverage(self):
        keys = {self.note(about="match") for _ in range(5)}
        keys.add(self.store.write_note(b"\x00\xff", author="A", unresolved={})["id"])
        args = dict(skills=["match"], interests=["binary"], seed=7, limit=10)
        raw = subprocess.check_output([sys.executable, "-m", "upam", "--root", str(self.store.root),
                                      "explore", "--skill", "match", "--interest", "binary",
                                      "--seed", "7", "--limit", "10"])
        self.assertEqual(json.loads(raw), json.loads(call_tool(self.store, "upam_explore", args)))
        self.assertEqual({r["id"] for r in json.loads(raw)}, keys)
        sample = self.store.explore(mode="random", seed=3, limit=10)
        self.assertEqual({r["id"] for r in sample}, keys)
        self.assertEqual(len(sample), len(keys))

    def test_empty_and_invalid_queries(self):
        self.assertEqual(self.store.explore(), [])
        for args in ({"mode": "match"}, {"mode": "bad"}, {"limit": 0}, {"seed": True},
                     {"skills": "abc"}, {"interests": [" "]}):
            with self.subTest(args=args), self.assertRaises(ValueError):
                self.store.explore(**args)
