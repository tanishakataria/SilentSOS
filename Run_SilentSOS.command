#!/usr/bin/env bash
# Double-click launcher for macOS / Linux (see also Run_SilentSOS.bat for Windows)
cd "$(dirname "$0")" || exit 1
PY=$(command -v python3 || command -v python)
if [ -z "$PY" ]; then echo "Python 3 not found. Install it from https://www.python.org/downloads/"; read -rp "Press Enter..."; exit 1; fi
if [ ! -x .venv/bin/python ]; then echo "Creating virtual environment..."; "$PY" -m venv .venv || { read -rp "Failed. Press Enter..."; exit 1; }; fi
if [ ! -f .venv/.installed ]; then
  echo "Installing requirements (first run only)..."
  .venv/bin/python -m pip install --upgrade pip && .venv/bin/python -m pip install -r requirements.txt \
    && touch .venv/.installed || { echo "Installation failed."; read -rp "Press Enter..."; exit 1; }
fi
mkdir -p ~/.streamlit
[ -f ~/.streamlit/credentials.toml ] || printf '[general]\nemail = ""\n' > ~/.streamlit/credentials.toml
echo "Starting Silent SOS - your browser will open. Press Ctrl+C to stop."
exec .venv/bin/python -m streamlit run app.py --browser.gatherUsageStats false
