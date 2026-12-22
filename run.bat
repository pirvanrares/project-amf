@echo off
setlocal
echo === [1/3] Running Project A.M.F. autonomous pipeline ===
python -m amf.run %*
if errorlevel 1 exit /b %errorlevel%

echo === [2/3] Launching EXPOSURE app on http://localhost:8080 ===
start "EXPOSURE App" cmd /c python workspace\exposurepp.py --port 8080 --db logs\exposure.db --scan-root "%CD%"

echo === [3/3] Launching BAND Control Room UI on http://localhost:8765 ===
python -m amf.ui_server --port 8765
