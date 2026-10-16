#!/bin/bash
# ------------------------------------------------------------------------------
# Florida Class 6A Football Analytics - 1-Click macOS Launcher
# Double-click this file in Finder to launch the desktop application.
# ------------------------------------------------------------------------------

set -e
cd "$(dirname "$0")"

echo "=================================================================="
echo "  🏈 Florida Class 6A Football Analytics & Scouting Platform"
echo "=================================================================="
echo ""

# Check for Python 3
if ! command -v python3 &> /dev/null; then
    echo "❌ Python 3 was not found on your Mac."
    echo "👉 Please install Python 3 from https://www.python.org/downloads/ or via Homebrew: 'brew install python'"
    echo ""
    read -p "Press Enter to exit..."
    exit 1
fi

PYTHON_BIN="python3"

# Setup virtual environment if missing
if [ ! -d ".venv" ]; then
    echo "📦 Initializing virtual environment (.venv)..."
    $PYTHON_BIN -m venv .venv
fi

# Detect venv python
if [ -f ".venv/bin/python" ]; then
    VENV_PYTHON=".venv/bin/python"
    VENV_PIP=".venv/bin/pip"
else
    VENV_PYTHON="python3"
    VENV_PIP="pip3"
fi

# Install dependencies if not already installed
if ! $VENV_PYTHON -c "import fastapi, uvicorn, pandas" &> /dev/null; then
    echo "⬇️  Installing required packages (one-time setup)..."
    $VENV_PIP install -r requirements.txt
    $VENV_PIP install pywebview
fi

echo "🚀 Starting Florida 6A Football Analytics..."
echo ""

# Launch Desktop App
$VENV_PYTHON desktop_app.py
