"""PlannerAgent — translates a natural-language goal into FACTORY.md + task plan."""

from __future__ import annotations

from pathlib import Path

from amf.agents.base import BaseAgent
from amf.llm_client import extract_json_object
from amf.prompts import PLANNER_SYSTEM_PROMPT
from amf.schemas import FactorySpec, PlannedFile


def _render_factory_md(
    project_name: str,
    goal: str,
    architecture_summary: str,
    target_stack: list[str],
    planned_files: list[PlannedFile],
    acceptance_criteria: list[str],
    security_constraints: list[str],
    model_used: str,
) -> str:
    files_md = "\n".join(
        f"| `{pf.path}` | {pf.category} | {pf.purpose} |" for pf in planned_files
    )
    criteria_md = "\n".join(f"- [ ] {c}" for c in acceptance_criteria)
    security_md = "\n".join(f"- {s}" for s in security_constraints)
    stack_md = ", ".join(target_stack)
    return f"""# FACTORY.md — {project_name}

> Generated autonomously by **PlannerAgent** (`{model_used}`) inside Project A.M.F.

## Objective
{goal}

## Architecture Summary
{architecture_summary}

## Target Stack
{stack_md}

## Planned Artifacts
| Path | Category | Purpose |
| --- | --- | --- |
{files_md}

## Acceptance Criteria
{criteria_md}

## Security Constraints
{security_md}

## Handoff Contract
1. `@PlannerAgent` -> `@BuilderAgent`: Deliver complete `FACTORY.md` specification.
2. `@BuilderAgent` -> `@CheckerAgent`: Write all files inside `workspace/` safely and request verification.
3. `@CheckerAgent` -> `@BuilderAgent` (if defects found): Report exact syntax, security, or test failures for self-healing.
4. `@CheckerAgent` -> `@PlannerAgent` (if green): Certify passing test suite and zero blocking security defects.
"""


class PlannerAgent(BaseAgent):
    """Deconstructs user objective into an executable software specification."""

    def run(self, goal: str, output_spec_path: Path) -> FactorySpec:
        if self.mode == "llm":
            raw = self.llm.chat(
                self.config,
                PLANNER_SYSTEM_PROMPT,
                f"Create a FACTORY.md implementation plan for:\n\n{goal}",
                json_mode=True,
            )
            data = extract_json_object(raw)
            planned_files = [
                PlannedFile(
                    path=str(item["path"]),
                    purpose=str(item.get("purpose", "")),
                    category=str(item.get("category", "module")),
                )
                for item in data.get("planned_files", [])
                if isinstance(item, dict) and item.get("path")
            ]
            spec = FactorySpec(
                project_name=str(data.get("project_name", "AMF Generated App")),
                goal=goal,
                architecture_summary=str(data.get("architecture_summary", "")),
                target_stack=[str(s) for s in data.get("target_stack", ["Python 3.11+"])],
                planned_files=planned_files,
                acceptance_criteria=[str(c) for c in data.get("acceptance_criteria", [])],
                security_constraints=[str(s) for s in data.get("security_constraints", [])],
                markdown_spec=str(data.get("markdown_spec", "")).strip(),
                mode="llm",
                model_used=self.config.model,
            )
            if not spec.markdown_spec:
                spec.markdown_spec = _render_factory_md(
                    spec.project_name,
                    spec.goal,
                    spec.architecture_summary,
                    spec.target_stack,
                    spec.planned_files,
                    spec.acceptance_criteria,
                    spec.security_constraints,
                    spec.model_used,
                )
        else:
            planned_files = [
                PlannedFile("db.py", "SQLite persistence with parameterized queries & posture metrics", "backend"),
                PlannedFile("scanner.py", "AST + regex static Python vulnerability scanner", "backend"),
                PlannedFile("seed_data.py", "Realistic initial vulnerability advisories for demo triage", "data"),
                PlannedFile("app.py", "Zero-dependency ThreadingHTTPServer REST API + static file server", "backend"),
                PlannedFile("static/index.html", "Dark cybersecurity dashboard layout", "ui"),
                PlannedFile("static/style.css", "Responsive dark theme styles", "ui"),
                PlannedFile("static/app.js", "Live API client, filtering, status updates, local scanner UI", "ui"),
                PlannedFile("tests/test_exposure.py", "Automated unit & HTTP integration tests", "test"),
            ]
            target_stack = ["Python 3.11+ (stdlib)", "SQLite3", "HTML5 / CSS3 / Vanilla JS", "AST Static Analyzer"]
            architecture_summary = (
                "Three-layer modular web application: SQLite repository (`db.py`) with strict parameterized queries, "
                "local AST/regex vulnerability scanner (`scanner.py`), ThreadingHTTPServer REST API with security headers "
                "(`app.py`), and an offline-ready dark dashboard (`static/`). Fully verified by `tests/test_exposure.py`."
            )
            acceptance_criteria = [
                "All Python modules parse cleanly with zero syntax errors.",
                "REST API exposes /api/health, /api/summary, /api/vulnerabilities, /api/scan, and /api/export.csv.",
                "Static file serving and scan target resolution block directory traversal attacks.",
                "AST static security scanner flags eval, exec, shell=True, pickle, weak hashes, and SQL interpolation.",
                "Automated unittest suite passes 100% against an ephemeral HTTP server and temp SQLite DB.",
                "Zero CRITICAL or HIGH static security defects in generated code.",
            ]
            security_constraints = [
                "Strictly parameterized SQL (`?` placeholders) — no string concatenation inside execute().",
                "Zero dynamic code execution (no eval/exec) and zero shell=True subprocess calls.",
                "Enforce Path.resolve().is_relative_to(...) for static serving and local scan endpoints.",
                "Emit CSP, X-Content-Type-Options: nosniff, and X-Frame-Options: DENY headers on JSON responses.",
                "Zero hardcoded credentials or API tokens.",
            ]
            model_used = f"{self.config.model} (deterministic-demo)"
            markdown_spec = _render_factory_md(
                project_name="EXPOSURE — Cybersecurity Vulnerability Manager",
                goal=goal,
                architecture_summary=architecture_summary,
                target_stack=target_stack,
                planned_files=planned_files,
                acceptance_criteria=acceptance_criteria,
                security_constraints=security_constraints,
                model_used=model_used,
            )
            spec = FactorySpec(
                project_name="EXPOSURE — Cybersecurity Vulnerability Manager",
                goal=goal,
                architecture_summary=architecture_summary,
                target_stack=target_stack,
                planned_files=planned_files,
                acceptance_criteria=acceptance_criteria,
                security_constraints=security_constraints,
                markdown_spec=markdown_spec,
                mode="demo",
                model_used=model_used,
            )

        output_spec_path.parent.mkdir(parents=True, exist_ok=True)
        output_spec_path.write_text(spec.markdown_spec, encoding="utf-8")

        self.send(
            text=(
                f"Architecture finalized in `{output_spec_path.name}` "
                f"({len(spec.planned_files)} planned modules, {len(spec.acceptance_criteria)} acceptance criteria). "
                "Proceed with module implementation."
            ),
            target_mention="@BuilderAgent",
            phase="PLAN",
            status="idle",
            artifacts=[str(output_spec_path.as_posix())],
            metadata={"project_name": spec.project_name},
        )
        return spec
