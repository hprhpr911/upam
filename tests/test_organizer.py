import argparse
import json
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path
import tempfile
import threading
import unittest
from unittest.mock import patch

from upam.core import Store
from upam.organizer import run


class Server(BaseHTTPRequestHandler):
    def log_message(self, *args):
        pass

    def do_POST(self):
        body = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
        payload = json.loads(body["messages"][1]["content"])
        self.server.calls.append((self.path, payload))
        refs = [{"id": x["id"], "quote": x["evidence"][:20]} for x in payload["targets"]]
        if self.server.mode == "bad":
            refs[0]["quote"] = "fabricated evidence"
        draft = {"handoff": "核对原文", "findings": [{"observation": "待审", "evidence": refs}]}
        choice = {"finish_reason": self.server.mode if self.server.mode == "length" else "stop",
                  "message": {"content": json.dumps(draft)}}
        self.send_response(200)
        self.end_headers()
        self.wfile.write(json.dumps({"model": body["model"], "choices": [choice]}).encode())


class OrganizerTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.store = Store.init(Path(tmp.name) / "store")
        self.out = Path(tmp.name) / "out"
        self.server = HTTPServer(("127.0.0.1", 0), Server)
        self.server.calls = []
        self.server.mode = "stop"
        threading.Thread(target=self.server.serve_forever, args=(0.02,), daemon=True).start()
        self.addCleanup(self.server.server_close)
        self.addCleanup(self.server.shutdown)
        self.args = argparse.Namespace(output=self.out, port=self.server.server_port, model="first",
                                       context=8192, max_tokens=1536, batches=1, timeout=3,
                                       dry_run=False, status=False)
        self.first = self.store.write_note(b"data", author="A")

    def test_offline_and_recovery(self):
        self.args.dry_run = True
        self.assertEqual(run(self.store, self.args)["next_ids"], [self.first["id"]])
        self.assertEqual(self.server.calls, [])
        self.args.dry_run = False
        with patch("http.client.HTTPConnection.request", side_effect=ConnectionRefusedError):
            with self.assertRaises(ConnectionRefusedError):
                run(self.store, self.args)
        self.assertEqual(self.store.read_note(self.first["id"])[1], b"data")
        for mode in ("bad", "length"):
            self.server.mode = mode
            with self.assertRaises(ValueError):
                run(self.store, self.args)
            self.assertFalse(self.out.exists())
        self.server.mode = "stop"
        self.assertEqual(run(self.store, self.args)["pending"], 0)

    def test_handoff_and_integrity(self):
        run(self.store, self.args)
        self.assertEqual(run(self.store, self.args)["drafts"], [])
        self.assertEqual(len(self.server.calls), 1)
        second = self.store.write_note(b"\x00\xff", author="B", related=[self.first["id"]])
        self.args.model = "second"
        result = run(self.store, self.args)
        path, payload = self.server.calls[-1]
        self.assertEqual(path, "/v1/chat/completions")
        self.assertEqual(payload["previous_handoff"], "核对原文")
        self.assertEqual(payload["context"][0]["id"], self.first["id"])
        self.assertEqual(payload["targets"][0]["evidence"], second["sha256"])
        self.assertEqual(json.loads(Path(result["drafts"][0]).read_text(encoding="utf-8"))["model"], "second")
        self.assertEqual(self.store.records(), [self.first, second])
        (self.store.root / "共识/基础共识.md").write_text("changed", encoding="utf-8")
        with self.assertRaisesRegex(ValueError, "共识"):
            run(self.store, self.args)

    def test_bounded_batches(self):
        self.store.write_note(b"X" * 2400, author="B")
        self.args.batches = 10
        self.assertEqual(run(self.store, self.args)["pending"], 0)
        self.assertEqual(len(self.server.calls), 2)
        self.store.write_note(b"x" * 9000, author="C")
        with self.assertRaisesRegex(ValueError, "超出预算"):
            run(self.store, self.args)
        self.args.status = True
        self.assertEqual(run(self.store, self.args)["pending"], 1)
