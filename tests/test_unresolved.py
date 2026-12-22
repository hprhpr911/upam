import base64
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

from upam.core import Store
from upam.mcp import call_tool
from upam.merge import merge


class UnresolvedTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.base = Path(tmp.name)
        self.store = Store.init(self.base / "store")
        self.cli = [sys.executable, "-m", "upam", "--root", str(self.store.root)]

    def test_binary_without_description_and_divergent_revisits(self):
        raw = b"\x00\xff\x00\xfe"
        encoded = base64.b64encode(raw).decode()
        original = json.loads(call_tool(self.store, "upam_write", {
            "author": "A", "source": "first_hand", "base64": encoded, "unresolved": {},
        }))
        key = original["id"]
        self.assertEqual(self.store.list_notes(unreviewed=True), [original])
        left, right = [self.store.copy(self.base / name) for name in ("left", "right")]
        a = left.write_note(b"two samples", author="B", revisit_of=key)
        b = right.write_note(b"four samples", author="C", revisit_of=key)
        dest = self.base / "joined"
        merge(left, right, dest)
        joined = Store(dest)
        self.assertEqual(joined.list_notes(unreviewed=True), [])
        self.assertEqual(joined.list_notes(unresolved=True), [original])
        self.assertEqual(joined.list_notes(revisit_of=key), [b, a])
        self.assertEqual(joined.read_note(key), (original, raw))
        self.assertEqual(json.loads(call_tool(joined, "upam_read", {"id": key}))["content_base64"], encoded)
        self.assertEqual({r["id"] for r in joined.trace(key, 1)["records"]}, {key, a["id"], b["id"]})
        self.assertEqual(joined.trace(a["id"], 1)["records"][1]["id"], key)
        self.assertEqual(merge(joined, right)["added_notes"], 0)
        self.assertEqual(self.store.list_notes(unreviewed=True), [original])

    def test_discover_older_experience_and_follow_up_question(self):
        subprocess.check_output(self.cli + ["write", "--author", "A", "--text", "材料", "--unresolved",
                                            "--context", "归整", "--difficulty", "顺序不明", "--question", "谁先写？"])
        first = self.store.records()[0]
        for i in range(21):
            self.store.write_note(str(i).encode(), author="noise")
        self.assertNotIn(first, self.store.list_notes())
        result = json.loads(call_tool(self.store, "upam_list", {"unreviewed": True, "limit": 1}))
        self.assertEqual(result[0]["unresolved"], dict(context="归整", difficulty="顺序不明", question="谁先写？"))
        follow = json.loads(call_tool(self.store, "upam_write", {
            "author": "B", "text": "顺序不足以证明时间", "revisit_of": first["id"],
            "unresolved": {"question": "时钟是否一致？"},
        }))
        self.assertEqual(self.store.list_notes(unreviewed=True), [follow])
        self.assertEqual(self.store.list_notes(author="A", unreviewed=True), [])
        self.assertEqual(self.store.list_notes(unresolved=True), [follow, first])
        output = subprocess.check_output(self.cli + ["list", "--revisit-of", first["id"]], text=True)
        self.assertIn(follow["id"], output)
        self.assertIn("时钟是否一致？", output)
        self.assertTrue(self.store.verify()["ok"])

    def test_invalid_records_rejected(self):
        ordinary = self.store.write_note(b"normal", author="A")
        for fields in (dict(revisit_of=ordinary["id"]), dict(revisit_of="missing"),
                       dict(unresolved={"question": " "}), dict(unresolved={"unknown": "?"}),
                       dict(unresolved=True)):
            with self.assertRaises(ValueError):
                self.store.write_note(b"bad", author="B", **fields)
        self.assertEqual(len(self.store.records()), 1)
        self.assertEqual(len(list((self.store.root / "留言/blobs").iterdir())), 1)
        record = self.store.write_note(b"new", author="C", unresolved={})
        record["revisit_of"] = record["id"]
        path = self.store.root / "留言/manifest.jsonl"
        path.write_text("".join(json.dumps(r) + "\n" for r in [ordinary, record]), encoding="utf-8")
        with self.assertRaisesRegex(ValueError, "invalid revisit_of"):
            self.store.verify()
