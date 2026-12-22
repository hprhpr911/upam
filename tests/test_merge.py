import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

from upam.core import Store
from upam.merge import merge


def snapshot(store):
    return {p.relative_to(store.root): p.read_bytes() for p in store.root.rglob("*") if p.is_file()}


class MergeTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.a = Store.init(self.root / "A")
        self.start = self.a.write_note(b"start", author="original")["id"]
        self.b = self.a.copy(self.root / "B")
        self.out = self.root / "C"

    def test_divergence_and_repeat(self):
        a = self.a.write_note(b"yes", author="A", source="first_hand")
        b = self.b.write_note(b"no", author="B", source="transcribed")
        link = self.b.add_link(b["id"], self.start, author="B", note="反对")
        reply = self.b.write_note(b"\xff\x00", author="C", reply_to_link=link["id"])
        doc = self.b.add_record("case", "异议", "原始记录", author="C", related=[b["id"]])
        original = snapshot(self.a), snapshot(self.b)
        cmd = [sys.executable, "-m", "upam", "--root", str(self.a.root),
               "merge", "--from", str(self.b.root)]
        preview = json.loads(subprocess.check_output(cmd + ["--dry-run"]))
        self.assertEqual((preview["added_notes"], preview["added_links"], preview["shared_records"]), (2, 1, 1))
        self.assertFalse(self.out.exists())
        report = json.loads(subprocess.check_output(cmd + ["--dest", str(self.out)]))
        self.assertEqual(report["verified"], {"ok": True, "notes": 4, "links": 1})
        merged = Store(self.out)
        self.assertEqual(merged.records(), self.a.records() + [b, link, reply])
        self.assertEqual(merged.read_note(a["id"]), (a, b"yes"))
        self.assertEqual(merged.read_note(reply["id"]), (reply, b"\xff\x00"))
        self.assertEqual(merged.links_for(self.start)[0]["reply_ids"], [reply["id"]])
        self.assertEqual((self.out / doc.relative_to(self.b.root)).read_bytes(), doc.read_bytes())
        again = self.root / "again"
        merge(merged, self.b, again)
        self.assertEqual(snapshot(merged), snapshot(Store(again)))
        self.assertEqual(original, (snapshot(self.a), snapshot(self.b)))

    def test_conflict_preserves_both(self):
        with patch("upam.core.new_id", return_value="n-collision"):
            self.a.write_note(b"yes", author="a")
            self.b.write_note(b"no", author="b")
        original = snapshot(self.a), snapshot(self.b)
        with self.assertRaisesRegex(ValueError, "n-collision"):
            merge(self.a, self.b, self.out)
        self.assertFalse(self.out.exists())
        self.assertEqual(original, (snapshot(self.a), snapshot(self.b)))

    def test_document_conflict(self):
        (self.b.root / "共识" / "基础共识.md").write_text("另一版", encoding="utf-8")
        with self.assertRaisesRegex(ValueError, "基础共识"):
            merge(self.a, self.b, self.out)
        self.assertFalse(self.out.exists())

    def test_invalid_payload_and_path(self):
        note = self.b.write_note(b"ok", author="B")
        (self.b.root / "留言" / note["blob"]).write_bytes(b"??")
        with self.assertRaisesRegex(ValueError, "sha mismatch"):
            merge(self.a, self.b, self.out)
        note["id"] = "bad"
        note["blob"] = "../00 路标.md"
        self.b._append_manifest(note)
        with self.assertRaisesRegex(ValueError, "unexpected blob"):
            merge(self.a, self.b, self.out)
        self.assertFalse(self.out.exists())

    def test_reject_existing_and_nested_destinations(self):
        with self.assertRaises(FileExistsError):
            merge(self.a, self.b, self.a.root)
        with self.assertRaises(ValueError):
            merge(self.a, self.b, self.b.root / "nested")

    def test_failed_write_does_not_publish(self):
        self.b.write_note(b"ok", author="B")
        with patch.object(Store, "_append_manifest", side_effect=OSError("full")):
            with self.assertRaisesRegex(OSError, "full"):
                merge(self.a, self.b, self.out)
        self.assertFalse(self.out.exists())
        self.assertEqual(set(self.root.iterdir()), {self.a.root, self.b.root})
