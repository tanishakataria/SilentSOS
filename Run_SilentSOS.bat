@echo off
setlocal
cd /d "%~dp0"
title Silent SOS (SIMULATED) - launcher

rem ---- find Python ----
set "PY="
where py >nul 2>nul && set "PY=py -3"
if not defined PY ( where python >nul 2>nul && set "PY=python" )
if not defined PY (
  echo Python 3 was not found. Install it from https://www.python.org/downloads/
  echo and tick "Add Python to PATH" during installation. Then double-click this file again.
  pause
  exit /b 1
)

rem ---- first run: private virtual environment + packages ----
if not exist ".venv\Scripts\python.exe" (
  echo Creating virtual environment...
  %PY% -m venv .venv
  if errorlevel 1 ( echo Could not create the virtual environment. & pause & exit /b 1 )
)
if not exist ".venv\.installed" (
  echo Installing requirements - this can take a few minutes the first time...
  ".venv\Scripts\python.exe" -m pip install --upgrade pip
  ".venv\Scripts\python.exe" -m pip install -r requirements.txt
  if errorlevel 1 ( echo Installation failed. Check your internet connection. & pause & exit /b 1 )
  echo ok> ".venv\.installed"
)

rem ---- stop Streamlit asking for an e-mail on first start ----
if not exist "%USERPROFILE%\.streamlit\credentials.toml" (
  mkdir "%USERPROFILE%\.streamlit" 2>nul
  (echo [general]& echo email = "") > "%USERPROFILE%\.streamlit\credentials.toml"
)

echo Starting Silent SOS - your browser will open. Close this window to stop the app.
".venv\Scripts\python.exe" -m streamlit run app.py --browser.gatherUsageStats false
pause
