"""Configuration management for Project A.M.F.

Reads settings from environment variables (and optionally a local `.env` file)
with safe defaults so the system runs out-of-the-box in deterministic demo mode
and seamlessly switches to open-weight LLM endpoints (Ollama, vLLM, LM Studio,
OpenRouter, Groq, Together, Hugging Face) or BAND webhook transport.
"""

from __future__ import annotations

import os
from dataclasses import dataclass, field
from pathlib import Path


def load_dotenv(env_path: Path | None = None) -> None:
    """Load simple KEY=VALUE lines from `.env` without external dependencies."""
    path = env_path or Path(".env")
    if not path.is_file():
        return
    for raw_line in path.read_text(encoding="utf-8").splitlines():
        line = raw_line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, value = line.split("=", 1)
        key = key.strip()
        value = value.strip().strip('"').strip("'")
        if key and key not in os.environ:
            os.environ[key] = value


@dataclass
class AgentModelConfig:
    """Model configuration per agent role (OpenAI-compatible endpoint)."""

    name: str
    role: str
    handle: str
    model: str
    base_url: str
    api_key: str = ""
    temperature: float = 0.2


@dataclass
class FactoryConfig:
    """Top-level configuration for the multi-agent factory run."""

    mode: str = "demo"                  # "demo" | "llm"
    transport: str = "local"            # "local" | "webhook"
    room_name: str = "#factory-room-01"
    workspace_dir: Path = field(default_factory=lambda: Path("workspace/exposure"))
    logs_dir: Path = field(default_factory=lambda: Path("logs"))
    max_retries: int = 3
    ui_host: str = "127.0.0.1"
    ui_port: int = 8765
    exposure_port: int = 8080
    band_webhook_url: str = ""
    band_api_token: str = ""
    band_inbound_token: str = ""
    timeout_seconds: int = 120
    simulate_defect_once: bool = False

    planner: AgentModelConfig = field(
        default_factory=lambda: AgentModelConfig(
            name="Planner Agent",
            role="PLANNER",
            handle="@PlannerAgent",
            model="llama3.1:70b",
            base_url="http://localhost:11434/v1",
            temperature=0.2,
        )
    )
    builder: AgentModelConfig = field(
        default_factory=lambda: AgentModelConfig(
            name="Builder Agent",
            role="BUILDER",
            handle="@BuilderAgent",
            model="qwen2.5-coder:32b",
            base_url="http://localhost:11434/v1",
            temperature=0.1,
        )
    )
    checker: AgentModelConfig = field(
        default_factory=lambda: AgentModelConfig(
            name="Checker Agent",
            role="CHECKER",
            handle="@CheckerAgent",
            model="mistral:latest",
            base_url="http://localhost:11434/v1",
            temperature=0.0,
        )
    )

    @classmethod
    def from_env(cls, env_path: Path | None = None) -> "FactoryConfig":
        load_dotenv(env_path)
        default_base = os.getenv("LLM_BASE_URL", "http://localhost:11434/v1")
        default_key = os.getenv("LLM_API_KEY", "")

        return cls(
            mode=os.getenv("AMF_MODE", "demo").lower(),
            transport=os.getenv("BAND_TRANSPORT", "local").lower(),
            room_name=os.getenv("BAND_ROOM", "#factory-room-01"),
            workspace_dir=Path(os.getenv("AMF_WORKSPACE", "workspace/exposure")),
            logs_dir=Path(os.getenv("AMF_LOGS_DIR", "logs")),
            max_retries=int(os.getenv("AMF_MAX_RETRIES", "3")),
            ui_host=os.getenv("AMF_UI_HOST", "127.0.0.1"),
            ui_port=int(os.getenv("AMF_UI_PORT", "8765")),
            exposure_port=int(os.getenv("EXPOSURE_PORT", "8080")),
            band_webhook_url=os.getenv("BAND_WEBHOOK_URL", ""),
            band_api_token=os.getenv("BAND_API_TOKEN", ""),
            band_inbound_token=os.getenv("BAND_INBOUND_TOKEN", ""),
            timeout_seconds=int(os.getenv("LLM_TIMEOUT_SECONDS", "120")),
            planner=AgentModelConfig(
                name="Planner Agent",
                role="PLANNER",
                handle="@PlannerAgent",
                model=os.getenv("PLANNER_MODEL", "llama3.1:70b"),
                base_url=os.getenv("PLANNER_BASE_URL", default_base),
                api_key=os.getenv("PLANNER_API_KEY", default_key),
                temperature=float(os.getenv("PLANNER_TEMPERATURE", "0.2")),
            ),
            builder=AgentModelConfig(
                name="Builder Agent",
                role="BUILDER",
                handle="@BuilderAgent",
                model=os.getenv("BUILDER_MODEL", "qwen2.5-coder:32b"),
                base_url=os.getenv("BUILDER_BASE_URL", default_base),
                api_key=os.getenv("BUILDER_API_KEY", default_key),
                temperature=float(os.getenv("BUILDER_TEMPERATURE", "0.1")),
            ),
            checker=AgentModelConfig(
                name="Checker Agent",
                role="CHECKER",
                handle="@CheckerAgent",
                model=os.getenv("CHECKER_MODEL", "mistral:latest"),
                base_url=os.getenv("CHECKER_BASE_URL", default_base),
                api_key=os.getenv("CHECKER_API_KEY", default_key),
                temperature=float(os.getenv("CHECKER_TEMPERATURE", "0.0")),
            ),
        )
