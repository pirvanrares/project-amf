# 2-Minute Demo Video Script (Project A.M.F.)

1. **0:00–0:20 — Hook & Problem**
   - Show the Control Room UI (`http://localhost:8765`).
   - *"Most single-agent code generators stop at outputting text. Project A.M.F. runs three specialized agents inside a BAND room (`#factory-room-01`) that plan, build, verify, and autonomously self-heal real software with open-weight models."*

2. **0:20–0:55 — Live Autonomous Build + Self-Healing Loop**
   - Check **"Demo Self-Heal Loop"** in the Control Room UI (or run `python3 -m amf.run --demo-self-heal` in terminal).
   - Point out the real-time handoffs:
     - `System` → `@PlannerAgent`
     - `PlannerAgent` writes `FACTORY.md` → `@BuilderAgent`
     - `BuilderAgent` builds `EXPOSURE` (attempt #1 intentionally drops `legacy_helper.py` with dynamic `eval`) → `@CheckerAgent`
     - `CheckerAgent` catches `AMF-SEC-001` at `legacy_helper.py:6` → routes back to `@BuilderAgent` (`RECOVER`)
     - `BuilderAgent` removes the unsafe module (attempt #2) → `@CheckerAgent` re-runs AST audit + 6/6 automated tests → `VERIFIED`!

3. **0:55–1:30 — Inspect the Generated App (`EXPOSURE`)**
   - Click **"Open EXPOSURE App"** (`http://localhost:8080`).
   - Show KPI posture score, severity distribution bars, filtering, status dropdown patch (`PATCH /api/vulnerabilities/<id>`).
   - Run the **Local Static Scanner** on `examples/sample_vuln_target.py` — watch 6 real vulnerabilities appear live in SQLite!
   - Download `/api/export.csv`.

4. **1:30–2:00 — Open-Weight Models, BAND Bridge & Closing**
   - Briefly show `.env.example` (Ollama / vLLM / OpenRouter / Groq support) and `amf/band_bridge.py` (`local`, `webhook`, and `CustomBandTransport`).
   - Show terminal running `python3 -m unittest discover -s tests -v` (`8/8` passing) + `(cd workspace/exposure && python3 -m unittest discover -s tests -v)` (`6/6` passing).
   - *"Zero external runtime dependencies, 14/14 passing tests, fully Dockerized, and ready for real open-weight models."*
