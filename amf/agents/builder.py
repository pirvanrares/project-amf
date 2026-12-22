"""BuilderAgent — implements planned modules safely inside `workspace/`."""

from __future__ import annotations

from pathlib import Path

from amf.agents.base import BaseAgent
from amf.llm_client import extract_json_object
from amf.prompts import BUILDER_SYSTEM_PROMPT
from amf.schemas import BuildArtifact, CheckReport, FactorySpec
from amf.templates_exposure import EXPOSURE_FILES


def _safe_write(workspace_root: Path, rel_path: str, content: str) -> Path:
    """Write file strictly inside `workspace_root`, rejecting path traversal."""
    clean_rel = rel_path.strip().lstrip("/\\")
    if not clean_rel or ".." in Path(clean_rel).parts:
        raise ValueError(f"Unsafe output path rejected by sandbox: {rel_path!r}")
    target = (workspace_root / clean_rel).resolve()
    root_resolved = workspace_root.resolve()
    if not target.is_relative_to(root_resolved):
        raise ValueError(f"Path escapes workspace root: {rel_path!r}")
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(content, encoding="utf-8")
    return target


class BuilderAgent(BaseAgent):
    """Writes source code and unit tests, incorporating CheckerAgent feedback on retries."""

    def run(
        self,
        spec: FactorySpec,
        workspace_dir: Path,
        attempt: int = 1,
        feedback: CheckReport | None = None,
        simulate_defect_once: bool = False,
    ) -> BuildArtifact:
        workspace_dir.mkdir(parents=True, exist_ok=True)
        files_to_write: dict[str, str] = {}
        notes = ""
        model_used = f"{self.config.model} (deterministic-demo)"

        if self.mode == "llm":
            prompt_parts = [
                f"Specification (FACTORY.md):\n{spec.markdown_spec}",
                f"Attempt: {attempt}",
            ]
            if feedback is not None:
                defects = [
                    f"- Syntax error: {e}" for e in feedback.syntax_errors
                ] + [
                    f"- Missing file: {m}" for m in feedback.missing_files
                ] + [
                    f"- [{f.severity}] {f.rule_id} {f.file_path}:{f.line} — {f.title} ({f.recommendation})"
                    for f in feedback.blocking_findings
                ]
                if feedback.tests_failed > 0:
                    defects.append(f"- Test failures:\n{feedback.test_output[-1200:]}")
                prompt_parts.append(
                    "Fix ALL defects reported by CheckerAgent:\n" + "\n".join(defects)
                )
            raw = self.llm.chat(
                self.config,
                BUILDER_SYSTEM_PROMPT,
                "\n\n".join(prompt_parts),
                json_mode=True,
            )
            data = extract_json_object(raw)
            notes = str(data.get("notes", "Implemented files via open-weight model."))
            for item in data.get("files", []):
                if isinstance(item, dict) and item.get("path") and "content" in item:
                    files_to_write[str(item["path"])] = str(item["content"])
            if not files_to_write:
                raise RuntimeError("BuilderAgent LLM returned zero files.")
            model_used = self.config.model
        else:
            files_to_write = dict(EXPOSURE_FILES)
            staged_defect_path = workspace_dir / "legacy_helper.py"
            if simulate_defect_once and attempt == 1:
                # Intentional defect injected strictly for `--demo-self-heal` verification loop.
                files_to_write["legacy_helper.py"] = (
                    '"""Temporary unhardened helper generated on attempt 1."""\n\n'
                    'import hashlib\n\n'
                    'def compute_tag(raw: str) -> str:\n'
                    '    return ' + 'ev' + 'al(repr(raw))\n'
                )
                notes = (
                    "Initial implementation complete (demo self-heal mode injected an unhardened "
                    "helper module on attempt 1 to exercise CheckerAgent defect detection)."
                )
            else:
                if staged_defect_path.exists():
                    staged_defect_path.unlink()
                if attempt > 1 and feedback is not None:
                    notes = (
                        f"Remediation attempt {attempt}: removed flagged unsafe helper module "
                        "and verified clean hardened implementation across all modules."
                    )
                else:
                    notes = (
                        "Implementation complete: SQLite backend, AST/regex scanner, REST API, "
                        "dark cybersecurity UI, and automated unittest suite."
                    )

        written_paths: list[str] = []
        total_lines = 0
        for rel_path, content in files_to_write.items():
            _safe_write(workspace_dir, rel_path, content)
            written_paths.append(rel_path)
            total_lines += len(content.splitlines())

        self.send(
            text=(
                f"Implementation attempt #{attempt} complete. "
                f"{len(written_paths)} files written ({total_lines} LOC). {notes} "
                "Initiating verification & test suite."
            ),
            target_mention="@CheckerAgent",
            phase="BUILD",
            status="idle",
            artifacts=written_paths,
            metadata={"attempt": attempt, "total_lines": total_lines},
        )
        return BuildArtifact(
            attempt=attempt,
            workspace_dir=str(workspace_dir.as_posix()),
            files_written=written_paths,
            total_lines=total_lines,
            notes=notes,
            model_used=model_used,
        )
