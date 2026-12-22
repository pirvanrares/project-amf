"""End-to-end tests for Project A.M.F. autonomous multi-agent pipeline."""

from __future__ import annotations

import json
import tempfile
import unittest
from pathlib import Path

from amf.config import FactoryConfig
from amf.orchestrator import FactoryOrchestrator
from amf.llm_client import extract_json_object


class TestFactoryPipeline(unittest.TestCase):
    def test_clean_autonomous_run(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            base = Path(tmp)
            cfg = FactoryConfig(
                mode="demo",
                transport="local",
                workspace_dir=base / "ws",
                logs_dir=base / "logs",
                max_retries=2,
            )
            orch = FactoryOrchestrator(cfg)
            report = orch.run("Build EXPOSURE vulnerability manager")

            self.assertTrue(report["success"])
            self.assertEqual(report["attempts_used"], 1)
            self.assertGreater(report["check"]["tests_passed"], 0)
            self.assertEqual(report["check"]["tests_failed"], 0)
            self.assertEqual(report["check"]["blocking_count"], 0)
            self.assertTrue((base / "ws" / "FACTORY.md").is_file())
            self.assertTrue((base / "logs" / "band_room.jsonl").is_file())
            self.assertTrue((base / "logs" / "last_run_report.json").is_file())

    def test_self_healing_recovery_loop(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            base = Path(tmp)
            cfg = FactoryConfig(
                mode="demo",
                transport="local",
                workspace_dir=base / "ws",
                logs_dir=base / "logs",
                max_retries=3,
                simulate_defect_once=True,
            )
            orch = FactoryOrchestrator(cfg)
            report = orch.run("Build EXPOSURE with self-heal demo")

            self.assertTrue(report["success"])
            self.assertEqual(report["attempts_used"], 2)
            entries = [
                json.loads(line)
                for line in (base / "logs" / "band_room.jsonl").read_text(encoding="utf-8").splitlines()
                if line.strip()
            ]
            phases = [e["phase"] for e in entries]
            self.assertIn("RECOVER", phases)
            self.assertIn("VERIFY", phases)
            self.assertFalse((base / "ws" / "legacy_helper.py").exists())

    def test_json_fence_extractor(self) -> None:
        raw = 'Here is the plan:\n```json\n{"ok": true, "files": []}\n```'
        parsed = extract_json_object(raw)
        self.assertTrue(parsed["ok"])


if __name__ == "__main__":
    unittest.main()
