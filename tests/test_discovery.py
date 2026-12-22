import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

from upam.core import Store


class DiscoveryTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.base = Path(tmp.name).resolve()
        self.project = self.base / "项目 A"
        self.cwd = self.project / "src" / "lib"
        self.cwd.mkdir(parents=True)
        (self.project / ".git").mkdir()
        self.store = Store.init(self.project / "rest-stop")
        self.env = dict(os.environ, PYTHONPATH=str(Path(__file__).resolve().parents[1]))
        self.env.pop("UPAM_ROOT", None)

    def cli(self, *args):
        return subprocess.run([sys.executable, "-m", "upam", *args], env=self.env,
                              cwd=self.cwd, capture_output=True, text=True, timeout=10)

    def test_nearest_and_explicit_paths(self):
        self.assertEqual(self.cli("discover").stdout.strip(), str(self.store.root))
        local = Store.init(self.cwd)
        self.assertEqual(self.cli("discover").stdout.strip(), str(local.root))
        self.env["UPAM_ROOT"] = str(self.store.root)
        self.assertEqual(self.cli("discover").stdout.strip(), str(self.store.root))
        self.assertEqual(self.cli("--root", ".", "discover").stdout.strip(), str(local.root))
        self.env["UPAM_ROOT"] = str(self.base / "missing")
        self.assertNotEqual(self.cli("discover").returncode, 0)
        self.assertFalse((self.base / "missing").exists())

    def test_nested_repository_boundary(self):
        (self.cwd.parent / ".git").touch()
        self.assertNotEqual(self.cli("discover").returncode, 0)
        self.assertFalse((self.cwd / ".upam").exists())

    def test_generated_config_from_unrelated_directory(self):
        self.store.write_note(b"hello", author="test")
        config = json.loads(self.cli("discover", "--mcp-config").stdout)["mcpServers"]["upam"]
        requests = [
            {"jsonrpc": "2.0", "id": 1, "method": "initialize"},
            {"jsonrpc": "2.0", "method": "notifications/initialized"},
            {"jsonrpc": "2.0", "id": 2, "method": "tools/call", "params": {"name": "upam_verify"}},
        ]
        result = subprocess.run(
            [config["command"], *config["args"]], cwd=self.base, env={**self.env, **config["env"]},
            input="".join(json.dumps(req) + "\n" for req in requests),
            text=True, capture_output=True, timeout=10, check=True,
        )
        init, verify = map(json.loads, result.stdout.splitlines())
        self.assertIn("upam_signpost", init["result"]["instructions"])
        self.assertEqual(json.loads(verify["result"]["content"][0]["text"])["notes"], 1)
