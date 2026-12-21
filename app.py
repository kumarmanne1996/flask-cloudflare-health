
from flask import Flask, jsonify, render_template,request, redirect, url_for, flash,render_template_string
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
from video_stream import video_bp,authenticate,DOWNLOADS_DIR ,ALLOWED_EXTENSIONS

DOWNLOAD_DIR = Path("/data/data/com.termux/files/home/storage/downloads/Transmission")
MOVIES_FILE = Path(__file__).parent / "movies.json"
TORRENT_HISTORY = Path(__file__).parent / "torrent_history.json"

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
@app.route("/videos/<token>")
def list_videos(token):
    authenticate(token)

    videos = []

    if DOWNLOADS_DIR.exists():
        for file in sorted(DOWNLOADS_DIR.iterdir()):
            if file.is_file() and file.suffix.lower() in ALLOWED_EXTENSIONS:
                videos.append({
                    "name": file.name,
                    "size": round(file.stat().st_size / (1024 * 1024), 2),
                    "url": f"/stream/{token}/{file.name}"
                })

    html = """
    <!DOCTYPE html>
    <html>
    <head>
        <meta name="viewport" content="width=device-width, initial-scale=1">
        <title>My Media Server</title>

        <style>
            * {
                box-sizing: border-box;
            }

            body {
                background: #111;
                color: #eee;
                font-family: Arial, sans-serif;
                margin: 0;
                padding: 20px;
            }

            .container {
                max-width: 900px;
                margin: auto;
            }

            h2 {
                color: #4cafef;
            }

            select {
                width: 100%;
                padding: 14px;
                background: #222;
                color: white;
                border: 1px solid #444;
                border-radius: 8px;
                font-size: 16px;
                margin: 15px 0;
            }

            video {
                width: 100%;
                background: black;
                border-radius: 10px;
                margin-top: 15px;
            }

            .info {
                color: #aaa;
                font-size: 13px;
                margin-top: 10px;
            }

            .empty {
                color: #aaa;
                padding: 20px;
                background: #222;
                border-radius: 8px;
            }
        </style>
    </head>

    <body>
        <div class="container">

            <h2>My Media Server</h2>

            <p>Select a video to play:</p>

            {% if videos %}

            <select id="videoSelect">
                <option value="">-- Select a video --</option>

                {% for video in videos %}
                <option value="{{ video.url }}">
                    {{ video.name }} ({{ video.size }} MB)
                </option>
                {% endfor %}
            </select>

            <video id="player" controls playsinline preload="metadata">
                Your browser does not support video playback.
            </video>

            <div class="info" id="videoInfo">
                Choose a video to start streaming.
            </div>

            {% else %}

            <div class="empty">
                No MKV or MP4 files found in Downloads.
            </div>

            {% endif %}

        </div>

        <script>
            const select = document.getElementById("videoSelect");
            const player = document.getElementById("player");
            const info = document.getElementById("videoInfo");

            if (select) {
                select.addEventListener("change", function() {
                    const url = this.value;

                    if (!url) {
                        player.pause();
                        player.removeAttribute("src");
                        player.load();
                        info.textContent = "Choose a video to start streaming.";
                        return;
                    }

                    player.src = url;
                    player.load();
                    player.play().catch(() => {});

                    info.textContent = "Streaming: " +
                        this.options[this.selectedIndex].text;
                });
            }
        </script>

    </body>
    </html>
    """

    return render_template_string(html, videos=videos)

@app.route("/shaka/<token>")
def shaka_library(token):
    authenticate(token)

    videos = []

    if DOWNLOADS_DIR.exists():
        for file in sorted(DOWNLOADS_DIR.iterdir()):
            if file.is_file() and file.suffix.lower() in ALLOWED_EXTENSIONS:
                videos.append({
                    "name": file.name,
                    "size": round(file.stat().st_size / (1024 * 1024), 2),
                    "url": f"/remux/{token}/{file.name}"
                })

    html = r"""
    <!DOCTYPE html>
    <html lang="en">
    <head>
        <meta charset="UTF-8">
        <meta name="viewport" content="width=device-width, initial-scale=1">

        <title>My Shaka Media Player</title>

        <script src="https://cdnjs.cloudflare.com/ajax/libs/shaka-player/4.16.12/shaka-player.compiled.js"></script>

        <style>
            * {
                box-sizing: border-box;
            }

            body {
                margin: 0;
                padding: 20px;
                background: #101114;
                color: #fff;
                font-family: Arial, sans-serif;
            }

            .container {
                max-width: 1050px;
                margin: auto;
            }

            h2 {
                color: #65b5ff;
            }

            select, button {
                background: #25272d;
                color: white;
                border: 1px solid #444;
                border-radius: 7px;
                padding: 12px;
                font-size: 14px;
            }

            select {
                width: 100%;
                margin: 10px 0;
            }

            .player-wrapper {
                position: relative;
                width: 100%;
                background: black;
                border-radius: 10px;
                overflow: hidden;
                margin-top: 15px;
            }

            video {
                width: 100%;
                max-height: 70vh;
                display: block;
            }

            .controls {
                display: flex;
                flex-wrap: wrap;
                gap: 10px;
                margin-top: 15px;
            }

            .controls select {
                width: auto;
                flex: 1;
                min-width: 130px;
            }

            .status {
                color: #aaa;
                font-size: 13px;
                margin-top: 12px;
            }

            .metadata {
                color: #888;
                font-size: 12px;
                margin-top: 10px;
            }

            .empty {
                padding: 25px;
                background: #222;
                border-radius: 10px;
                color: #aaa;
            }
        </style>
    </head>

    <body>
        <div class="container">

            <h2>My Media Library</h2>

            {% if videos %}

            <label for="videoSelect">Choose video</label>

            <select id="videoSelect">
                <option value="">-- Select video --</option>

                {% for video in videos %}
                <option value="{{ video.url }}"
                        data-name="{{ video.name }}">
                    {{ video.name }} ({{ video.size }} MB)
                </option>
                {% endfor %}
            </select>

            <div class="player-wrapper">
                <video id="video" controls playsinline preload="metadata"></video>
            </div>

            <div class="controls">

                <select id="audioSelect">
                    <option value="">Audio tracks</option>
                </select>

                <select id="subtitleSelect">
                    <option value="-1">Subtitles off</option>
                </select>

                <select id="speedSelect">
                    <option value="0.5">0.5x</option>
                    <option value="0.75">0.75x</option>
                    <option value="1" selected>1x Normal</option>
                    <option value="1.25">1.25x</option>
                    <option value="1.5">1.5x</option>
                    <option value="1.75">1.75x</option>
                    <option value="2">2x</option>
                </select>

                <button id="pipButton">Picture in Picture</button>
                <button id="fullscreenButton">Fullscreen</button>

            </div>

            <div class="status" id="status">
                Select a video to begin.
            </div>

            <div class="metadata" id="metadata"></div>

            {% else %}

            <div class="empty">
                No MKV or MP4 files found in Downloads.
            </div>

            {% endif %}

        </div>

        <script>
            const video = document.getElementById("video");
            const selector = document.getElementById("videoSelect");
            const status = document.getElementById("status");
            const metadata = document.getElementById("metadata");

            const audioSelect = document.getElementById("audioSelect");
            const subtitleSelect = document.getElementById("subtitleSelect");
            const speedSelect = document.getElementById("speedSelect");

            let player = null;
            let currentRequest = 0;

            function setStatus(message) {
                status.textContent = message;
            }

            async function initializePlayer() {
                if (!window.shaka) {
                    setStatus("Shaka Player failed to load. Check internet access.");
                    return;
                }

                shaka.polyfill.installAll();

                if (!shaka.Player.isBrowserSupported()) {
                    setStatus("This browser does not support Shaka Player.");
                    return;
                }

                player = new shaka.Player();
                await player.attach(video);

                player.addEventListener("error", event => {
                    setStatus("Playback error: " +
                        (event.detail?.message || event.detail?.code || "Unknown"));
                });

                player.addEventListener("trackschanged", updateTracks);
                player.addEventListener("adaptation", updateTracks);
            }

            function resetTracks() {
                audioSelect.innerHTML =
                    '<option value="">Audio tracks</option>';

                subtitleSelect.innerHTML =
                    '<option value="-1">Subtitles off</option>';
            }

            function updateTracks() {
                if (!player) return;

                resetTracks();

                const tracks = player.getVariantTracks();

                const audioTracks = [];

                for (const track of tracks) {
                    if (!audioTracks.some(t => t.audioId === track.audioId)) {
                        audioTracks.push(track);
                    }
                }

                audioTracks.forEach(track => {
                    const option = document.createElement("option");
                    option.value = track.id;
                    option.textContent =
                        track.language + " " +
                        (track.audioCodec || "") +
                        (track.channelsCount
                            ? " · " + track.channelsCount + " channels"
                            : "");

                    audioSelect.appendChild(option);
                });

                const textTracks = player.getTextTracks();

                textTracks.forEach(track => {
                    const option = document.createElement("option");
                    option.value = track.id;
                    option.textContent =
                        track.language + " · " +
                        (track.kind || "subtitle");

                    subtitleSelect.appendChild(option);
                });
            }

            async function prepareAndPlay(url, requestId) {
                try {
                    setStatus("Preparing video for playback...");

                    let response;

                    while (true) {
                        if (requestId !== currentRequest) return;

                        response = await fetch(url);

                        if (response.status === 202) {
                            setStatus("Remuxing video... Please wait.");
                            await new Promise(resolve =>
                                setTimeout(resolve, 3000)
                            );
                            continue;
                        }

                        if (!response.ok) {
                            throw new Error(
                                "Remux failed: HTTP " + response.status
                            );
                        }

                        break;
                    }

                    if (requestId !== currentRequest) return;

                    // Use the dedicated byte-range MP4 endpoint.
                    const playbackUrl = url.replace(
                        "/remux/",
                        "/remux-file/"
                    );

                    setStatus("Loading video...");

                    // Progressive MP4 playback.
                    // Shaka remains available for DASH/HLS content.
                    if (player) {
                        await player.unload();
                        await player.detach();
                        player = null;
                    }
                    
                    video.src = playbackUrl;
                    video.load();
                    
                    setStatus("MP4 loaded. Press play.");
                    
                    video.play().catch(() => {
                        setStatus("Ready. Press play to start.");
                    });

                    setStatus("Video ready. Press play.");

                    video.play().catch(() => {
                        setStatus("Video ready. Press play to start.");
                    });

                } catch (error) {
                    if (requestId === currentRequest) {
                        setStatus(error.message);
                    }
                }
            }

            selector?.addEventListener("change", async () => {
                const url = selector.value;

                currentRequest++;

                video.pause();
                video.removeAttribute("src");
                video.load();

                resetTracks();
                metadata.textContent = "";

                if (!url) {
                    setStatus("Select a video to begin.");
                    return;
                }

                const requestId = currentRequest;

                prepareAndPlay(url, requestId);
            });

            audioSelect?.addEventListener("change", () => {
                if (!player || !audioSelect.value) return;

                const track = player.getVariantTracks().find(
                    t => String(t.id) === audioSelect.value
                );

                if (track) {
                    player.selectVariantTrack(track, true);
                }
            });

            subtitleSelect?.addEventListener("change", () => {
                if (!player) return;

                if (subtitleSelect.value === "-1") {
                    player.setTextTrackVisibility(false);
                    return;
                }

                const track = player.getTextTracks().find(
                    t => String(t.id) === subtitleSelect.value
                );

                if (track) {
                    player.selectTextTrack(track);
                    player.setTextTrackVisibility(true);
                }
            });

            speedSelect?.addEventListener("change", () => {
                video.playbackRate = Number(speedSelect.value);
            });

            document.getElementById("pipButton")?.addEventListener(
                "click", async () => {
                    try {
                        if (document.pictureInPictureElement) {
                            await document.exitPictureInPicture();
                        } else {
                            await video.requestPictureInPicture();
                        }
                    } catch (error) {
                        setStatus("Picture-in-picture unavailable.");
                    }
                }
            );

            document.getElementById("fullscreenButton")?.addEventListener(
                "click", async () => {
                    try {
                        if (document.fullscreenElement) {
                            await document.exitFullscreen();
                        } else {
                            await video.requestFullscreen();
                        }
                    } catch (error) {
                        setStatus("Fullscreen unavailable.");
                    }
                }
            );

            video.addEventListener("loadedmetadata", () => {
                metadata.textContent =
                    video.videoWidth + " × " + video.videoHeight +
                    " · Duration: " +
                    (Number.isFinite(video.duration)
                        ? Math.round(video.duration / 60) + " min"
                        : "Unknown");
            });

            initializePlayer().catch(error => {
                setStatus("Player initialization failed: " + error.message);
            });
        </script>

    </body>
    </html>
    """

    return render_template_string(html, videos=videos)
    

if __name__ == "__main__":
    app.run(
        host="127.0.0.1",
        port=5000,
        debug=True
    )
