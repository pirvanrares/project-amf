# Project A.M.F. — Autonomous Multi-Agent Software Factory

> Submission codebase for the **Dark Factory Hackathon** (Starfield Labs × BAND, Dec 14–21, 2026).

**Project A.M.F.** is a runnable, zero-dependency multi-agent software factory where three specialized agents collaborate through a `@mention`-based BAND room protocol (`#factory-room-01`) to **plan, build, verify, and autonomously self-heal** a real software application using open-weight models (or deterministic local demo mode).

---

## Architecture

```
                     ┌──────────────────────────────────────┐
                     │        BAND Room (#factory-room-01)   │
                     │  local JSONL | HTTP webhook | custom  │
                     └───────────────────┬──────────────────┘
                                         │ @mention handoffs
        ┌────────────────────────────────┼────────────────────────────────┐
        ▼                                ▼                                ▼
┌──────────────────┐           ┌──────────────────┐           ┌──────────────────┐
│  PlannerAgent    │           │   BuilderAgent   │           │   CheckerAgent   │
│  llama3.1:70b    │ ────────► │ qwen2.5-coder:32b│ ────────► │  mistral:latest  │
│  FACTORY.md spec │           │ Code + tests gen │ ◄──────── │ AST + SEC + Test │
└──────────────────┘           └──────────────────┘  RECOVER  └──────────────────┘
                                                       loop
                                        │
                                        ▼
                       ┌────────────────────────────────┐
                       │   Target App: EXPOSURE         │
                       │   Cybersecurity Vulnerability  │
                       │   Manager (SQLite + REST API   │
                       │   + AST Scanner + Dark UI)     │
                       └────────────────────────────────┘
```

### Agents & Handoff Protocol
1. **`PlannerAgent` (`@PlannerAgent`)** — Deconstructs an objective into a structured specification (`FACTORY.md`) with architecture summary, planned artifacts, acceptance criteria, and security constraints, then hands off to `@BuilderAgent`.
2. **`BuilderAgent` (`@BuilderAgent`)** — Generates the planned modules safely inside `workspace/` (with strict path-traversal rejection) and incorporates `CheckerAgent` defect reports on retry attempts, then hands off to `@CheckerAgent`.
3. **`CheckerAgent` (`@CheckerAgent`)** — Executes real verification gates:
   - Python syntax check (`ast.parse` on every `.py` file)
   - Required file check against `FACTORY.md`
   - Static AST + regex security audit (`amf/security_rules.py`: dynamic `eval`/`exec`, `os.system`/`subprocess(..., shell=True)`, `pickle.loads`, `yaml.load` without `SafeLoader`, `md5`/`sha1`, SQL interpolation, hardcoded secrets)
   - Automated `unittest` execution inside the generated workspace
   - Routes failures back to `@BuilderAgent` (`RECOVER` phase) up to `max_retries`, or certifies completion (`VERIFY` phase) to `@PlannerAgent`.

### Included Generated Target App: **EXPOSURE**
Located in `workspace/exposure/` (regenerated live by `python3 -m amf.run`):
- **SQLite repository (`db.py`)** with strict parameterized queries (`?` placeholders) and posture scoring.
- **Standalone AST + regex static scanner (`scanner.py`)** capable of scanning local Python files (try `examples/sample_vuln_target.py`).
- **REST API + static file server (`app.py`)** with security headers (`CSP`, `X-Content-Type-Options: nosniff`, `X-Frame-Options: DENY`) and safe static path resolution:
  - `GET /api/health`
  - `GET /api/summary`
  - `GET /api/vulnerabilities?severity=&status=&q=`
  - `POST /api/vulnerabilities`
  - `PATCH /api/vulnerabilities/<id>`
  - `DELETE /api/vulnerabilities/<id>`
  - `POST /api/scan`
  - `GET /api/export.csv`
- **Dark offline-ready web dashboard (`static/`)** — zero CDN dependencies.

---

## Quick Start (Zero External Packages Required)

Requires **Python 3.10+**.

### 1. Run the autonomous pipeline
```bash
python3 -m amf.run
```

Want to watch **`CheckerAgent` catch a real critical security defect and trigger `@BuilderAgent` auto-remediation** on attempt 2?
```bash
python3 -m amf.run --demo-self-heal
```

### 2. Launch the Live BAND Control Room UI + EXPOSURE App
- **Linux / macOS / WSL:** `./run.sh`
- **Windows:** `run.bat`

Or manually in two terminals:
```bash
# Terminal 1: BAND Control Room UI
python3 -m amf.ui_server --port 8765

# Terminal 2: EXPOSURE Cybersecurity Dashboard
python3 workspace/exposure/app.py --port 8080 --db logs/exposure.db --scan-root "$(pwd)"
```
Open:
- **Control Room UI:** `http://localhost:8765`
- **EXPOSURE Dashboard:** `http://localhost:8080`

### 3. Run All Automated Tests
```bash
# Core Project A.M.F. test suite
python3 -m unittest discover -s tests -v

# Generated EXPOSURE target app test suite
(cd workspace/exposure && python3 -m unittest discover -s tests -v)
```

---

## Verified Local Test Results

Verified directly before packaging:
- **Core pipeline & bridge tests (`tests/`):** `8/8` passing (`test_band_bridge`, `test_security_rules`, `test_pipeline`, `test_ui_server`)
- **Generated EXPOSURE app tests (`workspace/exposure/tests/`):** `6/6` passing (DB CRUD, validation, AST scanner, live HTTP API lifecycle, path traversal protection, `/api/scan`)
- **Total:** `14/14` automated tests passing
- **Self-heal loop (`--demo-self-heal`):** Attempt 1 flagged `AMF-SEC-001` (`legacy_helper.py:6`) -> Attempt 2 remediated -> `6/6` passed, `0` blocking findings
- **Vulnerability demo scan (`examples/sample_vuln_target.py`):** `6` real findings detected (`AMF-SEC-001`, `AMF-SEC-003`, `AMF-SEC-004`, `AMF-SEC-005`, `AMF-SEC-007`, `AMF-SEC-008`)
- **Generated target codebase:** `8` files (`1,325` LOC), `0` syntax errors, `0` blocking security defects

---

## Connecting Real Open-Weight Models

Copy `.env.example` to `.env` and switch `AMF_MODE=llm`. Any OpenAI-compatible `/chat/completions` endpoint works out-of-the-box with zero extra dependencies (`amf/llm_client.py` uses Python stdlib `urllib.request`):

```env
AMF_MODE=llm
LLM_BASE_URL=http://localhost:11434/v1
LLM_API_KEY=

PLANNER_MODEL=llama3.1:70b
BUILDER_MODEL=qwen2.5-coder:32b
CHECKER_MODEL=mistral:latest
```
Compatible providers include **Ollama**, **vLLM**, **LM Studio**, **llama.cpp server**, **OpenRouter**, **Groq**, **Together AI**, and **Hugging Face Inference API**.

---

## Connecting to a Live BAND Room

To avoid assuming undocumented or private SDK package names, `amf/band_bridge.py` implements an honest, pluggable transport architecture:
1. **`local` (default):** Logs every `@mention` message to `logs/band_room.jsonl` powering the built-in Control Room UI (`http://localhost:8765`).
2. **`webhook`:** Set `BAND_TRANSPORT=webhook`, `BAND_WEBHOOK_URL=<your-room-webhook>`, and optional `BAND_API_TOKEN=<bearer-token>` to forward every live agent handoff over HTTP POST. External BAND room events can be pushed back into `POST /api/band/inbound` (protected by `BAND_INBOUND_TOKEN`).
3. **`custom`:** Subclass `BandTransport` in `amf/band_bridge.py` and pass it into `FactoryOrchestrator(..., transport=YourTransport())` to wrap the exact official BAND API/CLI/MCP endpoint provided by Starfield Labs in your hackathon room.

---

## Docker Deployment

```bash
docker compose up --build
```
Exposes:
- Control Room UI on `http://localhost:8765`
- EXPOSURE App on `http://localhost:8080`

---

## Project Layout

```
project-amf/
├── amf/                     # Orchestrator, agents, BAND bridge, LLM client, UI server
│   ├── agents/              # planner.py, builder.py, checker.py, base.py
│   ├── band_bridge.py       # Pluggable BAND @mention room transport
│   ├── llm_client.py        # Zero-dep OpenAI-compatible client for open-weight models
│   ├── security_rules.py    # AST + regex static security analyzer
│   ├── templates_exposure.py# Deterministic baseline templates for demo mode
│   ├── orchestrator.py      # Zero-steering autonomous loop
│   ├── ui_server.py         # Control Room UI + inbound webhook server
│   └── run.py               # CLI entrypoint
├── web_ui/                  # Dark Starfield/BAND Control Room frontend
├── workspace/exposure/      # Generated & verified EXPOSURE target web app
├── examples/                # Sample prompt + intentionally vulnerable Python target
├── logs/                    # Real verified room transcript, report JSON & FACTORY.md
├── tests/                   # Core test suite (8 tests)
├── FACTORY.md               # Architecture contract & handoff specification
├── DEMO_SCRIPT.md           # 2-minute video demo walkthrough script
├── PITCH_DECK_OUTLINE.md    # 5-slide pitch outline for judges
├── SUBMISSION_CHECKLIST.md  # Pre-submission checklist (EN + RO)
├── Dockerfile
├── docker-compose.yml
├── pyproject.toml
├── run.sh / run.bat
└── LICENSE (MIT)
```

---

## License

MIT — see `LICENSE`.
