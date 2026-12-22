"""Unit tests for the AST + regex static security analyzer."""

from __future__ import annotations

import unittest
from pathlib import Path

from amf.security_rules import scan_python_source


class TestSecurityRules(unittest.TestCase):
    def test_flags_all_high_and_critical_patterns(self) -> None:
        sample = Path("examples/sample_vuln_target.py").read_text(encoding="utf-8")
        findings = scan_python_source(sample, "sample_vuln_target.py")
        rule_ids = {f.rule_id for f in findings}
        self.assertIn("AMF-SEC-001", rule_ids)  # dynamic eval
        self.assertIn("AMF-SEC-003", rule_ids)  # shell=True
        self.assertIn("AMF-SEC-004", rule_ids)  # pickle.loads
        self.assertIn("AMF-SEC-005", rule_ids)  # hashlib.md5
        self.assertIn("AMF-SEC-007", rule_ids)  # hardcoded password
        self.assertIn("AMF-SEC-008", rule_ids)  # SQL interpolation

    def test_clean_code_has_zero_findings(self) -> None:
        clean = (
            "import hashlib\n"
            "def hash_token(val: str) -> str:\n"
            "    return hashlib.sha256(val.encode('utf-8')).hexdigest()\n"
        )
        self.assertEqual(scan_python_source(clean, "clean.py"), [])


if __name__ == "__main__":
    unittest.main()
