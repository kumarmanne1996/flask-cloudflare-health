
from flask import Flask, jsonify, render_template,request, redirect, url_for, flash,Blueprint,send_from_directory,abort
from datetime import datetime, timezone, timedelta
import subprocess
import json
import re
from pathlib import Path
import os
import threading
import shutil
import requests
from zoneinfo import ZoneInfo
from requests_toolbelt.multipart.encoder import (
    MultipartEncoder,
    MultipartEncoderMonitor
)
from video_stream import video_bp

DOWNLOAD_DIR = Path("/data/data/com.termux/files/home/storage/downloads/Transmission")
MOVIES_FILE = Path(__file__).parent / "movies.json"
TORRENT_HISTORY = Path(__file__).parent / "torrent_history.json"

video_bp = Blueprint("video", __name__)
DOWNLOADS_DIR = Path.home() / "storage" / "downloads"/ "movies"
STREAM_TOKEN = "replace-with-a-long-random-secret-key-for-stream"
ALLOWED_EXTENSIONS = {".mkv", ".mp4"}


IST = timezone(timedelta(hours=5, minutes=30))

GOFILE_API = "https://upload.gofile.io/uploadFile"

upload_lock = threading.Lock()
json_lock = threading.Lock()

####################################TORRENT DOWNLOAD METHODS###################################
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

#############################GO FILE METHODS###########################################
def load_movies():
    if not MOVIES_FILE.exists():
        return []

    try:
        with MOVIES_FILE.open("r", encoding="utf-8") as f:
            data = json.load(f)
            return data if isinstance(data, list) else []
    except (OSError, json.JSONDecodeError):
        return []


def save_movies(movies):
    temp_file = MOVIES_FILE.with_suffix(".tmp")

    with temp_file.open("w", encoding="utf-8") as f:
        json.dump(movies, f, indent=2)

    temp_file.replace(MOVIES_FILE)


def update_movie(filename, **updates):
    with json_lock:
        movies = load_movies()

        for movie in movies:
            if movie.get("file_name") == filename:
                movie.update(updates)
                break
        else:
            movies.append({
                "file_name": filename,
                **updates
            })

        save_movies(movies)


def upload_to_gofile(file_path):
    """
    Stream file upload to GoFile.
    Uses low memory regardless of file size.
    """

    file_size = file_path.stat().st_size

    with open(file_path, "rb") as file_handle:

        encoder = MultipartEncoder(
            fields={
                "file": (
                    file_path.name,
                    file_handle,
                    "application/octet-stream"
                )
            }
        )

        monitor = MultipartEncoderMonitor(
            encoder,
            lambda monitor: None
        )

        response = requests.post(
            GOFILE_API,
            data=monitor,
            headers={
                "Content-Type": monitor.content_type
            },
            timeout=(30, 3600)
        )

    response.raise_for_status()

    data = response.json()

    if data.get("status") != "ok":
        raise RuntimeError(
            data.get("message", "GoFile upload failed")
        )

    file_data = data.get("data", {})

    link = (
        file_data.get("downloadPage")
        or file_data.get("link")
    )

    if not link:
        raise RuntimeError(
            "GoFile did not return a download URL"
        )

    return {
        "file_name": file_data.get("name") or file_path.name,
        "size_bytes": file_data.get("size", file_size),
        "link": link
    }


def process_mkv_files():
    """
    Upload MKV files from Downloads.
    Delete local files only after successful upload
    and successful metadata persistence.
    """

    if not upload_lock.acquire(blocking=False):
        return

    try:
        DOWNLOAD_DIR.mkdir(parents=True, exist_ok=True)

        for file_path in list(DOWNLOAD_DIR.rglob("*.mkv")):

            if not file_path.is_file():
                continue

            filename = file_path.name

            try:
                update_movie(
                    filename,
                    status="Uploading",
                    progress=0,
                    updated_at=datetime.now(IST).isoformat()
                )

                result = upload_to_gofile(file_path)

                size_gb = round(
                    result["size_bytes"] / (1024 ** 3), 2
                )

                # Persist successful upload before deleting the file.
                update_movie(
                    filename,
                    file_name=result["file_name"],
                    size_bytes=result["size_bytes"],
                    size_gb=size_gb,
                    link=result["link"],
                    progress=100,
                    status="Completed",
                    date_ist=datetime.now(IST).isoformat()
                )

                # Delete only after successful API upload and JSON save.
                file_path.unlink()

            except Exception as e:
                update_movie(
                    filename,
                    status="Failed",
                    error=str(e),
                    progress=0,
                    updated_at=datetime.now(IST).isoformat()
                )

    finally:
        upload_lock.release()

####################################stream methods###########################
def authenticate(token):
    if not STREAM_TOKEN:
        abort(503)

    if not hmac.compare_digest(token, STREAM_TOKEN):
        abort(404)
        
app = Flask(__name__)
app.secret_key = "replace-with-a-long-random-secret-key"
app.register_blueprint(video_bp)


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

    movies = load_movies()

    return render_template(
        "torrents.html",
        torrents=torrent_list,
        movies=movies,
        upload_running=upload_lock.locked(),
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
            "-r"
        )

        flash(
            f"Torrent {torrent_id}  removed.",
            "success"
        )

    except Exception as e:
        flash(f"Failed to delete torrent: {e}", "error")

    return redirect(url_for("torrents"))

@app.route("/gofile/upload", methods=["POST"])
def gofile_upload():
    if not upload_lock.locked():
        thread = threading.Thread(
            target=process_mkv_files,
            daemon=True
        )
        thread.start()

        flash("GoFile upload processing started.", "success")
    else:
        flash("An upload process is already running.", "error")

    return redirect(url_for("torrents"))


@app.route("/gofile/resubmit", methods=["POST"])
def gofile_resubmit():
    magnet_link = request.form.get("magnet_link", "").strip()

    if not magnet_link.startswith("magnet:?"):
        flash("Invalid magnet link.", "error")
        return redirect(url_for("torrents"))

    try:
        run_transmission("-a", magnet_link)

        history = load_history()

        history.append({
            "magnet_link": magnet_link,
            "submitted_at": datetime.now(IST).isoformat(),
            "torrent_id": None,
            "resubmitted": True
        })

        save_history(history)

        flash("Magnet link resubmitted successfully.", "success")

    except Exception as e:
        flash(f"Resubmission failed: {e}", "error")

    return redirect(url_for("torrents"))
    
@video_bp.route("/videos/<token>", methods=["GET"])
def list_videos(token):
    authenticate(token)

    if not DOWNLOADS_DIR.exists():
        return jsonify({"error": "Downloads folder not found"}), 404

    videos = []

    for file in DOWNLOADS_DIR.iterdir():
        if file.is_file() and file.suffix.lower() in ALLOWED_EXTENSIONS:
            videos.append({
                "name": file.name,
                "size_mb": round(file.stat().st_size / (1024 * 1024), 2),
                "url": f"/stream/{token}/{file.name}"
            })

    return jsonify(videos)


@video_bp.route("/stream/<token>/<path:filename>", methods=["GET", "HEAD"])
def stream_video(token, filename):
    authenticate(token)

    # Only allow MKV and MP4
    if Path(filename).suffix.lower() not in ALLOWED_EXTENSIONS:
        abort(403)

    file_path = DOWNLOADS_DIR / filename

    if not file_path.is_file():
        abort(404)

    # Flask/Werkzeug supports HTTP Range requests for seeking
    response = send_from_directory(
        DOWNLOADS_DIR,
        filename,
        conditional=True,
        as_attachment=False
    )

    response.headers["Accept-Ranges"] = "bytes"
    response.headers["Cache-Control"] = "no-store"

    return response
    

if __name__ == "__main__":
    app.run(
        host="127.0.0.1",
        port=5000,
        debug=True
    )
