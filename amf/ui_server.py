"""Live BAND Factory Control Room web UI server (`python -m amf.ui_server`)."""

from __future__ import annotations

import argparse
import hmac
import json
import mimetypes
import os
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any
from urllib.parse import urlparse

from amf.band_bridge import BandBridge
from amf.config import FactoryConfig
from amf.orchestrator import FactoryOrchestrator
from amf.run import DEFAULT_GOAL

WEB_UI_ROOT = Path(__file__).resolve().parent.parent / "web_ui"


class FactoryController:
    """Thread-safe controller backing the Control Room UI."""

    def __init__(self, config: FactoryConfig) -> None:
        self.config = config
        self.lock = threading.Lock()
        self.running = False
        self.last_error: str | None = None
        self.band = BandBridge(
            room_name=config.room_name,
            log_file=config.logs_dir / "band_room.jsonl",
        )

    def trigger_run(self, goal: str, mode: str, demo_self_heal: bool = False) -> bool:
        with self.lock:
            if self.running:
                return False
            self.running = True
            self.last_error = None

        def _worker() -> None:
            try:
                run_cfg = FactoryConfig.from_env()
                run_cfg.mode = mode if mode in ("demo", "llm") else run_cfg.mode
                run_cfg.simulate_defect_once = bool(demo_self_heal)
                run_cfg.logs_dir = self.config.logs_dir
                run_cfg.workspace_dir = self.config.workspace_dir
                orch = FactoryOrchestrator(config=run_cfg)
                orch.run(goal=goal or DEFAULT_GOAL)
            except Exception as exc:
                with self.lock:
                    self.last_error = str(exc)
            finally:
                with self.lock:
                    self.running = False

        threading.Thread(target=_worker, daemon=True).start()
        return True

    def state(self) -> dict[str, Any]:
        report_path = self.config.logs_dir / "last_run_report.json"
        spec_path = self.config.logs_dir / "FACTORY_generated.md"
        report = None
        if report_path.is_file():
            try:
                report = json.loads(report_path.read_text(encoding="utf-8"))
            except json.JSONDecodeError:
                report = None
        spec_md = spec_path.read_text(encoding="utf-8") if spec_path.is_file() else ""
        messages = self.band.read_log_file()
        with self.lock:
            is_running = self.running
            err = self.last_error
        return {
            "room": self.config.room_name,
            "running": is_running,
            "last_error": err,
            "default_mode": self.config.mode,
            "transport": self.config.transport,
            "default_goal": DEFAULT_GOAL,
            "exposure_url": f"http://localhost:{self.config.exposure_port}",
            "agents": [
                {"name": self.config.planner.name, "role": "PLANNER", "model": self.config.planner.model},
                {"name": self.config.builder.name, "role": "BUILDER", "model": self.config.builder.model},
                {"name": self.config.checker.name, "role": "CHECKER", "model": self.config.checker.model},
            ],
            "messages": messages,
            "report": report,
            "factory_md": spec_md,
        }


def _send_json(handler: BaseHTTPRequestHandler, status: int, payload: Any) -> None:
    body = json.dumps(payload, ensure_ascii=False).encode("utf-8")
    handler.send_response(status)
    handler.send_header("Content-Type", "application/json; charset=utf-8")
    handler.send_header("Content-Length", str(len(body)))
    handler.send_header("X-Content-Type-Options", "nosniff")
    handler.end_headers()
    handler.wfile.write(body)


def _read_json(handler: BaseHTTPRequestHandler) -> dict[str, Any]:
    length = int(handler.headers.get("Content-Length", "0") or 0)
    if length <= 0:
        return {}
    if length > 1_000_000:
        raise ValueError("Payload too large.")
    data = json.loads(handler.rfile.read(length).decode("utf-8"))
    if not isinstance(data, dict):
        raise ValueError("Expected JSON object.")
    return data


def build_ui_handler(controller: FactoryController):
    class UIHandler(BaseHTTPRequestHandler):
        def log_message(self, fmt: str, *args: Any) -> None:
            if os.getenv("AMF_UI_QUIET", "0") == "1":
                return
            super().log_message(fmt, *args)

        def do_GET(self) -> None:
            path = urlparse(self.path).path
            if path == "/api/health":
                _send_json(self, 200, {"status": "ok", "service": "PROJECT-AMF-UI"})
                return
            if path == "/api/state":
                _send_json(self, 200, controller.state())
                return
            if path == "/api/messages":
                _send_json(self, 200, {"messages": controller.band.read_log_file()})
                return
            if path == "/api/artifacts/factory":
                spec_path = controller.config.logs_dir / "FACTORY_generated.md"
                text = spec_path.read_text(encoding="utf-8") if spec_path.is_file() else ""
                _send_json(self, 200, {"content": text})
                return
            if path == "/api/artifacts/report":
                report_path = controller.config.logs_dir / "last_run_report.json"
                if not report_path.is_file():
                    _send_json(self, 404, {"error": "No report yet."})
                    return
                _send_json(self, 200, json.loads(report_path.read_text(encoding="utf-8")))
                return

            rel = "index.html" if path in ("/", "") else path.lstrip("/")
            candidate = (WEB_UI_ROOT / rel).resolve()
            if not candidate.is_relative_to(WEB_UI_ROOT.resolve()) or not candidate.is_file():
                _send_json(self, 404, {"error": "Not found."})
                return
            mime, _ = mimetypes.guess_type(str(candidate))
            body = candidate.read_bytes()
            self.send_response(200)
            self.send_header("Content-Type", mime or "application/octet-stream")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)

        def do_POST(self) -> None:
            path = urlparse(self.path).path
            if path == "/api/run":
                try:
                    payload = _read_json(self)
                except (ValueError, json.JSONDecodeError) as exc:
                    _send_json(self, 400, {"error": str(exc)})
                    return
                started = controller.trigger_run(
                    goal=str(payload.get("goal", DEFAULT_GOAL)).strip() or DEFAULT_GOAL,
                    mode=str(payload.get("mode", controller.config.mode)).lower(),
                    demo_self_heal=bool(payload.get("demo_self_heal", False)),
                )
                if not started:
                    _send_json(self, 409, {"error": "A factory run is already in progress."})
                    return
                _send_json(self, 202, {"started": True})
                return

            if path == "/api/band/inbound":
                expected = controller.config.band_inbound_token
                if expected:
                    auth = self.headers.get("Authorization", "")
                    token = auth.removeprefix("Bearer ").strip()
                    if not hmac.compare_digest(token, expected):
                        _send_json(self, 401, {"error": "Unauthorized inbound webhook token."})
                        return
                try:
                    payload = _read_json(self)
                    msg = controller.band.ingest_inbound(payload)
                    _send_json(self, 201, {"recorded": True, "message": msg.to_dict()})
                except (ValueError, json.JSONDecodeError) as exc:
                    _send_json(self, 400, {"error": str(exc)})
                return

            _send_json(self, 404, {"error": "Not found."})

    return UIHandler


def make_ui_server(config: FactoryConfig, host: str | None = None, port: int | None = None) -> ThreadingHTTPServer:
    controller = FactoryController(config)
    return ThreadingHTTPServer((host or config.ui_host, config.ui_port if port is None else port), build_ui_handler(controller))


def main() -> None:
    parser = argparse.ArgumentParser(description="Start Project A.M.F. BAND Control Room UI.")
    parser.add_argument("--host", default=None)
    parser.add_argument("--port", type=int, default=None)
    args = parser.parse_args()

    cfg = FactoryConfig.from_env()
    host = args.host or cfg.ui_host
    port = cfg.ui_port if args.port is None else args.port
    server = make_ui_server(cfg, host=host, port=port)
    print(f"[PROJECT A.M.F.] Control Room UI running at http://{host}:{port}")
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("\n[PROJECT A.M.F.] Shutting down Control Room UI.")
    finally:
        server.server_close()


if __name__ == "__main__":
    main()
