#!/usr/bin/env bash
# Email Engagement Analyzer — macOS / Linux startup script.

set -euo pipefail

cd "$(dirname "$0")"

clear
cat <<'BANNER'

============================================================
           Email Engagement Analyzer
           by Couch & Associates
============================================================

BANNER

press_any_key_to_close() {
    echo
    read -n 1 -s -r -p "Press any key to close..."
    echo
}

if ! command -v python3 >/dev/null 2>&1; then
    echo "ERROR: Python 3.11+ is required." >&2
    press_any_key_to_close
    exit 1
fi

if [ ! -d ".venv" ]; then
    echo "Creating virtual environment..."
    python3 -m venv .venv
fi

# shellcheck disable=SC1091
source .venv/bin/activate

echo "Installing dependencies..."
python -m pip install --quiet --upgrade pip
python -m pip install --quiet -r requirements.txt

if [ ! -f "data/working.db" ]; then
    echo "Initializing working database from template..."
    mkdir -p data
    cp app/db/template.db data/working.db
fi

mkdir -p logs

cat <<BANNER

============================================================
 Server starting on http://127.0.0.1:5858
 Log file:  $(pwd)/logs/server.log
 Browser will open automatically in 3 seconds.
 Press Ctrl+C in this terminal to stop the server.
============================================================

BANNER

# Open browser after a short delay. macOS uses `open`, Linux uses `xdg-open`.
(
    sleep 3
    if command -v open >/dev/null 2>&1; then
        open http://127.0.0.1:5858
    elif command -v xdg-open >/dev/null 2>&1; then
        xdg-open http://127.0.0.1:5858 >/dev/null 2>&1
    fi
) &

export FLASK_APP=app.server
python -m flask run --host=127.0.0.1 --port=5858

cat <<'BANNER'

============================================================
 Server stopped.
============================================================
BANNER
press_any_key_to_close
