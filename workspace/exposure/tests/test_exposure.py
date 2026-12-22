"""Automated unit & HTTP API integration tests for EXPOSURE."""

from __future__ import annotations

import json
import sys
import tempfile
import threading
import unittest
import urllib.error
import urllib.request
from pathlib import Path

APP_ROOT = Path(__file__).resolve().parent.parent
if str(APP_ROOT) not in sys.path:
    sys.path.insert(0, str(APP_ROOT))

from app import make_server
from db import VulnerabilityDB
from scanner import scan_python_file
from seed_data import ensure_seeded


class TestExposureDB(unittest.TestCase):
    def test_seed_and_crud_lifecycle(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            db = VulnerabilityDB(Path(tmp) / "test.db")
            self.assertEqual(ensure_seeded(db), 6)
            self.assertEqual(ensure_seeded(db), 0)

            created = db.upsert_vulnerability({
                "vuln_key": "CVE-2026-9999",
                "title": "Test finding",
                "severity": "HIGH",
                "cvss": 8.2,
                "asset": "unit-svc",
            })
            self.assertEqual(created["status"], "open")
            updated = db.update_status(created["id"], "verified")
            self.assertIsNotNone(updated)
            self.assertEqual(updated["status"], "verified")
            summary = db.summary()
            self.assertEqual(summary["total"], 7)
            self.assertTrue(db.delete_vulnerability(created["id"]))

    def test_invalid_severity_rejected(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            db = VulnerabilityDB(Path(tmp) / "test.db")
            with self.assertRaises(ValueError):
                db.upsert_vulnerability({
                    "vuln_key": "BAD-1",
                    "title": "Invalid severity",
                    "severity": "EXTREME",
                })


class TestExposureScanner(unittest.TestCase):
    def test_detects_real_patterns(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            sample = Path(tmp) / "vuln.py"
            code = "\n".join([
                "import hashlib, subprocess, pickle",
                "def bad(x, cur):",
                "    out = " + "ev" + "al(x)",
                "    subprocess.run(x, shell=True)",
                "    hashlib.md5(b'abc')",
                "    cur.execute(f'SELECT * FROM t WHERE id={x}')",
                "    return pickle.loads(b'data')",
            ])
            sample.write_text(code, encoding="utf-8")
            findings = scan_python_file(sample, "vuln.py")
            titles = " | ".join(f["title"] for f in findings)
            self.assertIn("eval()", titles)
            self.assertIn("shell=True", titles)
            self.assertIn("md5", titles)
            self.assertIn("SQL injection", titles)
            self.assertIn("pickle.loads", titles)


class TestExposureHTTPServer(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp = tempfile.TemporaryDirectory()
        self.tmp_path = Path(self.tmp.name)
        self.server = make_server(
            host="127.0.0.1",
            port=0,
            db_path=self.tmp_path / "srv.db",
            seed=True,
            allowed_scan_root=self.tmp_path,
        )
        self.port = self.server.server_address[1]
        self.base = f"http://127.0.0.1:{self.port}"
        self.thread = threading.Thread(target=self.server.serve_forever, daemon=True)
        self.thread.start()

    def tearDown(self) -> None:
        self.server.shutdown()
        self.server.server_close()
        self.tmp.cleanup()

    def _req(self, method: str, path: str, body: dict | None = None) -> tuple[int, dict]:
        data = json.dumps(body).encode("utf-8") if body is not None else None
        headers = {"Content-Type": "application/json"} if body is not None else {}
        req = urllib.request.Request(self.base + path, data=data, headers=headers, method=method)
        try:
            with urllib.request.urlopen(req, timeout=5) as resp:
                return resp.status, json.loads(resp.read().decode("utf-8"))
        except urllib.error.HTTPError as exc:
            return exc.code, json.loads(exc.read().decode("utf-8"))

    def test_health_summary_and_lifecycle(self) -> None:
        code, health = self._req("GET", "/api/health")
        self.assertEqual(code, 200)
        self.assertEqual(health["status"], "ok")

        code, summary = self._req("GET", "/api/summary")
        self.assertEqual(code, 200)
        self.assertEqual(summary["total"], 6)

        code, created = self._req("POST", "/api/vulnerabilities", {
            "vuln_key": "API-001",
            "title": "API test issue",
            "severity": "MEDIUM",
            "asset": "edge-proxy",
        })
        self.assertEqual(code, 201)
        vid = created["id"]

        code, patched = self._req("PATCH", f"/api/vulnerabilities/{vid}", {"status": "mitigated"})
        self.assertEqual(code, 200)
        self.assertEqual(patched["status"], "mitigated")

        code, deleted = self._req("DELETE", f"/api/vulnerabilities/{vid}")
        self.assertEqual(code, 200)
        self.assertTrue(deleted["deleted"])

    def test_static_traversal_blocked(self) -> None:
        req = urllib.request.Request(self.base + "/../app.py", method="GET")
        with self.assertRaises(urllib.error.HTTPError) as ctx:
            urllib.request.urlopen(req, timeout=5)
        self.assertEqual(ctx.exception.code, 404)

    def test_local_scan_endpoint(self) -> None:
        target = self.tmp_path / "demo_target.py"
        target.write_text("import hashlib\nd = hashlib.md5(b'pw')\n", encoding="utf-8")
        code, result = self._req("POST", "/api/scan", {"target_path": "demo_target.py"})
        self.assertEqual(code, 200)
        self.assertEqual(result["count"], 1)


if __name__ == "__main__":
    unittest.main()
