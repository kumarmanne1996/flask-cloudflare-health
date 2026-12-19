
from flask import Flask, jsonify
from datetime import datetime, timezone
from zoneinfo import ZoneInfo


app = Flask(__name__)


@app.route("/health", methods=["GET"])
def health():
    ist_iso = datetime.now(timezone.utc).astimezone(ZoneInfo("Asia/Kolkata")).isoformat()
    return jsonify({
        "status": "success",
        "message": "Kumar's Flask application is running",
        "timestamp": ist_iso
    }), 200


if __name__ == "__main__":
    app.run(
        host="127.0.0.1",
        port=5000,
        debug=False
    )
