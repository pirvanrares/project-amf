"""BAND Room Protocol & Transport Bridge.

Implements `@mention`-based multi-agent room messaging without locking into
unverified proprietary SDK imports. Supports three modes:
  1. `local`   — appends structured JSONL logs (`logs/band_room.jsonl`) powering
                 the built-in Control Room UI (`python -m amf.ui_server`).
  2. `webhook` — posts every handoff message to `BAND_WEBHOOK_URL` (with optional
                 Bearer auth) in addition to local JSONL logging.
  3. `custom`  — subclass `BandTransport` and pass it to `BandBridge` to connect
                 directly to your team's live Starfield Labs / BAND room API or CLI.
"""

from __future__ import annotations

import json
import threading
import urllib.error
import urllib.request
from abc import ABC, abstractmethod
from pathlib import Path
from typing import Callable

from amf.schemas import BandMessage


class BandTransport(ABC):
    """Pluggable transport interface for delivering BAND room messages."""

    @abstractmethod
    def send(self, message: BandMessage) -> None:
        """Deliver a single structured message to the room."""


class WebhookBandTransport(BandTransport):
    """HTTP JSON webhook transport for connecting to an external BAND bridge."""

    def __init__(self, webhook_url: str, api_token: str = "", timeout: int = 15) -> None:
        if not webhook_url:
            raise ValueError("BAND_WEBHOOK_URL must be set when transport='webhook'.")
        self.webhook_url = webhook_url
        self.api_token = api_token
        self.timeout = timeout

    def send(self, message: BandMessage) -> None:
        headers = {"Content-Type": "application/json"}
        if self.api_token:
            headers["Authorization"] = f"Bearer {self.api_token}"
        payload = json.dumps(message.to_dict()).encode("utf-8")
        req = urllib.request.Request(
            self.webhook_url,
            data=payload,
            headers=headers,
            method="POST",
        )
        try:
            with urllib.request.urlopen(req, timeout=self.timeout) as resp:
                resp.read()
        except (urllib.error.HTTPError, urllib.error.URLError) as exc:
            raise RuntimeError(f"BAND webhook delivery failed ({self.webhook_url}): {exc}") from exc


class BandBridge:
    """Thread-safe room manager handling logging, mentions, and handoff routing."""

    def __init__(
        self,
        room_name: str,
        log_file: Path,
        transport: BandTransport | None = None,
        on_message: Callable[[BandMessage], None] | None = None,
    ) -> None:
        self.room_name = room_name
        self.log_file = Path(log_file)
        self.log_file.parent.mkdir(parents=True, exist_ok=True)
        self.transport = transport
        self.on_message = on_message
        self._lock = threading.Lock()
        self._history: list[BandMessage] = []

    def reset_log(self) -> None:
        """Clear previous run history for a clean room session."""
        with self._lock:
            self._history.clear()
            self.log_file.write_text("", encoding="utf-8")

    def post(
        self,
        sender: str,
        role: str,
        text: str,
        target_mention: str | None = None,
        phase: str = "HANDOFF",
        status: str = "active",
        artifacts: list[str] | None = None,
        metadata: dict | None = None,
    ) -> BandMessage:
        """Post a message into the BAND room and hand off via `@mention`."""
        formatted = text.strip()
        if target_mention and not formatted.startswith(target_mention):
            formatted = f"{target_mention} {formatted}"

        msg = BandMessage(
            room=self.room_name,
            sender=sender,
            role=role,
            text=formatted,
            target_mention=target_mention,
            phase=phase,
            status=status,
            artifacts=list(artifacts or []),
            metadata=dict(metadata or {}),
        )

        with self._lock:
            self._history.append(msg)
            with self.log_file.open("a", encoding="utf-8") as fh:
                fh.write(json.dumps(msg.to_dict(), ensure_ascii=False) + "\n")

        if self.transport is not None:
            try:
                self.transport.send(msg)
            except Exception as exc:  # keep local run resilient while surfacing error
                msg.metadata["webhook_error"] = str(exc)

        if self.on_message is not None:
            self.on_message(msg)

        return msg

    def ingest_inbound(self, payload: dict) -> BandMessage:
        """Record an inbound message received from an external BAND room webhook."""
        msg = BandMessage(
            room=str(payload.get("room", self.room_name)),
            sender=str(payload.get("sender", "ExternalUser")),
            role=str(payload.get("role", "EXTERNAL")),
            text=str(payload.get("text", "")),
            target_mention=payload.get("target_mention"),
            phase=str(payload.get("phase", "INBOUND")),
            status="received",
            artifacts=list(payload.get("artifacts", [])),
            metadata={"source": "inbound_webhook"},
        )
        with self._lock:
            self._history.append(msg)
            with self.log_file.open("a", encoding="utf-8") as fh:
                fh.write(json.dumps(msg.to_dict(), ensure_ascii=False) + "\n")
        return msg

    def history(self) -> list[BandMessage]:
        with self._lock:
            return list(self._history)

    def read_log_file(self) -> list[dict]:
        if not self.log_file.is_file():
            return []
        entries: list[dict] = []
        for line in self.log_file.read_text(encoding="utf-8").splitlines():
            line = line.strip()
            if not line:
                continue
            try:
                entries.append(json.loads(line))
            except json.JSONDecodeError:
                continue
        return entries

    def last_mention_for(self, handle: str) -> BandMessage | None:
        with self._lock:
            for msg in reversed(self._history):
                if msg.target_mention == handle:
                    return msg
        return None
