"""Unit tests for the BAND Room Protocol & Transport Bridge."""

from __future__ import annotations

import json
import tempfile
import unittest
from pathlib import Path

from amf.band_bridge import BandBridge, BandTransport
from amf.schemas import BandMessage


class RecordingTransport(BandTransport):
    def __init__(self) -> None:
        self.sent: list[BandMessage] = []

    def send(self, message: BandMessage) -> None:
        self.sent.append(message)


class TestBandBridge(unittest.TestCase):
    def test_mention_prefix_jsonl_and_transport(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            log_file = Path(tmp) / "room.jsonl"
            transport = RecordingTransport()
            bridge = BandBridge(room_name="#factory-room-01", log_file=log_file, transport=transport)

            msg = bridge.post(
                sender="Planner Agent",
                role="PLANNER",
                text="Architecture finalized.",
                target_mention="@BuilderAgent",
                phase="PLAN",
            )
            self.assertTrue(msg.text.startswith("@BuilderAgent"))
            self.assertEqual(len(transport.sent), 1)
            entries = bridge.read_log_file()
            self.assertEqual(len(entries), 1)
            self.assertEqual(entries[0]["target_mention"], "@BuilderAgent")
            self.assertIsNotNone(bridge.last_mention_for("@BuilderAgent"))

    def test_inbound_webhook_ingestion(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            log_file = Path(tmp) / "room.jsonl"
            bridge = BandBridge(room_name="#factory-room-01", log_file=log_file)
            msg = bridge.ingest_inbound({
                "sender": "JudgeBot",
                "role": "EXTERNAL",
                "text": "@PlannerAgent status check",
                "target_mention": "@PlannerAgent",
            })
            self.assertEqual(msg.metadata["source"], "inbound_webhook")
            lines = [json.loads(line) for line in log_file.read_text(encoding="utf-8").splitlines()]
            self.assertEqual(len(lines), 1)
            self.assertEqual(lines[0]["sender"], "JudgeBot")


if __name__ == "__main__":
    unittest.main()
