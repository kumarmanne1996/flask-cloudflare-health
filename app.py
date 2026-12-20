
from flask import Flask, jsonify, render_template,request, redirect, url_for, flash
from datetime import datetime, timezone, timedelta
import subprocess
import json
import re
from pathlib import Path
TORRENT_HISTORY = Path(__file__).parent / "torrent_history.json"
def run_transmission(*args):
    """Execute transmission-remote safely."""
    result = subprocess.run(
        ["transmission-remote", *args],
        capture_output=True,
        text=True,
        timeout=30
    )

    if result.returncode != 0:
        raise RuntimeError(result.stderr.strip() or result.stdout.strip())

    return result.stdout


def load_history():
    if not TORRENT_HISTORY.exists():
        return []

    try:
        with TORRENT_HISTORY.open("r", encoding="utf-8") as f:
            return json.load(f)
    except (json.JSONDecodeError, OSError):
        return []


def save_history(history):
    temp_file = TORRENT_HISTORY.with_suffix(".tmp")

    with temp_file.open("w", encoding="utf-8") as f:
        json.dump(history, f, indent=2)

    temp_file.replace(TORRENT_HISTORY)


def get_torrents():
    output = run_transmission("-l")
    torrents = []

    for line in output.splitlines():
        # Expected columns:
        # ID Done Have ETA Up Down Ratio Status Name
        parts = line.split(None, 8)

        if len(parts) < 9:
            continue

        if not parts[0].isdigit():
            continue

        torrents.append({
            "id": parts[0],
            "done": parts[1],
            "have": parts[2],
            "eta": parts[3],
            "upload": parts[4],
            "download": parts[5],
            "ratio": parts[6],
            "status": parts[7],
            "name": parts[8]
        })

    return torrents

app = Flask(__name__)
app.secret_key = "replace-with-a-long-random-secret-key"

@app.route("/", methods=["GET"])
def welcome():
    return render_template("welcome.html")


@app.route("/health", methods=["GET"])
def health():
    ist = timezone(timedelta(hours=5, minutes=30))
    ist_iso = datetime.now(timezone.utc).astimezone(ist).isoformat()
    return jsonify({
        "status": "success",
        "message": "Durga Prasad's   Flask application is running",
        "timestamp": ist_iso
    }), 200

@app.route("/torrents", methods=["GET"])
def torrents():
    try:
        torrent_list = get_torrents()
        error = None
    except Exception as e:
        torrent_list = []
        error = str(e)

    return render_template(
        "torrents.html",
        torrents=torrent_list,
        error=error
    )


@app.route("/torrents/add", methods=["POST"])
def add_torrent():
    magnet_link = request.form.get("magnet_link", "").strip()

    if not magnet_link.startswith("magnet:?"):
        flash("Please enter a valid magnet link.", "error")
        return redirect(url_for("torrents"))

    try:
        run_transmission("-a", magnet_link)

        history = load_history()
        history.append({
            "magnet_link": magnet_link,
            "submitted_at": datetime.now(timezone.utc).isoformat(),
            "torrent_id": None
        })
        save_history(history)

        flash("Torrent submitted successfully.", "success")

    except Exception as e:
        flash(f"Failed to add torrent: {e}", "error")

    return redirect(url_for("torrents"))


@app.route("/torrents/delete/<int:torrent_id>", methods=["POST"])
def delete_torrent(torrent_id):
    try:
        # Remove torrent and delete its downloaded data.
        run_transmission(
            "-t", str(torrent_id),
            "-r",
            "--delete"
        )

        flash(
            f"Torrent {torrent_id} and its downloaded data removed.",
            "success"
        )

    except Exception as e:
        flash(f"Failed to delete torrent: {e}", "error")

    return redirect(url_for("torrents"))

if __name__ == "__main__":
    app.run(
        host="127.0.0.1",
        port=5000,
        debug=True
    )
