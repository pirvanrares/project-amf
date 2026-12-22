"""Standalone AST + regex static vulnerability scanner for EXPOSURE."""

from __future__ import annotations

import ast
import hashlib
import re
from pathlib import Path
from typing import Any

SECRET_REGEXES: list[tuple[str, str, re.Pattern[str]]] = [
    ("EXP-SEC-006", "CRITICAL", re.compile(r"AKIA[0-9A-Z]{16}")),
    ("EXP-SEC-006", "CRITICAL", re.compile(r"sk-[A-Za-z0-9]{20,}")),
    (
        "EXP-SEC-007",
        "HIGH",
        re.compile(r"(?i)\b(api_key|secret_key|password|passwd|access_token)\s*=\s*['\"][^'\"]{6,}['\"]"),
    ),
]

PLACEHOLDER_TOKENS = ("example", "placeholder", "changeme", "your_", "dummy", "test-only", "replace_me")


def _attr_name(node: ast.AST) -> str:
    parts: list[str] = []
    cur = node
    while isinstance(cur, ast.Attribute):
        parts.append(cur.attr)
        cur = cur.value
    if isinstance(cur, ast.Name):
        parts.append(cur.id)
    return ".".join(reversed(parts))


def _make_key(rule_id: str, file_path: str, line_no: int) -> str:
    digest = hashlib.sha256(f"{rule_id}:{file_path}:{line_no}".encode("utf-8")).hexdigest()[:6].upper()
    return f"{rule_id}-{digest}"


def scan_python_file(path: Path, display_path: str | None = None) -> list[dict[str, Any]]:
    """Inspect a Python file and return normalized vulnerability dicts."""
    label = display_path or path.as_posix()
    source = path.read_text(encoding="utf-8", errors="replace")
    findings: list[dict[str, Any]] = []

    for lineno, raw_line in enumerate(source.splitlines(), start=1):
        if raw_line.strip().startswith("#"):
            continue
        for rule_id, severity, pattern in SECRET_REGEXES:
            if pattern.search(raw_line) and not any(t in raw_line.lower() for t in PLACEHOLDER_TOKENS):
                findings.append(
                    {
                        "vuln_key": _make_key(rule_id, label, lineno),
                        "title": "Hardcoded credential or API secret detected",
                        "severity": severity,
                        "cvss": 9.1 if severity == "CRITICAL" else 7.5,
                        "status": "open",
                        "asset": label,
                        "source": "static-scanner",
                        "file_path": label,
                        "line_no": lineno,
                        "recommendation": "Move secret into environment variables or a secret vault.",
                    }
                )

    try:
        tree = ast.parse(source, filename=label)
    except SyntaxError:
        return findings

    for node in ast.walk(tree):
        if not isinstance(node, ast.Call):
            continue
        lineno = getattr(node, "lineno", 1)
        call = _attr_name(node.func)

        if call in ("eval", "exec"):
            findings.append(
                {
                    "vuln_key": _make_key("EXP-SEC-001", label, lineno),
                    "title": f"Dynamic code execution via {call}()",
                    "severity": "CRITICAL",
                    "cvss": 9.8,
                    "status": "open",
                    "asset": label,
                    "source": "static-scanner",
                    "file_path": label,
                    "line_no": lineno,
                    "recommendation": "Avoid dynamic evaluation; use ast.literal_eval() or explicit parsers.",
                }
            )
        elif call in ("os.system", "os.popen"):
            findings.append(
                {
                    "vuln_key": _make_key("EXP-SEC-002", label, lineno),
                    "title": f"Shell command execution via {call}()",
                    "severity": "CRITICAL",
                    "cvss": 9.3,
                    "status": "open",
                    "asset": label,
                    "source": "static-scanner",
                    "file_path": label,
                    "line_no": lineno,
                    "recommendation": "Use subprocess.run([...], shell=False) with validated args.",
                }
            )
        elif call in ("subprocess.run", "subprocess.Popen", "subprocess.call", "subprocess.check_output"):
            if any(kw.arg == "shell" and isinstance(kw.value, ast.Constant) and kw.value.value is True for kw in node.keywords):
                findings.append(
                    {
                        "vuln_key": _make_key("EXP-SEC-003", label, lineno),
                        "title": f"Subprocess invoked with shell=True ({call})",
                        "severity": "HIGH",
                        "cvss": 8.4,
                        "status": "open",
                        "asset": label,
                        "source": "static-scanner",
                        "file_path": label,
                        "line_no": lineno,
                        "recommendation": "Disable shell=True and pass explicit argument lists.",
                    }
                )
        elif call in ("pickle.loads", "pickle.load"):
            findings.append(
                {
                    "vuln_key": _make_key("EXP-SEC-004", label, lineno),
                    "title": f"Unsafe deserialization via {call}()",
                    "severity": "HIGH",
                    "cvss": 8.1,
                    "status": "open",
                    "asset": label,
                    "source": "static-scanner",
                    "file_path": label,
                    "line_no": lineno,
                    "recommendation": "Switch to JSON serialization for untrusted payloads.",
                }
            )
        elif call in ("hashlib.md5", "hashlib.sha1"):
            findings.append(
                {
                    "vuln_key": _make_key("EXP-SEC-005", label, lineno),
                    "title": f"Weak hash function detected ({call})",
                    "severity": "MEDIUM",
                    "cvss": 5.3,
                    "status": "open",
                    "asset": label,
                    "source": "static-scanner",
                    "file_path": label,
                    "line_no": lineno,
                    "recommendation": "Use SHA-256 or PBKDF2/scrypt/Argon2 as appropriate.",
                }
            )
        elif isinstance(node.func, ast.Attribute) and node.func.attr in ("execute", "executemany"):
            if node.args:
                arg0 = node.args[0]
                unsafe_sql = isinstance(arg0, ast.JoinedStr) or (
                    isinstance(arg0, ast.BinOp) and isinstance(arg0.op, (ast.Add, ast.Mod))
                )
                if unsafe_sql:
                    findings.append(
                        {
                            "vuln_key": _make_key("EXP-SEC-008", label, lineno),
                            "title": "SQL injection risk via interpolated query",
                            "severity": "CRITICAL",
                            "cvss": 9.6,
                            "status": "open",
                            "asset": label,
                            "source": "static-scanner",
                            "file_path": label,
                            "line_no": lineno,
                            "recommendation": "Use parameterized queries (`?` placeholders).",
                        }
                    )

    return findings


def scan_path(target: str | Path) -> list[dict[str, Any]]:
    """Scan a single `.py` file or recursively scan a directory of `.py` files."""
    root = Path(target)
    if not root.exists():
        raise FileNotFoundError(f"Scan target does not exist: {root}")
    if root.is_file():
        return scan_python_file(root, display_path=root.name)

    results: list[dict[str, Any]] = []
    for py_file in sorted(root.rglob("*.py")):
        if "__pycache__" in py_file.parts:
            continue
        rel = py_file.relative_to(root).as_posix()
        results.extend(scan_python_file(py_file, display_path=rel))
    return results
