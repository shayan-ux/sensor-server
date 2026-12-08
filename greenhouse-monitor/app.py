import hmac
import math
import os
import sqlite3
from contextlib import closing
from datetime import datetime, timedelta, timezone
from pathlib import Path

from flask import Flask, jsonify, render_template, request


def create_app(config=None):
    app = Flask(__name__)
    app.config.from_mapping(
        DB_PATH=os.environ.get("GREENHOUSE_DB", str(Path(app.instance_path) / "readings.sqlite3")),
        API_KEY=os.environ.get("GREENHOUSE_API_KEY", ""),
        MAX_CONTENT_LENGTH=4096,
    )
    if config:
        app.config.update(config)
    Path(app.config["DB_PATH"]).parent.mkdir(parents=True, exist_ok=True)

    def connect():
        db = sqlite3.connect(app.config["DB_PATH"])
        db.row_factory = sqlite3.Row
        return db

    with closing(connect()) as db, db:
        db.execute("""CREATE TABLE IF NOT EXISTS readings (
            id INTEGER PRIMARY KEY, timestamp TEXT NOT NULL,
            temperature REAL NOT NULL, humidity REAL NOT NULL, soil REAL NOT NULL,
            pump INTEGER NOT NULL, fan INTEGER NOT NULL)""")

    @app.get("/")
    def dashboard():
        return render_template("dashboard.html")

    @app.get("/health")
    def health():
        return {"status": "ok"}

    @app.post("/data")
    def ingest():
        key = app.config["API_KEY"]
        if not key:
            return {"error": "Device ingestion is disabled"}, 503
        supplied = request.headers.get("X-API-Key", "")
        if not hmac.compare_digest(supplied.encode(), key.encode()):
            return {"error": "Unauthorized"}, 401
        body = request.get_json(silent=True)
        if not isinstance(body, dict):
            return {"error": "Expected a JSON object"}, 400
        try:
            temp = measurement(body["temp"], -40, 125)
            humidity = measurement(body["hum"], 0, 100)
            soil = measurement(body["soil"], 0, 100)
            pump, fan = body["pump"], body["fan"]
            if any(type(state) not in (int, bool) or state not in (0, 1) for state in (pump, fan)):
                raise ValueError
        except (KeyError, TypeError, ValueError, OverflowError):
            return {"error": "Invalid temp, hum, soil, pump or fan"}, 400
        now = datetime.now(timezone.utc).isoformat(timespec="seconds")
        with closing(connect()) as db, db:
            db.execute(
                "INSERT INTO readings(timestamp, temperature, humidity, soil, pump, fan) VALUES (?, ?, ?, ?, ?, ?)",
                (now, temp, humidity, soil, int(pump), int(fan)),
            )
        return {"status": "accepted"}, 201

    @app.get("/api/readings")
    def readings():
        mode = request.args.get("mode", "demo")
        if mode not in ("demo", "live"):
            return {"error": "Unknown mode"}, 400
        limit = max(1, min(288, request.args.get("limit", 48, type=int)))
        if mode == "demo":
            values = demo_readings(limit)
        else:
            with closing(connect()) as db:
                rows = db.execute("SELECT * FROM readings ORDER BY id DESC LIMIT ?", (limit,))
                values = [dict(row) for row in rows][::-1]
        latest = values[-1] if values else None
        live_now = datetime.now(timezone.utc) if mode == "live" else None
        alerts = alerts_for(latest, live_now) if latest else []
        response = jsonify(mode=mode, readings=values, alerts=alerts)
        response.headers["Cache-Control"] = "no-store"
        return response

    return app


def measurement(value, minimum, maximum):
    if isinstance(value, bool):
        raise ValueError
    result = float(value)
    if not math.isfinite(result) or not minimum <= result <= maximum:
        raise ValueError
    return result


def alerts_for(reading, now):
    alerts = []
    if reading["temperature"] >= 32:
        alerts.append({"title": "High temperature", "detail": "Air temperature is at or above 32 °C."})
    if reading["soil"] <= 30:
        alerts.append({"title": "Dry soil", "detail": "Soil moisture is at or below 30%."})
    if now and (now - datetime.fromisoformat(reading["timestamp"])).total_seconds() > 45:
        alerts.append({"title": "Device offline", "detail": "No reading received in the last 45 seconds."})
    return alerts


def demo_readings(limit):
    now = datetime.now(timezone.utc).replace(second=0, microsecond=0)
    return [
        {
            "timestamp": (now - timedelta(minutes=5 * ago)).isoformat(),
            "temperature": round(33.2 - 0.13 * ago + math.sin(ago * .43) * .75, 1),
            "humidity": round(61 + ago * .17 + math.sin(ago * .32) * 2.8, 1),
            "soil": round(min(80, 28 + ago * .41 + math.sin(ago * .31) * 1.8), 1),
            "pump": int(ago < 3),
            "fan": int(ago < 9),
        }
        for ago in range(limit - 1, -1, -1)
    ]


if __name__ == "__main__":
    create_app().run(host=os.environ.get("GREENHOUSE_HOST", "127.0.0.1"),
                     port=int(os.environ.get("PORT", "5050")))
