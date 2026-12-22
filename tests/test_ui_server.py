"""HTTP integration tests for Project A.M.F. Control Room UI server."""

from __future__ import annotations

import json
import tempfile
import threading
import unittest
import urllib.error
import urllib.request
from pathlib import Path

from amf.config import FactoryConfig
from amf.ui_server import make_ui_server


class TestUIServer(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp = tempfile.TemporaryDirectory()
        base = Path(self.tmp.name)
        cfg = FactoryConfig(
            mode="demo",
            transport="local",
            workspace_dir=base / "ws",
            logs_dir=base / "logs",
            band_inbound_token="secret-unit-token",
        )
        self.server = make_ui_server(cfg, host="127.0.0.1", port=0)
        self.port = self.server.server_address[1]
        self.base = f"http://127.0.0.1:{self.port}"
        self.thread = threading.Thread(target=self.server.serve_forever, daemon=True)
        self.thread.start()

    def tearDown(self) -> None:
        self.server.shutdown()
        self.server.server_close()
        self.tmp.cleanup()

    def test_health_state_and_inbound_auth(self) -> None:
        with urllib.request.urlopen(self.base + "/api/health", timeout=5) as resp:
            self.assertEqual(resp.status, 200)
            self.assertEqual(json.loads(resp.read())["status"], "ok")

        with urllib.request.urlopen(self.base + "/api/state", timeout=5) as resp:
            state = json.loads(resp.read())
            self.assertEqual(len(state["agents"]), 3)

        # Missing bearer token must be rejected
        req_bad = urllib.request.Request(
            self.base + "/api/band/inbound",
            data=json.dumps({"sender": "X", "text": "hi"}).encode("utf-8"),
            headers={"Content-Type": "application/json"},
            method="POST",
        )
        with self.assertRaises(urllib.error.HTTPError) as ctx:
            urllib.request.urlopen(req_bad, timeout=5)
        self.assertEqual(ctx.exception.code, 401)

        # Valid bearer token accepted
        req_ok = urllib.request.Request(
            self.base + "/api/band/inbound",
            data=json.dumps({"sender": "ExternalBAND", "text": "@PlannerAgent ping"}).encode("utf-8"),
            headers={
                "Content-Type": "application/json",
                "Authorization": "Bearer secret-unit-token",
            },
            method="POST",
        )
        with urllib.request.urlopen(req_ok, timeout=5) as resp:
            self.assertEqual(resp.status, 201)
            self.assertTrue(json.loads(resp.read())["recorded"])


if __name__ == "__main__":
    unittest.main()
