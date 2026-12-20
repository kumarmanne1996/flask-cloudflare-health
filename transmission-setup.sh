#!/data/data/com.termux/files/usr/bin/bash
# One-file Transmission setup and manager for Android Termux.
# Usage: bash transmission-setup.sh [install|start|stop|restart|status|logs|config]

set -euo pipefail

APP="transmission-daemon"
CONFIG_DIR="${HOME}/.config/transmission-daemon"
CONFIG_FILE="${CONFIG_DIR}/settings.json"
DOWNLOAD_DIR="${HOME}/storage/downloads/Transmission"
LOG_FILE="${HOME}/transmission-daemon.log"
PID_FILE="${HOME}/.transmission-daemon.pid"
RPC_PORT="9091"

say() { printf '\n[%s] %s\n' "$(date '+%H:%M:%S')" "$*"; }
have() { command -v "$1" >/dev/null 2>&1; }

stop_daemon() {
    if have pkill; then pkill -x transmission-da || true; fi
    if [[ -f "$PID_FILE" ]]; then
        old_pid="$(cat "$PID_FILE" 2>/dev/null || true)"
        [[ -n "${old_pid:-}" ]] && kill "$old_pid" 2>/dev/null || true
        rm -f "$PID_FILE"
    fi
    sleep 1
}

write_config() {
    mkdir -p "$CONFIG_DIR" "$DOWNLOAD_DIR"
    # Stop first: Transmission rewrites settings.json when it exits.
    stop_daemon
    cat > "$CONFIG_FILE" <<EOF
{
    "download-dir": "$DOWNLOAD_DIR",
    "incomplete-dir": "$DOWNLOAD_DIR/incomplete",
    "incomplete-dir-enabled": true,
    "rpc-enabled": true,
    "rpc-bind-address": "0.0.0.0",
    "rpc-port": $RPC_PORT,
    "rpc-authentication-required": false,
    "rpc-whitelist-enabled": false,
    "rpc-host-whitelist-enabled": false,
    "peer-port": 51413,
    "peer-port-random-on-start": false,
    "port-forwarding-enabled": true,
    "umask": 2
}
EOF
    mkdir -p "$DOWNLOAD_DIR/incomplete"
}

install_setup() {
    say "Updating Termux packages and installing Transmission..."
    pkg update -y
    pkg install -y transmission

    say "Requesting Android shared-storage permission..."
    termux-setup-storage || true
    mkdir -p "$DOWNLOAD_DIR"

    if [[ ! -f "$CONFIG_FILE" ]]; then
        mkdir -p "$CONFIG_DIR"
        # Let Transmission generate its default settings file.
        transmission-daemon -g "$CONFIG_DIR" || true
        sleep 2
        stop_daemon
    fi

    write_config
    say "Setup complete."
    say "Download folder: $DOWNLOAD_DIR"
    say "Web UI: http://127.0.0.1:$RPC_PORT"
    say "LAN access: http://PHONE_LAN_IP:$RPC_PORT (same Wi-Fi; find IP with: ip addr)"
    say "No RPC username/password is enabled. Keep this on a trusted network."
    start_daemon
}

start_daemon() {
    if ! have transmission-daemon; then
        say "Transmission is not installed. Run: bash $0 install"
        exit 1
    fi
    mkdir -p "$CONFIG_DIR" "$DOWNLOAD_DIR"
    if pgrep -x transmission-da >/dev/null 2>&1; then
        say "Transmission is already running."
        return
    fi
    nohup transmission-daemon -f -g "$CONFIG_DIR" >> "$LOG_FILE" 2>&1 &
    echo "$!" > "$PID_FILE"
    sleep 2
    if pgrep -x transmission-da >/dev/null 2>&1; then
        say "Transmission started. Web UI: http://127.0.0.1:$RPC_PORT"
    else
        say "Could not confirm startup. Check logs with: bash $0 logs"
        exit 1
    fi
}

case "${1:-install}" in
    install|setup) install_setup ;;
    start) start_daemon ;;
    stop) stop_daemon; say "Transmission stopped." ;;
    restart) stop_daemon; start_daemon ;;
    status)
        if pgrep -x transmission-da >/dev/null 2>&1; then
            say "Transmission is running."
            printf 'Web UI: http://127.0.0.1:%s\n' "$RPC_PORT"
        else
            say "Transmission is not running."
        fi
        ;;
    logs) touch "$LOG_FILE"; tail -n 100 -f "$LOG_FILE" ;;
    config) printf '%s\n' "$CONFIG_FILE" ;;
    *)
        echo "Usage: bash $0 [install|start|stop|restart|status|logs|config]"
        exit 2
        ;;
esac
