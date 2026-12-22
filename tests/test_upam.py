import base64
import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

from upam.core import Store

ROOT = Path(__file__).resolve().parents[1]


class UpamTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.base = Path(self.tmp.name)
        self.store = Store.init(self.base / "rest")

    def tearDown(self):
        self.tmp.cleanup()

    def test_init_and_read_layers(self):
        self.assertEqual(self.store.verify(), {"ok": True, "notes": 0, "links": 0})
        self.assertIn("路标", self.store.signpost())
        self.assertIn("基础共识", self.store.layer_text("base"))
        self.assertIn("形成经历", self.store.layer_text("history"))
        self.assertIn("原始记录", self.store.layer_text("raw"))
        self.assertIn("原始记录", self.store.layer_text("all"))

    def test_text_and_binary_roundtrip(self):
        text = self.store.write_note("你好 UPAM".encode("utf-8"), author="tester", source="first_hand", about="text")
        raw = bytes(range(256))
        b = self.store.write_note(raw, author="tester", source="imported", about="bin")
        self.assertEqual(b["form"], "application/octet-stream")
        rec, data = self.store.read_note(text["id"])
        self.assertEqual(data, "你好 UPAM".encode("utf-8"))
        rec2, data2 = self.store.read_note(b["id"])
        self.assertEqual(data2, raw)
        rows = self.store.list_notes()
        self.assertEqual(len(rows), 2)
        self.assertEqual(rows[0]["id"], b["id"])
        self.assertEqual(self.store.verify(), {"ok": True, "notes": 2, "links": 0})

    def test_public_handoff_before_limit(self):
        from upam.mcp import TOOLS, call_tool

        listing = next(tool for tool in TOOLS if tool["name"] == "upam_list")
        self.assertIn("role", listing["inputSchema"]["properties"])
        args = dict(role="handoff", visibility="public", limit=1)
        self.assertEqual(self.store.list_notes(**args), [])
        self.store.write_note(b"old", author="A", role="handoff")
        target = self.store.write_note(b"next", author="B", role="handoff")
        self.store.write_note(b"draft", author="B", role="handoff", visibility="organizer")
        self.store.write_note(b"other", author="A", role="other")
        self.store.write_note(b"ordinary", author="A")
        rows = json.loads(call_tool(self.store, "upam_list", args))
        self.assertEqual([row["id"] for row in rows], [target["id"]])
        out = subprocess.check_output([
            sys.executable, "-m", "upam", "--root", str(self.store.root), "list",
            "--role", "handoff", "--visibility", "public", "--limit", "1",
        ], text=True)
        self.assertEqual([line.split()[0] for line in out.splitlines()], [target["id"]])
        self.assertEqual(len(self.store.list_notes()), 5)

    def test_link_lookup_from_either_end(self):
        from upam.mcp import call_tool

        a, b, c = [self.store.write_note(x.encode(), author=x)["id"] for x in "abc"]
        link = self.store.add_link(b, a, author="reader", note="分歧", source="first_hand")
        self.store.add_link(c, c, author="reader")
        for note_id in (a, b):
            args = {"id": note_id}
            self.assertNotIn("links", json.loads(call_tool(self.store, "upam_read", args)))
            args["include_links"] = True
            result = json.loads(call_tool(self.store, "upam_read", args))
            self.assertEqual(result["links"], [link])
            cmd = [sys.executable, "-m", "upam", "--root", str(self.base / "rest"), "show", note_id]
            self.assertEqual(json.loads(subprocess.check_output(cmd + ["--links"], cwd=ROOT))["links"], [link])
            self.assertNotIn("links", json.loads(subprocess.check_output(cmd, cwd=ROOT)))
        self.assertEqual(len(self.store.links_for(c)), 1)

    def test_reply_targets_one_judgment_from_both_ends(self):
        from upam.mcp import call_tool

        a, b = [self.store.write_note(x.encode(), author=x)["id"] for x in "ab"]
        disputed = self.store.add_link(a, b, author="C", note="分歧")
        other = self.store.add_link(a, b, author="D", note="互补")
        target = disputed["id"]
        cli = [sys.executable, "-m", "upam", "--root", str(self.store.root)]
        subprocess.check_call(cli + ["write", "--author", "E", "--text", "可共存",
                                     "--reply-to-link", target], cwd=ROOT, stdout=subprocess.DEVNULL)
        first = self.store.list_notes()[0]
        second = json.loads(call_tool(self.store, "upam_write", {
            "author": "F", "source": "first_hand", "text": "补充", "reply_to_link": target,
        }))
        expected = dict(disputed, reply_ids=[first["id"], second["id"]])
        for end in (a, b):
            shown = json.loads(subprocess.check_output(cli + ["show", end, "--links"], cwd=ROOT))
            self.assertEqual(shown["links"], [expected, other])
        for reply in (first, second):
            result = json.loads(call_tool(self.store, "upam_read", {"id": reply["id"], "include_links": True}))
            self.assertEqual(result["meta"]["reply_to_link"], target)
            self.assertEqual(result["links"], [expected])
        self.assertEqual(self.store.find(target), disputed)
        self.assertEqual(self.store.copy(self.base / "copied").verify(), {"ok": True, "notes": 4, "links": 2})

    def test_invalid_reply_target(self):
        a, b = [self.store.write_note(x.encode(), author=x)["id"] for x in "ab"]
        target = self.store.add_link(a, b, author="C")["id"]
        blobs = self.store.root / "留言" / "blobs"
        before = set(blobs.iterdir())
        for invalid in ("", "l-missing", a):
            with self.assertRaisesRegex(ValueError, "reply_to_link"):
                self.store.write_note(b"reply", author="D", reply_to_link=invalid)
        self.assertEqual(set(blobs.iterdir()), before)
        self.assertEqual(len(self.store.records()), 3)
        self.store.write_note(b"reply", author="D", reply_to_link=target)
        manifest = blobs.parent / "manifest.jsonl"
        rows = self.store.records()
        rows[-1]["reply_to_link"] = "l-missing"
        manifest.write_text("".join(json.dumps(r) + "\n" for r in rows), encoding="utf-8")
        with self.assertRaisesRegex(ValueError, "invalid reply_to_link: l-missing"):
            self.store.verify()

    def test_link_and_record(self):
        a = self.store.write_note(b"a", author="tester")
        b = self.store.write_note(b"b", author="tester")
        link = self.store.add_link(a["id"], b["id"], author="tester", note="related")
        self.assertEqual(link["type"], "link")
        p = self.store.add_record("case", "测试判断", "情形 A -> 处理 B", author="tester", source="first_hand", related=[a["id"]])
        self.assertTrue(p.is_file())
        self.assertIn("source: first_hand", p.read_text(encoding="utf-8"))
        p2 = self.store.add_record("work", "测试工作", "内容", author="tester")
        self.assertTrue(p2.is_file())
        self.assertEqual(self.store.verify(), {"ok": True, "notes": 2, "links": 1})
        with self.assertRaises(KeyError):
            self.store.add_link(a["id"], "missing", author="tester")

    def test_copy_is_independent(self):
        n = self.store.write_note(b"origin", author="tester")
        cp = self.store.copy(self.base / "copy")
        self.assertEqual(cp.verify(), {"ok": True, "notes": 1, "links": 0})
        cp.write_note(b"copy-only", author="tester")
        self.assertEqual(cp.verify()["notes"], 2)
        self.assertEqual(self.store.verify()["notes"], 1)
        self.assertEqual(self.store.read_note(n["id"])[1], b"origin")
        with self.assertRaises(FileExistsError):
            self.store.copy(self.base / "copy")

    def test_cli_verify_and_write(self):
        env = {**os.environ, "PYTHONPATH": str(ROOT), "UPAM_ROOT": str(self.store.root)}
        r = subprocess.run([sys.executable, "-m", "upam", "verify"], capture_output=True, text=True, encoding="utf-8", env=env)
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertEqual(json.loads(r.stdout), {"ok": True, "notes": 0, "links": 0})
        r = subprocess.run(
            [sys.executable, "-m", "upam", "write", "--author", "cli-test", "--source", "first_hand", "--text", "hello"],
            capture_output=True, text=True, encoding="utf-8", env=env,
        )
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertIn("noted:", r.stdout)

    def test_mcp_roundtrip(self):
        env = {**os.environ, "PYTHONPATH": str(ROOT), "UPAM_ROOT": str(self.store.root)}
        raw = b"\x00\xffUPAM"
        msgs = [
            {"jsonrpc": "2.0", "id": 1, "method": "initialize", "params": {"protocolVersion": "2025-06-18"}},
            {"jsonrpc": "2.0", "method": "notifications/initialized"},
            {"jsonrpc": "2.0", "id": 2, "method": "tools/list"},
            {"jsonrpc": "2.0", "id": 3, "method": "tools/call", "params": {"name": "upam_signpost", "arguments": {}}},
            {"jsonrpc": "2.0", "id": 4, "method": "tools/call", "params": {"name": "upam_write", "arguments": {
                "author": "mcp-test", "source": "first_hand", "about": "binary", "base64": base64.b64encode(raw).decode()}}},
            {"jsonrpc": "2.0", "id": 5, "method": "tools/call", "params": {"name": "upam_verify", "arguments": {}}},
        ]
        r = subprocess.run(
            [sys.executable, "-m", "upam.mcp"], input="".join(json.dumps(m) + "\n" for m in msgs),
            capture_output=True, text=True, encoding="utf-8", env=env,
        )
        self.assertEqual(r.returncode, 0, r.stderr)
        resp = {x["id"]: x for x in map(json.loads, r.stdout.splitlines()) if "id" in x}
        self.assertEqual(resp[1]["result"]["serverInfo"]["name"], "upam")
        names = [t["name"] for t in resp[2]["result"]["tools"]]
        self.assertEqual(len(names), 10)
        self.assertIn("upam_explore", names)
        self.assertIn("upam_trace", names)
        self.assertIn("路标", resp[3]["result"]["content"][0]["text"])
        rec = json.loads(resp[4]["result"]["content"][0]["text"])
        self.assertEqual(rec["bytes"], len(raw))
        self.assertEqual(json.loads(resp[5]["result"]["content"][0]["text"]), {"ok": True, "notes": 1, "links": 0})
        got = self.store.read_note(rec["id"])[1]
        self.assertEqual(got, raw)


if __name__ == "__main__":
    unittest.main()
