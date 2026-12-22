"""Shared base class for all agents communicating through BAND."""

from __future__ import annotations

from amf.band_bridge import BandBridge
from amf.config import AgentModelConfig
from amf.llm_client import OpenAICompatClient
from amf.schemas import BandMessage


class BaseAgent:
    """Base agent with role metadata, BAND handoff helper, and LLM client access."""

    def __init__(
        self,
        config: AgentModelConfig,
        band: BandBridge,
        llm_client: OpenAICompatClient,
        mode: str = "demo",
    ) -> None:
        self.config = config
        self.band = band
        self.llm = llm_client
        self.mode = mode

    @property
    def name(self) -> str:
        return self.config.name

    @property
    def role(self) -> str:
        return self.config.role

    @property
    def handle(self) -> str:
        return self.config.handle

    def send(
        self,
        text: str,
        target_mention: str | None = None,
        phase: str = "HANDOFF",
        status: str = "active",
        artifacts: list[str] | None = None,
        metadata: dict | None = None,
    ) -> BandMessage:
        meta = {"model": self.config.model, "mode": self.mode}
        if metadata:
            meta.update(metadata)
        return self.band.post(
            sender=self.name,
            role=self.role,
            text=text,
            target_mention=target_mention,
            phase=phase,
            status=status,
            artifacts=artifacts,
            metadata=meta,
        )
