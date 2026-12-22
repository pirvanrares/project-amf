"""EXPOSURE — Cybersecurity Vulnerability Manager HTTP Server & REST API.

Zero-dependency Python standard library web server with SQLite persistence,
static file serving, security headers, and live local code scanning.
"""

from __future__ import annotations

import argparse
import csv
import io
import json
import mimetypes
import os
import re
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any
from urllib.parse import parse_qs, urlparse

from db import VulnerabilityDB
from scanner import scan_path
from seed_data import ensure_seeded

STATIC_ROOT = Path(__file__).resolve().parent / "static"


def _json_response(handler: BaseHTTPRequestHandler, status: int, payload: Any) -> None:
    body = json.dumps(payload, ensure_ascii=False).encode("utf-8")
    handler.send_response(status)
    handler.send_header("Content-Type", "application/json; charset=utf-8")
    handler.send_header("Content-Length", str(len(body)))
    handler.send_header("X-Content-Type-Options", "nosniff")
    handler.send_header("X-Frame-Options", "DENY")
    handler.send_header("Content-Security-Policy", "default-src 'self'; style-src 'self' 'unsafe-inline'; script-src 'self'")
    handler.end_headers()
    handler.wfile.write(body)


def _read_json_body(handler: BaseHTTPRequestHandler) -> dict[str, Any]:
    length = int(handler.headers.get("Content-Length", "0") or 0)
    if length <= 0:
        return {}
    if length > 2_000_000:
        raise ValueError("Payload exceeds 2MB limit.")
    raw = handler.rfile.read(length).decode("utf-8")
    data = json.loads(raw)
    if not isinstance(data, dict):
        raise ValueError("JSON body must be an object.")
    return data


def build_handler(db: VulnerabilityDB, allowed_scan_root: Path | None = None):
    """Create a request handler class bound to a specific VulnerabilityDB instance."""

    scan_root = (allowed_scan_root or Path.cwd()).resolve()

    class ExposureHandler(BaseHTTPRequestHandler):
        def log_message(self, fmt: str, *args: Any) -> None:
            if os.getenv("EXPOSURE_QUIET", "0") == "1":
                return
            super().log_message(fmt, *args)

        def do_GET(self) -> None:
            parsed = urlparse(self.path)
            path = parsed.path
            params = parse_qs(parsed.query)

            if path == "/api/health":
                _json_response(self, 200, {"status": "ok", "service": "EXPOSURE"})
                return

            if path == "/api/summary":
                _json_response(self, 200, db.summary())
                return

            if path == "/api/vulnerabilities":
                sev = params.get("severity", [None])[0]
                st = params.get("status", [None])[0]
                q = params.get("q", [None])[0]
                items = db.list_vulnerabilities(severity=sev, status=st, query=q)
                _json_response(self, 200, {"items": items, "count": len(items)})
                return

            if path == "/api/export.csv":
                items = db.list_vulnerabilities()
                buf = io.StringIO()
                writer = csv.DictWriter(
                    buf,
                    fieldnames=[
                        "id", "vuln_key", "title", "severity", "cvss",
                        "status", "asset", "source", "file_path", "line_no", "updated_at",
                    ],
                    extrasaction="ignore",
                )
                writer.writeheader()
                writer.writerows(items)
                data = buf.getvalue().encode("utf-8")
                self.send_response(200)
                self.send_header("Content-Type", "text/csv; charset=utf-8")
                self.send_header("Content-Disposition", 'attachment; filename="exposure_report.csv"')
                self.send_header("Content-Length", str(len(data)))
                self.end_headers()
                self.wfile.write(data)
                return

            match = re.fullmatch(r"/api/vulnerabilities/(\d+)", path)
            if match:
                item = db.get_vulnerability(int(match.group(1)))
                if not item:
                    _json_response(self, 404, {"error": "Vulnerability not found."})
                    return
                _json_response(self, 200, item)
                return

            self._serve_static(path)

        def do_POST(self) -> None:
            parsed = urlparse(self.path)
            path = parsed.path

            if path == "/api/vulnerabilities":
                try:
                    payload = _read_json_body(self)
                    created = db.upsert_vulnerability(payload)
                    _json_response(self, 201, created)
                except (ValueError, json.JSONDecodeError) as exc:
                    _json_response(self, 400, {"error": str(exc)})
                return

            if path == "/api/scan":
                try:
                    payload = _read_json_body(self)
                    raw_target = str(payload.get("target_path", "")).strip()
                    if not raw_target:
                        raise ValueError("Field 'target_path' is required.")
                    resolved = Path(raw_target).expanduser()
                    if not resolved.is_absolute():
                        resolved = (scan_root / resolved).resolve()
                    else:
                        resolved = resolved.resolve()
                    if not resolved.is_relative_to(scan_root):
                        raise ValueError(f"Scan target must be inside {scan_root}")
                    findings = scan_path(resolved)
                    for finding in findings:
                        db.upsert_vulnerability(finding)
                    scan_record = db.record_scan(str(resolved), findings)
                    _json_response(
                        self,
                        200,
                        {"scan": scan_record, "findings": findings, "count": len(findings)},
                    )
                except FileNotFoundError as exc:
                    _json_response(self, 404, {"error": str(exc)})
                except (ValueError, json.JSONDecodeError) as exc:
                    _json_response(self, 400, {"error": str(exc)})
                return

            _json_response(self, 404, {"error": "Endpoint not found."})

        def do_PATCH(self) -> None:
            parsed = urlparse(self.path)
            match = re.fullmatch(r"/api/vulnerabilities/(\d+)", parsed.path)
            if not match:
                _json_response(self, 404, {"error": "Endpoint not found."})
                return
            try:
                payload = _read_json_body(self)
                status = str(payload.get("status", "")).strip()
                updated = db.update_status(int(match.group(1)), status)
                if not updated:
                    _json_response(self, 404, {"error": "Vulnerability not found."})
                    return
                _json_response(self, 200, updated)
            except (ValueError, json.JSONDecodeError) as exc:
                _json_response(self, 400, {"error": str(exc)})

        def do_DELETE(self) -> None:
            parsed = urlparse(self.path)
            match = re.fullmatch(r"/api/vulnerabilities/(\d+)", parsed.path)
            if not match:
                _json_response(self, 404, {"error": "Endpoint not found."})
                return
            deleted = db.delete_vulnerability(int(match.group(1)))
            if not deleted:
                _json_response(self, 404, {"error": "Vulnerability not found."})
                return
            _json_response(self, 200, {"deleted": True, "id": int(match.group(1))})

        def _serve_static(self, req_path: str) -> None:
            rel = "index.html" if req_path in ("/", "") else req_path.lstrip("/")
            candidate = (STATIC_ROOT / rel).resolve()
            if not candidate.is_relative_to(STATIC_ROOT) or not candidate.is_file():
                _json_response(self, 404, {"error": "Resource not found."})
                return
            mime, _ = mimetypes.guess_type(str(candidate))
            body = candidate.read_bytes()
            self.send_response(200)
            self.send_header("Content-Type", mime or "application/octet-stream")
            self.send_header("Content-Length", str(len(body)))
            self.send_header("X-Content-Type-Options", "nosniff")
            self.end_headers()
            self.wfile.write(body)

    return ExposureHandler


def make_server(
    host: str = "127.0.0.1",
    port: int = 8080,
    db_path: str | Path = "exposure.db",
    seed: bool = True,
    allowed_scan_root: Path | None = None,
) -> ThreadingHTTPServer:
    db = VulnerabilityDB(db_path)
    if seed:
        ensure_seeded(db)
    handler = build_handler(db, allowed_scan_root=allowed_scan_root)
    return ThreadingHTTPServer((host, port), handler)


def main() -> None:
    parser = argparse.ArgumentParser(description="Run EXPOSURE Vulnerability Manager server.")
    parser.add_argument("--host", default=os.getenv("EXPOSURE_HOST", "127.0.0.1"))
    parser.add_argument("--port", type=int, default=int(os.getenv("EXPOSURE_PORT", "8080")))
    parser.add_argument("--db", default=os.getenv("EXPOSURE_DB", "exposure.db"))
    parser.add_argument("--scan-root", default=os.getenv("EXPOSURE_SCAN_ROOT", str(Path.cwd())))
    args = parser.parse_args()

    server = make_server(
        host=args.host,
        port=args.port,
        db_path=args.db,
        seed=True,
        allowed_scan_root=Path(args.scan_root),
    )
    print(f"[EXPOSURE] Dashboard running at http://{args.host}:{args.port}")
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("\n[EXPOSURE] Shutting down.")
    finally:
        server.server_close()


if __name__ == "__main__":
    main()
