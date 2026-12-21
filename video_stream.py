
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
DOWNLOADS_DIR = Path.home() / "storage" / "downloads"/ "Transmission"


# Set this in your Termux environment
STREAM_TOKEN = "replace-with-a-long-random-secret-key-for-stream-token"
STREAM_TOKEN = "KSbBOKAT0J6cr7QJkzh3HrwCpggTdKFVbyomHI70LCQ"

ALLOWED_EXTENSIONS = {".mkv", ".mp4"}

def authenticate(token):
    if not STREAM_TOKEN:
        abort(503)

    if not hmac.compare_digest(token, STREAM_TOKEN):
        abort(404)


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
