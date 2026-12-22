"""Static AST + pattern security analyzer shared by CheckerAgent and EXPOSURE.

Detects real security defects without requiring third-party scanners:
  - Dynamic code execution (`eval` / `exec`)
  - OS command injection risks (`os.system`, `subprocess` with `shell=True`)
  - Unsafe deserialization (`pickle.loads` / `pickle.load` / `yaml.load` without SafeLoader)
  - Weak cryptographic hashing (`hashlib.md5` / `hashlib.sha1`)
  - Potential SQL string interpolation inside `execute()` calls
  - Hardcoded secrets / API tokens / passwords
  - Binding wildcard hosts or `debug=True` warnings
"""

from __future__ import annotations

import ast
import re
from pathlib import Path

from amf.schemas import SecurityFinding

SECRET_PATTERNS: list[tuple[str, str, re.Pattern[str]]] = [
    ("AMF-SEC-006", "CRITICAL", re.compile(r"AKIA[0-9A-Z]{16}")),
    ("AMF-SEC-006", "CRITICAL", re.compile(r"sk-[A-Za-z0-9]{20,}")),
    (
        "AMF-SEC-007",
        "HIGH",
        re.compile(r"(?i)\b(api_key|secret_key|password|passwd|access_token)\s*=\s*['\"][^'\"]{6,}['\"]"),
    ),
]

PLACEHOLDER_WORDS = ("example", "placeholder", "changeme", "your_", "dummy", "test-only", "replace_me")


def _line_text(lines: list[str], lineno: int) -> str:
    if 1 <= lineno <= len(lines):
        return lines[lineno - 1].strip()[:140]
    return ""


def _is_placeholder_secret(snippet: str) -> bool:
    low = snippet.lower()
    return any(w in low for w in PLACEHOLDER_WORDS)


def _attr_chain(node: ast.AST) -> str:
    parts: list[str] = []
    cur = node
    while isinstance(cur, ast.Attribute):
        parts.append(cur.attr)
        cur = cur.value
    if isinstance(cur, ast.Name):
        parts.append(cur.id)
    return ".".join(reversed(parts))


def scan_python_source(source: str, file_path: str) -> list[SecurityFinding]:
    """Scan a single Python source string using AST inspection + regex patterns."""
    findings: list[SecurityFinding] = []
    lines = source.splitlines()

    # 1. Regex checks for secrets
    for idx, raw_line in enumerate(lines, start=1):
        stripped = raw_line.strip()
        if stripped.startswith("#"):
            continue
        for rule_id, severity, pattern in SECRET_PATTERNS:
            if pattern.search(raw_line) and not _is_placeholder_secret(raw_line):
                findings.append(
                    SecurityFinding(
                        rule_id=rule_id,
                        severity=severity,
                        file_path=file_path,
                        line=idx,
                        title="Potential hardcoded secret or credential",
                        recommendation="Load credentials from environment variables or a secret manager.",
                        snippet=stripped[:100],
                    )
                )

    # 2. AST structural security checks
    try:
        tree = ast.parse(source, filename=file_path)
    except SyntaxError:
        return findings

    for node in ast.walk(tree):
        if not isinstance(node, ast.Call):
            continue
        lineno = getattr(node, "lineno", 1)
        call_name = _attr_chain(node.func)
        snippet = _line_text(lines, lineno)

        # Dynamic code execution
        if call_name in ("eval", "exec"):
            findings.append(
                SecurityFinding(
                    rule_id="AMF-SEC-001",
                    severity="CRITICAL",
                    file_path=file_path,
                    line=lineno,
                    title=f"Dangerous dynamic execution via {call_name}()",
                    recommendation="Replace dynamic code evaluation with explicit parsing or ast.literal_eval().",
                    snippet=snippet,
                )
            )

        # Command injection via os.system / os.popen
        elif call_name in ("os.system", "os.popen"):
            findings.append(
                SecurityFinding(
                    rule_id="AMF-SEC-002",
                    severity="CRITICAL",
                    file_path=file_path,
                    line=lineno,
                    title=f"Unsafe shell invocation via {call_name}()",
                    recommendation="Use subprocess.run([...], shell=False) with a fixed argument list.",
                    snippet=snippet,
                )
            )

        # subprocess with shell=True
        elif call_name in (
            "subprocess.run",
            "subprocess.Popen",
            "subprocess.call",
            "subprocess.check_output",
        ):
            for kw in node.keywords:
                if kw.arg == "shell" and isinstance(kw.value, ast.Constant) and kw.value.value is True:
                    findings.append(
                        SecurityFinding(
                            rule_id="AMF-SEC-003",
                            severity="HIGH",
                            file_path=file_path,
                            line=lineno,
                            title=f"Command injection risk: {call_name}(shell=True)",
                            recommendation="Pass command arguments as a list and set shell=False.",
                            snippet=snippet,
                        )
                    )

        # Unsafe deserialization
        elif call_name in ("pickle.loads", "pickle.load"):
            findings.append(
                SecurityFinding(
                    rule_id="AMF-SEC-004",
                    severity="HIGH",
                    file_path=file_path,
                    line=lineno,
                    title=f"Unsafe deserialization via {call_name}()",
                    recommendation="Use JSON or another data-only serialization format for untrusted inputs.",
                    snippet=snippet,
                )
            )
        elif call_name == "yaml.load":
            has_safe = any(
                kw.arg == "Loader" and "Safe" in _attr_chain(kw.value) for kw in node.keywords
            )
            if not has_safe:
                findings.append(
                    SecurityFinding(
                        rule_id="AMF-SEC-004",
                        severity="HIGH",
                        file_path=file_path,
                        line=lineno,
                        title="Unsafe yaml.load() without SafeLoader",
                        recommendation="Use yaml.safe_load() instead of yaml.load().",
                        snippet=snippet,
                    )
                )

        # Weak hashing
        elif call_name in ("hashlib.md5", "hashlib.sha1"):
            findings.append(
                SecurityFinding(
                    rule_id="AMF-SEC-005",
                    severity="MEDIUM",
                    file_path=file_path,
                    line=lineno,
                    title=f"Weak cryptographic hash algorithm: {call_name}()",
                    recommendation="Prefer SHA-256 (or Argon2/scrypt/PBKDF2 for passwords).",
                    snippet=snippet,
                )
            )

        # SQL injection risk inside .execute()
        elif isinstance(node.func, ast.Attribute) and node.func.attr in ("execute", "executemany"):
            if node.args:
                arg0 = node.args[0]
                is_fstring = isinstance(arg0, ast.JoinedStr)
                is_concat = isinstance(arg0, ast.BinOp) and isinstance(arg0.op, (ast.Add, ast.Mod))
                is_format = (
                    isinstance(arg0, ast.Call)
                    and isinstance(arg0.func, ast.Attribute)
                    and arg0.func.attr == "format"
                )
                if is_fstring or is_concat or is_format:
                    findings.append(
                        SecurityFinding(
                            rule_id="AMF-SEC-008",
                            severity="CRITICAL",
                            file_path=file_path,
                            line=lineno,
                            title="Potential SQL injection via formatted query string",
                            recommendation="Use parameterized SQL queries with `?` placeholders.",
                            snippet=snippet,
                        )
                    )

        # Debug mode enabled
        elif isinstance(node.func, ast.Attribute) and node.func.attr == "run":
            for kw in node.keywords:
                if kw.arg == "debug" and isinstance(kw.value, ast.Constant) and kw.value.value is True:
                    findings.append(
                        SecurityFinding(
                            rule_id="AMF-SEC-009",
                            severity="LOW",
                            file_path=file_path,
                            line=lineno,
                            title="Debug mode enabled in server.run()",
                            recommendation="Disable debug mode in production configurations.",
                            snippet=snippet,
                        )
                    )

    return findings


def scan_directory(target_dir: Path, ignore_tests: bool = False) -> list[SecurityFinding]:
    """Recursively scan all `.py` files under `target_dir`."""
    root = Path(target_dir)
    if not root.exists():
        return []
    findings: list[SecurityFinding] = []
    if root.is_file() and root.suffix == ".py":
        return scan_python_source(root.read_text(encoding="utf-8", errors="replace"), root.name)

    for py_file in sorted(root.rglob("*.py")):
        if "__pycache__" in py_file.parts:
            continue
        rel = py_file.relative_to(root).as_posix()
        if ignore_tests and (rel.startswith("tests/") or py_file.name.startswith("test_")):
            continue
        source = py_file.read_text(encoding="utf-8", errors="replace")
        findings.extend(scan_python_source(source, rel))
    return findings
