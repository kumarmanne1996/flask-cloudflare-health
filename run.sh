
#!/data/data/com.termux/files/usr/bin/bash

set -Eeuo pipefail

cd "$(dirname "$0")"

APP_DIR="$(pwd)"
VENV="$APP_DIR/.venv"
PORT=5000

FLASK_PID=""

cleanup() {
    echo "Stopping Flask..."

    if [ -n "$FLASK_PID" ]; then
        kill "$FLASK_PID" 2>/dev/null || true
        wait "$FLASK_PID" 2>/dev/null || true
    fi
}

trap cleanup EXIT INT TERM

# Check required commands
for cmd in python cloudflared curl; do
    if ! command -v "$cmd" >/dev/null 2>&1; then
        echo "Missing dependency: $cmd"
        exit 1
    fi
done

# Create virtual environment
if [ ! -d "$VENV" ]; then
    python -m venv "$VENV"
fi

# Install dependencies
"$VENV/bin/pip" install -r requirements.txt

# Start Flask
echo "Starting Flask application..."

"$VENV/bin/python" app.py &
FLASK_PID=$!

# Wait for Flask health endpoint
echo "Waiting for Flask..."

READY=0

for i in $(seq 1 30); do
    if curl -fsS "http://127.0.0.1:$PORT/health" >/dev/null; then
        READY=1
        break
    fi

    if ! kill -0 "$FLASK_PID" 2>/dev/null; then
        echo "Flask failed to start."
        exit 1
    fi

    sleep 1
done

if [ "$READY" -ne 1 ]; then
    echo "Flask health check timed out."
    exit 1
fi

echo "Flask is healthy."

# Start Cloudflare Quick Tunnel
echo "Starting Cloudflare Tunnel..."

exec cloudflared tunnel \
    --url "http://127.0.0.1:$PORT"
