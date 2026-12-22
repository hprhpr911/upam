import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

from upam.core import Store
from upam.mcp import call_tool
from upam.merge import merge


class InfluenceTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.base = Path(tmp.name)
        self.store = Store.init(self.base / "store")
        self.target = self.store.write_note(b"proposal", author="A")["id"]
        self.cmd = [sys.executable, "-m", "upam", "--root", str(self.store.root)]

    def test_cli_to_mcp_disagreement_and_reverse_trace(self):
        subprocess.check_output(self.cmd + [
            "write", "--author", "B", "--source", "first_hand", "--text", "理由",
            "--influenced-by", self.target, "--effect", "inspired", "--stance", "disagree",
            "--before", "保留", "--after", "对照实验",
        ])
        self.store.write_note(b"other", author="B", related=[self.target])
        rows = json.loads(call_tool(self.store, "upam_list", {"influenced_by": self.target, "limit": 1}))
        row, = rows
        self.assertEqual(row["influence"], dict(target=self.target, effect="inspired",
                                               stance="disagree", before="保留", after="对照实验"))
        self.assertEqual(row["source"], "first_hand")
        self.assertIn(row["id"], [r["id"] for r in self.store.trace(self.target, 1)["records"]])
        self.assertEqual(self.store.trace(row["id"], 1)["records"][1]["id"], self.target)
        self.assertEqual(self.store.list_notes(author="A", influenced_by=self.target), [])

    def test_no_implicit_reporting(self):
        before = self.store.records()
        call_tool(self.store, "upam_read", {"id": self.target})
        self.assertEqual(before, self.store.records())
        self.assertEqual(self.store.list_notes(influenced_by=self.target), [])
        note = self.store.write_note(b"same", author="C", influence=dict(target=self.target, effect="unchanged"))
        self.assertNotIn("stance", note["influence"])
        self.assertEqual(self.store.list_notes(influenced_by=self.target), [note])

    def test_link_target_roundtrip_and_merge(self):
        second = self.store.write_note(b"counterpoint", author="B")["id"]
        link = self.store.add_link(second, self.target, author="C")["id"]
        branch = self.store.copy(self.base / "branch")
        report = {"target": link, "effect": "unresolved", "stance": "undecided"}
        rec = json.loads(call_tool(branch, "upam_write", {
            "author": "D", "text": "仍有疑问", "influence": report,
        }))
        path = self.base / "merged"
        merge(self.store, branch, path)
        joined = Store(path)
        self.assertEqual(joined.read_note(rec["id"])[0]["influence"], report)
        self.assertEqual(merge(joined, branch)["added_notes"], 0)
        out = subprocess.check_output([sys.executable, "-m", "upam", "--root", str(path),
                                       "list", "--influenced-by", link], text=True)
        self.assertIn("unresolved", out)
        self.assertIn(rec["id"], out)
        self.assertEqual(joined.trace(rec["id"], 1)["records"][1]["id"], link)

    def test_invalid_input_and_damaged_reference(self):
        valid = dict(target=self.target, effect="question")
        for invalid in ({}, dict(valid, target="missing"), dict(valid, effect="other"),
                        dict(valid, stance="maybe"), dict(valid, before=" "), dict(valid, extra=True)):
            with self.assertRaisesRegex(ValueError, "influence"):
                self.store.write_note(b"bad", author="B", influence=invalid)
        self.assertEqual(len(list((self.store.root / "留言/blobs").iterdir())), 1)
        row = self.store.write_note(b"why", author="B", influence=valid)
        rows = self.store.records()
        rows[-1]["influence"]["target"] = row["id"]
        (self.store.root / "留言/manifest.jsonl").write_text(
            "".join(json.dumps(r) + "\n" for r in rows), encoding="utf-8")
        with self.assertRaisesRegex(ValueError, "influence target"):
            self.store.verify()
