
import os
import hmac
from pathlib import Path
from flask import (
    Blueprint,
    request,
    jsonify,
    send_from_directory,
    abort,
    render_template_string
)

video_bp = Blueprint("video", __name__)

# Android Downloads folder
DOWNLOADS_DIR = Path.home() / "storage" / "downloads"/ "movies"

# Set this in your Termux environment
STREAM_TOKEN = "replace-with-a-long-random-secret-key-for-stream-token"
STREAM_TOKEN = "KSbBOKAT0J6cr7QJkzh3HrwCpggTdKFVbyomHI70LCQ"

ALLOWED_EXTENSIONS = {".mkv", ".mp4"}

def authenticate(token):
    if not STREAM_TOKEN:
        abort(503)

    if not hmac.compare_digest(token, STREAM_TOKEN):
        abort(404)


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
