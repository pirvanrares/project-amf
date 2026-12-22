#!/usr/bin/env bash
set -euo pipefail

echo "=== [1/3] Running Project A.M.F. autonomous pipeline ==="
python3 -m amf.run "$@"

echo "=== [2/3] Launching EXPOSURE app on http://localhost:8080 ==="
python3 workspace/exposure/app.py --port 8080 --db logs/exposure.db --scan-root "$(pwd)" &
EXP_PID=$!

trap "kill $EXP_PID 2>/dev/null || true" EXIT

echo "=== [3/3] Launching BAND Control Room UI on http://localhost:8765 ==="
python3 -m amf.ui_server --port 8765
