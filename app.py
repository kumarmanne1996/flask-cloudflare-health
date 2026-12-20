
from flask import Flask, jsonify, render_template
from datetime import datetime, timezone, timedelta


app = Flask(__name__)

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


if __name__ == "__main__":
    app.run(
        host="127.0.0.1",
        port=5000,
        debug=True
    )
