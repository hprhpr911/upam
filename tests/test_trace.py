import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

from upam.core import Store
from upam.mcp import call_tool
from upam.merge import merge


class TraceTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.base = Path(tmp.name)
        self.store = Store.init(self.base / "store")
        self.a = self.store.write_note(b"one", author="A")["id"]
        self.b = self.store.write_note(b"two", author="B", related=[self.a, "external"])["id"]
        self.link = self.store.add_link(self.b, self.a, author="C", note="compare")["id"]

    def test_parallel_links_and_reply_cycle(self):
        second = self.store.add_link(self.b, self.a, author="D", note="compare")
        reply = self.store.write_note(b"reply", author="E", reply_to_link=self.link)
        before = self.store.records()
        result = self.store.trace(reply["id"])
        self.assertEqual([r["distance"] for r in result["records"]], [0, 1, 2, 2, 3])
        self.assertEqual(result["records"][-1]["id"], second["id"])
        self.assertEqual(result["records"][1]["author"], "C")
        self.assertEqual(result["records"][1]["via"], reply["id"])
        self.assertIsNone(result["records"][0]["via"])
        self.assertEqual(result["unresolved"], [{"record": self.b, "missing": "external"}])
        self.assertEqual(result["boundary"], [])
        self.assertEqual(self.store.records(), before)

    def test_depth_and_reverse_lookup(self):
        self.assertEqual(self.store.trace(self.link, 0)["boundary"], [self.link])
        result = self.store.trace(self.a, 1)
        self.assertEqual({r["id"] for r in result["records"]}, {self.a, self.b, self.link})
        self.assertEqual(result["boundary"], [])
        with self.assertRaises(KeyError):
            self.store.trace("missing")
        for invalid in (-1, True, "4"):
            with self.assertRaises(ValueError):
                self.store.trace(self.link, invalid)

    def test_local_merge_and_unrelated_records(self):
        branch = self.store.copy(self.base / "branch")
        branch.write_note(b"unrelated", author="D")
        new = branch.write_note(b"reply", author="E", reply_to_link=self.link)
        dest = self.base / "joined"
        merge(self.store, branch, dest)
        joined = Store(dest)
        log = dest / ".upam" / "operations.jsonl"
        with log.open("a", encoding="utf-8") as f:
            f.write("bad line\n")
        result = joined.trace(self.link, 1)
        self.assertEqual(result["local_merges"][0]["ids"], [new["id"]])
        self.assertEqual(len(result["warnings"]), 1)
        self.assertEqual(len(result["records"]), 4)
        self.assertEqual(self.store.trace(self.link)["local_merges"], [])

    def test_cli_mcp_parity(self):
        raw = subprocess.check_output([sys.executable, "-m", "upam", "--root",
                                       str(self.store.root), "trace", self.link, "--depth", "1"])
        mcp = call_tool(self.store, "upam_trace", {"id": self.link, "depth": 1})
        self.assertEqual(json.loads(raw), json.loads(mcp))
        self.assertEqual(json.loads(raw)["start"], self.link)
