# Submission Checklist — Dark Factory Hackathon (Dec 14–21, 2026)

> **Important (RO):** Astăzi este **21 decembrie 2026** (ultima zi afișată pe `starfieldlabs.ai`). Verifică ora exactă de închidere a formularului direct pe pagina hackathonului înainte să trimiți!

## What Is Already Built & Verified in This Package
- [x] Complete runnable multi-agent system (`amf/`): `PlannerAgent`, `BuilderAgent`, `CheckerAgent`
- [x] BAND `@mention` room bridge (`amf/band_bridge.py`) with `local` JSONL, HTTP `webhook`, and `CustomBandTransport` hook
- [x] Open-weight LLM client (`amf/llm_client.py`) compatible with Ollama, vLLM, LM Studio, OpenRouter, Groq, Together AI
- [x] Live BAND Control Room Web UI (`web_ui/` + `amf/ui_server.py`)
- [x] Generated & working target web app (`workspace/exposure/` — EXPOSURE Cybersecurity Vulnerability Manager)
- [x] Real verified automated tests (`tests/` 8/8 OK + `workspace/exposure/tests/` 6/6 OK = **14/14 passing**)
- [x] Verified `--demo-self-heal` autonomous catch-and-fix loop
- [x] Real run logs saved in `logs/` (`band_room.jsonl`, `last_run_report.json`, `FACTORY_generated.md`)
- [x] `README.md`, `FACTORY.md`, `DEMO_SCRIPT.md`, `PITCH_DECK_OUTLINE.md`, `Dockerfile`, `docker-compose.yml`, `pyproject.toml`, `run.sh`, `run.bat`, `LICENSE`

## What YOU Must Complete Before Submitting (Ce mai trebuie să faci tu)
1. **GitHub Repository:**
   - Creează un repository public pe GitHub (ex: `github.com/<user-ul-tau>/project-amf`).
   - Dezarhivează proiectul, rulează:
     ```bash
     git init
     git add .
     git commit -m "feat: Project A.M.F. autonomous multi-agent factory"
     git branch -M main
     git remote add origin https://github.com/<user-ul-tau>/project-amf.git
     git push -u origin main
     ```
2. **Real BAND Integration (dacă regulamentul cere conectare la camera oficială BAND):**
   - Verifică documentația oficială BAND primită de pe `starfieldlabs.ai`.
   - Setează `BAND_TRANSPORT=webhook`, `BAND_WEBHOOK_URL` și `BAND_API_TOKEN` în `.env`, **sau** implementează `CustomBandTransport` din `amf/band_bridge.py` folosind exact API-ul/CLI-ul oficial BAND al echipei tale.
   - *(Nu pune chei API / tokenuri reale în GitHub!)*
3. **Optional Live Open-Weight Model Run:**
   - Dacă ai Ollama instalat local (ex: `ollama pull qwen2.5-coder:7b`), setează `AMF_MODE=llm` în `.env` și rulează o sesiune live ca să ai loguri generate de un model open-weight real.
4. **Demo Video (2 minute):**
   - Urmează pașii din `DEMO_SCRIPT.md` și înregistrează ecranul (Control Room UI + `--demo-self-heal` + aplicația `EXPOSURE` + scanare pe `examples/sample_vuln_target.py`).
5. **Submit Form on `starfieldlabs.ai`:**
   - Completează numele proiectului, echipa (1–6 membri), linkul GitHub, linkul video și descrierea (poți refolosi secțiunile din `README.md` și `PITCH_DECK_OUTLINE.md`).
   - **Atenție:** Nu lăsa placeholder-ul `<your-github-username>` sau imagini mockup cu text fals — folosește doar linkul real al repo-ului tău și metricile reale (14/14 teste trecute).
