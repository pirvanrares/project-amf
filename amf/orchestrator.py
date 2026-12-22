"""Autonomous zero-steering orchestrator coordinating Planner -> Builder -> Checker via BAND."""

from __future__ import annotations

import json
import time
from pathlib import Path
from typing import Any, Callable

from amf.agents import BuilderAgent, CheckerAgent, PlannerAgent
from amf.band_bridge import BandBridge, BandTransport, WebhookBandTransport
from amf.config import FactoryConfig
from amf.llm_client import OpenAICompatClient
from amf.schemas import BandMessage, CheckReport, utc_now_iso


def build_transport(config: FactoryConfig) -> BandTransport | None:
    if config.transport == "webhook":
        return WebhookBandTransport(
            webhook_url=config.band_webhook_url,
            api_token=config.band_api_token,
        )
    return None


class FactoryOrchestrator:
    """Runs the full autonomous multi-agent build & verification cycle."""

    def __init__(
        self,
        config: FactoryConfig,
        on_message: Callable[[BandMessage], None] | None = None,
        transport: BandTransport | None = None,
    ) -> None:
        self.config = config
        self.config.logs_dir.mkdir(parents=True, exist_ok=True)
        self.config.workspace_dir.mkdir(parents=True, exist_ok=True)

        resolved_transport = transport if transport is not None else build_transport(config)
        self.band = BandBridge(
            room_name=config.room_name,
            log_file=config.logs_dir / "band_room.jsonl",
            transport=resolved_transport,
            on_message=on_message,
        )
        self.llm = OpenAICompatClient(timeout_seconds=config.timeout_seconds)
        self.planner = PlannerAgent(config.planner, self.band, self.llm, mode=config.mode)
        self.builder = BuilderAgent(config.builder, self.band, self.llm, mode=config.mode)
        self.checker = CheckerAgent(config.checker, self.band, self.llm, mode=config.mode)

    def run(self, goal: str, reset_room_log: bool = True) -> dict[str, Any]:
        started_at = utc_now_iso()
        t0 = time.monotonic()

        if reset_room_log:
            self.band.reset_log()

        spec_path = self.config.logs_dir / "FACTORY_generated.md"
        workspace_spec_path = self.config.workspace_dir / "FACTORY.md"

        self.band.post(
            sender="System",
            role="SYSTEM",
            text=f"New factory objective received: {goal}",
            target_mention="@PlannerAgent",
            phase="INIT",
            status="active",
            metadata={"mode": self.config.mode, "transport": self.config.transport},
        )

        # Stage 1: Planning
        spec = self.planner.run(goal=goal, output_spec_path=spec_path)
        workspace_spec_path.write_text(spec.markdown_spec, encoding="utf-8")

        # Stage 2 & 3: Build <-> Check autonomous loop
        last_report: CheckReport | None = None
        last_artifact = None
        attempts_used = 0

        for attempt in range(1, self.config.max_retries + 1):
            attempts_used = attempt
            last_artifact = self.builder.run(
                spec=spec,
                workspace_dir=self.config.workspace_dir,
                attempt=attempt,
                feedback=last_report,
                simulate_defect_once=self.config.simulate_defect_once,
            )
            last_report = self.checker.run(
                spec=spec,
                workspace_dir=self.config.workspace_dir,
                attempt=attempt,
                max_retries=self.config.max_retries,
            )
            if last_report.passed:
                break

        success = bool(last_report and last_report.passed)
        elapsed_ms = round((time.monotonic() - t0) * 1000, 1)

        self.band.post(
            sender="System",
            role="SYSTEM",
            text=(
                f"Job completed autonomously in {attempts_used} attempt(s) ({elapsed_ms} ms). Handoff cycle successful."
                if success
                else f"Job finished with unresolved defects after {attempts_used} attempt(s)."
            ),
            phase="COMPLETE" if success else "FAILED",
            status="done" if success else "failed",
            artifacts=[str(self.config.workspace_dir.as_posix())],
            metadata={"success": success, "attempts": attempts_used, "elapsed_ms": elapsed_ms},
        )

        run_report: dict[str, Any] = {
            "started_at": started_at,
            "finished_at": utc_now_iso(),
            "elapsed_ms": elapsed_ms,
            "mode": self.config.mode,
            "transport": self.config.transport,
            "room": self.config.room_name,
            "goal": goal,
            "success": success,
            "attempts_used": attempts_used,
            "project_name": spec.project_name,
            "workspace_dir": str(self.config.workspace_dir.as_posix()),
            "spec_file": str(spec_path.as_posix()),
            "agents": [
                {"name": self.planner.name, "role": self.planner.role, "model": self.planner.config.model},
                {"name": self.builder.name, "role": self.builder.role, "model": self.builder.config.model},
                {"name": self.checker.name, "role": self.checker.role, "model": self.checker.config.model},
            ],
            "build": last_artifact.to_dict() if last_artifact else None,
            "check": last_report.to_dict() if last_report else None,
            "message_count": len(self.band.history()),
        }

        report_path = self.config.logs_dir / "last_run_report.json"
        report_path.write_text(json.dumps(run_report, indent=2, ensure_ascii=False), encoding="utf-8")
        return run_report
