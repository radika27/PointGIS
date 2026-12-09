@echo off
title PointGis
cd /d "%~dp0"
python -c "import nicegui, playwright" 2>nul || (
  echo Memasang dependensi...
  python -m pip install -r requirements.txt
  python -m playwright install chromium
)
start "" http://localhost:8517
python -X utf8 app.py
pause
