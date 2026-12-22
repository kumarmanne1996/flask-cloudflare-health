#!/data/data/com.termux/files/usr/bin/bash

set -e

REPO_URL="https://github.com/kumarmanne1996/flask-cloudflare-health.git"
PROJECT_DIR="$HOME/flask-cloudflare-health"

FLASK_PORT=5000
HEALTH_URL="http://127.0.0.1:${FLASK_PORT}/health"

echo "=================================="
echo " Flask + Cloudflare Health Server"
echo "=================================="

# Prevent Android from sleeping
if command -v termux-wake-lock >/dev/null 2>&1; then
    termux-wake-lock
fi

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

command -v curl >/dev/null || {
    echo "curl is not installed"
    exit 1
}

# Prepare Python environment
echo "[2] Preparing Python environment..."

if [ ! -d "venv" ]; then
    python -m venv venv
fi

source venv/bin/activate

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

nohup "$PROJECT_DIR/venv/bin/python" app.py \
    > "$PROJECT_DIR/flask.log" 2>&1 &

echo $! > "$PROJECT_DIR/flask.pid"

# Verify Flask
echo "Checking Flask health..."

FLASK_READY=0

for i in $(seq 1 20); do
    if curl -fsS "$HEALTH_URL" >/dev/null 2>&1; then
        FLASK_READY=1
        break
    fi
    sleep 1
done

if [ "$FLASK_READY" -ne 1 ]; then
    echo "Flask startup failed!"
    cat "$PROJECT_DIR/flask.log"
    exit 1
fi

echo "Flask is running."

# Create Cloudflare supervisor
echo "[5] Creating Cloudflare supervisor..."

cat > "$PROJECT_DIR/cloudflare-supervisor.sh" <<'SUPERVISOR'
#!/data/data/com.termux/files/usr/bin/bash

PROJECT_DIR="$HOME/flask-cloudflare-health"

cd "$PROJECT_DIR"

while true; do

    echo "[$(date)] Starting Cloudflare Quick Tunnel using HTTP/2..." \
        >> "$PROJECT_DIR/cloudflare.log"

    cloudflared tunnel \
        --protocol http2 \
        --no-autoupdate \
        --url http://127.0.0.1:5000 \
        >> "$PROJECT_DIR/cloudflare.log" 2>&1

    echo "[$(date)] Cloudflare exited. Restarting in 10 seconds..." \
        >> "$PROJECT_DIR/cloudflare.log"

    sleep 10

done
SUPERVISOR

chmod +x "$PROJECT_DIR/cloudflare-supervisor.sh"

# Start Cloudflare supervisor
echo "[6] Starting Cloudflare Tunnel..."

nohup "$PROJECT_DIR/cloudflare-supervisor.sh" \
    > "$PROJECT_DIR/cloudflare-supervisor.log" 2>&1 &

echo $! > "$PROJECT_DIR/cloudflare.pid"

# Wait for Quick Tunnel URL
echo "Waiting for Cloudflare public URL..."

TUNNEL_URL=""

for i in $(seq 1 30); do

    TUNNEL_URL=$(grep -oE 'https://[-a-zA-Z0-9.]+\.trycloudflare\.com' \
        "$PROJECT_DIR/cloudflare.log" | tail -n 1 || true)

    if [ -n "$TUNNEL_URL" ]; then
        break
    fi

    sleep 1
done

echo ""
echo "=================================="
echo " APPLICATION STARTED"
echo "=================================="
echo "Local URL:  $HEALTH_URL"
echo "Public URL: ${TUNNEL_URL:-Check cloudflare.log}"
echo ""
echo "Flask PID:      $(cat "$PROJECT_DIR/flask.pid")"
echo "Cloudflare PID: $(cat "$PROJECT_DIR/cloudflare.pid")"
echo ""
echo "Logs:"
echo "Flask:      $PROJECT_DIR/flask.log"
echo "Cloudflare: $PROJECT_DIR/cloudflare.log"
echo "Supervisor: $PROJECT_DIR/cloudflare-supervisor.log"
echo "=================================="
