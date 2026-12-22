# FACTORY.md — Project A.M.F. Specification Contract

## System Purpose
Define the strict contract enabling **at least three autonomous agents** (`PlannerAgent`, `BuilderAgent`, `CheckerAgent`) to plan, hand off, verify, and self-heal software builds inside a shared **BAND** room (`#factory-room-01`).

## Agent Seats & Responsibilities

| Seat | Handle | Default Open-Weight Model | Input | Output Artifact | Next Mention |
| --- | --- | --- | --- | --- | --- |
| 1 | `@PlannerAgent` | `llama3.1:70b` | Natural-language goal | `FACTORY.md` + task graph | `@BuilderAgent` |
| 2 | `@BuilderAgent` | `qwen2.5-coder:32b` | `FACTORY.md` + optional defect feedback | Files written inside `workspace/` | `@CheckerAgent` |
| 3 | `@CheckerAgent` | `mistral:latest` | `workspace/` + `FACTORY.md` | `CheckReport` (syntax, security, tests) | `@BuilderAgent` (retry) or `@PlannerAgent` (pass) |

## Message Envelope Schema (`BandMessage`)
Every message written to `logs/band_room.jsonl` (and sent via `BAND_WEBHOOK_URL` when enabled) adheres to:

```json
{
  "room": "#factory-room-01",
  "sender": "Builder Agent",
  "role": "BUILDER",
  "text": "@CheckerAgent Implementation attempt #1 complete...",
  "target_mention": "@CheckerAgent",
  "phase": "BUILD",
  "status": "idle",
  "artifacts": ["db.py", "scanner.py", "app.py"],
  "metadata": {"attempt": 1, "total_lines": 1325},
  "message_id": "a1b2c3d4e5f6",
  "timestamp": "2026-12-21T14:31:15Z"
}
```

## Verification Gates (`CheckerAgent`)
1. **Completeness:** Every planned file exists in `workspace/`.
2. **Syntax:** Every `.py` file passes `ast.parse()`.
3. **Security (Blocking on CRITICAL/HIGH):** Static AST + regex analyzer (`amf/security_rules.py`) verifies absence of `eval`/`exec`, `os.system`, `subprocess(..., shell=True)`, unsafe `pickle`/`yaml.load`, interpolated SQL in `.execute()`, and hardcoded secrets.
4. **Tests:** `python -m unittest discover -s tests -v` exits `0` with all discovered tests passing.

## Safety Boundaries
- `BuilderAgent._safe_write()` rejects absolute paths, `..` traversal, and any target escaping `workspace/`.
- `EXPOSURE` `/api/scan` enforces `Path.resolve().is_relative_to(allowed_scan_root)` and static serving enforces `is_relative_to(STATIC_ROOT)`.
- Inbound webhook receiver (`/api/band/inbound`) supports constant-time Bearer token comparison (`hmac.compare_digest`).
