
#!/data/data/com.termux/files/usr/bin/bash

set -e

REPO_URL="https://github.com/kumarmanne1996/flask-cloudflare-health.git"
PROJECT_DIR="$HOME/flask-cloudflare-health"

echo "=================================="
echo " Flask + Cloudflare Health Server"
echo "=================================="

# Clone or update repository
if [ ! -d "$PROJECT_DIR/.git" ]; then
    echo "[1] Cloning GitHub repository..."
    git clone "$REPO_URL" "$PROJECT_DIR"
else
    echo "[1] Updating GitHub repository..."
    cd "$PROJECT_DIR"
    git pull --ff-only
fi

cd "$PROJECT_DIR"

# Check dependencies
command -v python >/dev/null || {
    echo "Python is not installed"
    exit 1
}

command -v cloudflared >/dev/null || {
    echo "cloudflared is not installed"
    exit 1
}

# Create virtual environment
echo "[2] Preparing Python environment..."

if [ ! -d "venv" ]; then
    python -m venv venv
fi

source venv/bin/activate

# Install dependencies
pip install -r requirements.txt

# Stop previous instances
echo "[3] Stopping previous instances..."

for service in flask cloudflare; do
    PID_FILE="$PROJECT_DIR/$service.pid"

    if [ -f "$PID_FILE" ]; then
        OLD_PID=$(cat "$PID_FILE")

        if kill -0 "$OLD_PID" 2>/dev/null; then
            kill "$OLD_PID" 2>/dev/null || true
        fi

        rm -f "$PID_FILE"
    fi
done

sleep 2

# Start Flask
echo "[4] Starting Flask..."

nohup python app.py > flask.log 2>&1 &
echo $! > flask.pid

sleep 3

# Verify Flask
if ! curl -fsS http://127.0.0.1:5000/health >/dev/null; then
    echo "Flask startup failed!"
    cat flask.log
    exit 1
fi

# Start Cloudflare Quick Tunnel
echo "[5] Starting Cloudflare Tunnel..."

nohup cloudflared tunnel \
    --url http://127.0.0.1:5000 \
    > cloudflare.log 2>&1 &

echo $! > cloudflare.pid

sleep 5

# Display public URL
TUNNEL_URL=$(grep -oE 'https://[-a-zA-Z0-9.]+\.trycloudflare\.com' cloudflare.log | head -n 1 || true)

echo ""
echo "=================================="
echo " APPLICATION STARTED"
echo "=================================="
echo "Local URL:  http://127.0.0.1:5000/health"
echo "Public URL: ${TUNNEL_URL:-Check cloudflare.log}"
echo ""
echo "Logs:"
echo "Flask:      $PROJECT_DIR/flask.log"
echo "Cloudflare: $PROJECT_DIR/cloudflare.log"
echo "=================================="
