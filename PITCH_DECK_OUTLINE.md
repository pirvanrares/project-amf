# Pitch Deck Outline (5 Slides)

1. **Title:** Project A.M.F. — Autonomous Multi-Agent Software Factory (Dark Factory Hackathon, Starfield Labs × BAND)
2. **Problem:** Single-prompt coding generates unverified code; humans spend time manually debugging syntax errors, SQL injection, and broken endpoints.
3. **Solution (3-Agent BAND Loop):** `@PlannerAgent` (`llama3.1:70b`) → `@BuilderAgent` (`qwen2.5-coder:32b`) → `@CheckerAgent` (`mistral:latest`) communicating over `#factory-room-01` with autonomous `RECOVER` feedback loops.
4. **Live Proof — EXPOSURE:** Generated full-stack local cybersecurity vulnerability manager (SQLite + REST API + AST scanner + offline dark dashboard). Backed by 14/14 automated tests (`8` core + `6` target app) and verified `--demo-self-heal` catch-and-fix trace.
5. **Open, Portable & Safe:** Zero mandatory runtime deps, works offline via Ollama or APIs (vLLM/OpenRouter/Groq), pluggable BAND bridge (`local`, `webhook`, `CustomBandTransport`), sandboxed path writes, Docker Compose ready.
