@echo off
setlocal
cd /d "%~dp0"
set "PYTHONUTF8=1"
set "PYTHONDONTWRITEBYTECODE=1"
if exist ".venv\Scripts\python.exe" (
  ".venv\Scripts\python.exe" -B -m novamarket_mvp --open
) else (
  where py.exe >nul 2>nul
  if errorlevel 1 (
    python -B -m novamarket_mvp --open
  ) else (
    py -3 -B -m novamarket_mvp --open
  )
)
if errorlevel 1 (
  echo Please check Python 3.11+ and extract the complete NovaMarket folder before running.
  pause
)
