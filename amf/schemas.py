"""Shared structured schemas for BAND handoff messages and factory artifacts."""

from __future__ import annotations

from dataclasses import asdict, dataclass, field
from datetime import datetime, timezone
from typing import Any
import uuid


def utc_now_iso() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds").replace("+00:00", "Z")


@dataclass
class BandMessage:
    """Single message exchanged inside a BAND room."""

    room: str
    sender: str
    role: str
    text: str
    target_mention: str | None = None
    phase: str = "INFO"
    status: str = "sent"
    artifacts: list[str] = field(default_factory=list)
    metadata: dict[str, Any] = field(default_factory=dict)
    message_id: str = field(default_factory=lambda: uuid.uuid4().hex[:12])
    timestamp: str = field(default_factory=utc_now_iso)

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> "BandMessage":
        allowed = {
            "room", "sender", "role", "text", "target_mention",
            "phase", "status", "artifacts", "metadata", "message_id", "timestamp",
        }
        filtered = {k: v for k, v in data.items() if k in allowed}
        return cls(**filtered)


@dataclass
class PlannedFile:
    path: str
    purpose: str
    category: str = "module"


@dataclass
class FactorySpec:
    """Output artifact produced by PlannerAgent (`FACTORY.md` + task graph)."""

    project_name: str
    goal: str
    architecture_summary: str
    target_stack: list[str]
    planned_files: list[PlannedFile]
    acceptance_criteria: list[str]
    security_constraints: list[str]
    markdown_spec: str
    mode: str = "demo"
    model_used: str = "deterministic-planner"

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass
class BuildArtifact:
    """Output artifact produced by BuilderAgent."""

    attempt: int
    workspace_dir: str
    files_written: list[str]
    total_lines: int
    notes: str
    model_used: str = "deterministic-builder"

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass
class SecurityFinding:
    rule_id: str
    severity: str       # CRITICAL | HIGH | MEDIUM | LOW
    file_path: str
    line: int
    title: str
    recommendation: str
    snippet: str = ""

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass
class CheckReport:
    """Output artifact produced by CheckerAgent."""

    attempt: int
    passed: bool
    syntax_errors: list[str]
    missing_files: list[str]
    security_findings: list[SecurityFinding]
    tests_total: int
    tests_passed: int
    tests_failed: int
    test_output: str
    summary: str
    model_used: str = "deterministic-checker"

    @property
    def blocking_findings(self) -> list[SecurityFinding]:
        return [f for f in self.security_findings if f.severity in ("CRITICAL", "HIGH")]

    def to_dict(self) -> dict[str, Any]:
        data = asdict(self)
        data["blocking_count"] = len(self.blocking_findings)
        return data
