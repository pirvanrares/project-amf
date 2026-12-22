# FACTORY.md — EXPOSURE — Cybersecurity Vulnerability Manager

> Generated autonomously by **PlannerAgent** (`llama3.1:70b (deterministic-demo)`) inside Project A.M.F.

## Objective
Build EXPOSURE, a local-first cybersecurity vulnerability manager with SQLite storage, an AST static security scanner, a REST API with security headers, a dark web dashboard, and automated unit + integration tests.

## Architecture Summary
Three-layer modular web application: SQLite repository (`db.py`) with strict parameterized queries, local AST/regex vulnerability scanner (`scanner.py`), ThreadingHTTPServer REST API with security headers (`app.py`), and an offline-ready dark dashboard (`static/`). Fully verified by `tests/test_exposure.py`.

## Target Stack
Python 3.11+ (stdlib), SQLite3, HTML5 / CSS3 / Vanilla JS, AST Static Analyzer

## Planned Artifacts
| Path | Category | Purpose |
| --- | --- | --- |
| `db.py` | backend | SQLite persistence with parameterized queries & posture metrics |
| `scanner.py` | backend | AST + regex static Python vulnerability scanner |
| `seed_data.py` | data | Realistic initial vulnerability advisories for demo triage |
| `app.py` | backend | Zero-dependency ThreadingHTTPServer REST API + static file server |
| `static/index.html` | ui | Dark cybersecurity dashboard layout |
| `static/style.css` | ui | Responsive dark theme styles |
| `static/app.js` | ui | Live API client, filtering, status updates, local scanner UI |
| `tests/test_exposure.py` | test | Automated unit & HTTP integration tests |

## Acceptance Criteria
- [ ] All Python modules parse cleanly with zero syntax errors.
- [ ] REST API exposes /api/health, /api/summary, /api/vulnerabilities, /api/scan, and /api/export.csv.
- [ ] Static file serving and scan target resolution block directory traversal attacks.
- [ ] AST static security scanner flags eval, exec, shell=True, pickle, weak hashes, and SQL interpolation.
- [ ] Automated unittest suite passes 100% against an ephemeral HTTP server and temp SQLite DB.
- [ ] Zero CRITICAL or HIGH static security defects in generated code.

## Security Constraints
- Strictly parameterized SQL (`?` placeholders) — no string concatenation inside execute().
- Zero dynamic code execution (no eval/exec) and zero shell=True subprocess calls.
- Enforce Path.resolve().is_relative_to(...) for static serving and local scan endpoints.
- Emit CSP, X-Content-Type-Options: nosniff, and X-Frame-Options: DENY headers on JSON responses.
- Zero hardcoded credentials or API tokens.

## Handoff Contract
1. `@PlannerAgent` -> `@BuilderAgent`: Deliver complete `FACTORY.md` specification.
2. `@BuilderAgent` -> `@CheckerAgent`: Write all files inside `workspace/` safely and request verification.
3. `@CheckerAgent` -> `@BuilderAgent` (if defects found): Report exact syntax, security, or test failures for self-healing.
4. `@CheckerAgent` -> `@PlannerAgent` (if green): Certify passing test suite and zero blocking security defects.
