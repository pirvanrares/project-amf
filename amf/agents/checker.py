"""CheckerAgent — validates syntax, security hygiene, required files, and unit tests."""

from __future__ import annotations

import ast
import re
import subprocess
import sys
from pathlib import Path

from amf.agents.base import BaseAgent
from amf.llm_client import extract_json_object
from amf.prompts import CHECKER_SYSTEM_PROMPT
from amf.schemas import CheckReport, FactorySpec
from amf.security_rules import scan_directory


def _parse_unittest_counts(output: str) -> tuple[int, int, int]:
    """Extract (total, passed, failed) from Python unittest runner output."""
    ran_match = re.search(r"Ran\s+(\d+)\s+test", output)
    total = int(ran_match.group(1)) if ran_match else 0

    failed = 0
    for pat in (r"failures=(\d+)", r"errors=(\d+)"):
        m = re.search(pat, output)
        if m:
            failed += int(m.group(1))

    if total == 0:
        return 0, 0, 1 if "FAILED" in output or "Error" in output else 0
    if "OK" in output and failed == 0:
        return total, total, 0
    return total, max(0, total - failed), failed


class CheckerAgent(BaseAgent):
    """Autonomous quality & security gate that can route defects back to @BuilderAgent."""

    def run(
        self,
        spec: FactorySpec,
        workspace_dir: Path,
        attempt: int = 1,
        max_retries: int = 3,
    ) -> CheckReport:
        root = workspace_dir.resolve()
        syntax_errors: list[str] = []
        missing_files: list[str] = []

        # 1. Required planned files check
        for pf in spec.planned_files:
            expected = root / pf.path
            if not expected.is_file():
                missing_files.append(pf.path)

        # 2. Syntax validation on every Python file
        for py_file in sorted(root.rglob("*.py")):
            if "__pycache__" in py_file.parts:
                continue
            rel = py_file.relative_to(root).as_posix()
            try:
                ast.parse(py_file.read_text(encoding="utf-8", errors="replace"), filename=rel)
            except SyntaxError as exc:
                syntax_errors.append(f"{rel}:{exc.lineno} — {exc.msg}")

        # 3. Static AST + regex security audit (ignore test files simulating bad patterns)
        security_findings = scan_directory(root, ignore_tests=True)
        blocking = [f for f in security_findings if f.severity in ("CRITICAL", "HIGH")]

        # 4. Execute automated unittest suite inside the generated workspace
        test_output = ""
        tests_dir = root / "tests"
        if tests_dir.is_dir():
            proc = subprocess.run(
                [sys.executable, "-m", "unittest", "discover", "-s", "tests", "-v"],
                cwd=str(root),
                capture_output=True,
                text=True,
                timeout=60,
                shell=False,
            )
            test_output = (proc.stdout + "\n" + proc.stderr).strip()
            tests_total, tests_passed, tests_failed = _parse_unittest_counts(test_output)
            if proc.returncode != 0 and tests_failed == 0:
                tests_failed = 1
                tests_passed = max(0, tests_total - 1)
        else:
            tests_total, tests_passed, tests_failed = 0, 0, 0
            test_output = "No tests/ directory found in workspace."

        passed = (
            len(syntax_errors) == 0
            and len(missing_files) == 0
            and len(blocking) == 0
            and tests_failed == 0
            and (tests_total > 0 or not tests_dir.is_dir())
        )

        # Build concise summary (optionally refined by Checker LLM)
        if passed:
            summary = (
                f"Verification passed ({tests_passed}/{tests_total} tests successful, "
                f"{len(blocking)} blocking security defects, {len(syntax_errors)} syntax errors)."
            )
        else:
            reasons: list[str] = []
            if syntax_errors:
                reasons.append(f"{len(syntax_errors)} syntax error(s)")
            if missing_files:
                reasons.append(f"{len(missing_files)} missing file(s)")
            if blocking:
                first = blocking[0]
                reasons.append(
                    f"{len(blocking)} blocking security defect(s) (e.g. {first.rule_id} in {first.file_path}:{first.line})"
                )
            if tests_failed:
                reasons.append(f"{tests_failed} failed test(s)")
            summary = "Verification FAILED: " + ", ".join(reasons) + "."

        model_used = f"{self.config.model} (deterministic-demo)"
        if self.mode == "llm":
            try:
                raw = self.llm.chat(
                    self.config,
                    CHECKER_SYSTEM_PROMPT,
                    (
                        f"Attempt {attempt} check results:\n"
                        f"Summary: {summary}\n"
                        f"Syntax errors: {syntax_errors}\n"
                        f"Missing files: {missing_files}\n"
                        f"Security findings: {[f.to_dict() for f in blocking]}\n"
                        f"Tests: {tests_passed}/{tests_total} passed\n"
                    ),
                    json_mode=True,
                )
                parsed = extract_json_object(raw)
                if parsed.get("summary"):
                    summary = str(parsed["summary"])
                model_used = self.config.model
            except Exception:
                model_used = f"{self.config.model} (fallback-summary)"

        report = CheckReport(
            attempt=attempt,
            passed=passed,
            syntax_errors=syntax_errors,
            missing_files=missing_files,
            security_findings=security_findings,
            tests_total=tests_total,
            tests_passed=tests_passed,
            tests_failed=tests_failed,
            test_output=test_output,
            summary=summary,
            model_used=model_used,
        )

        if passed:
            self.send(
                text=f"{summary} Ready for final sign-off.",
                target_mention="@PlannerAgent",
                phase="VERIFY",
                status="active",
                artifacts=[],
                metadata={
                    "attempt": attempt,
                    "passed": True,
                    "tests_passed": tests_passed,
                    "tests_total": tests_total,
                    "blocking_findings": 0,
                },
            )
        elif attempt < max_retries:
            self.send(
                text=f"{summary} Triggering autonomous recovery loop (retry {attempt + 1}/{max_retries}).",
                target_mention="@BuilderAgent",
                phase="RECOVER",
                status="active",
                artifacts=[f.file_path for f in blocking],
                metadata={
                    "attempt": attempt,
                    "passed": False,
                    "blocking_findings": len(blocking),
                },
            )
        else:
            self.send(
                text=f"{summary} Max retries ({max_retries}) exhausted; escalating to operator.",
                target_mention="@PlannerAgent",
                phase="ESCALATE",
                status="failed",
                metadata={"attempt": attempt, "passed": False},
            )

        return report
