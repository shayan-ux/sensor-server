
import os
import sqlite3
import datetime
from flask import Flask, request, render_template, jsonify

app = Flask(__name__)

DB_PATH = os.environ.get("DB_PATH", "database.db")
API_KEY = os.environ.get("API_KEY")  # if set, requests must include ?key=...

def get_conn():
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    return conn

def init_db():
    conn = get_conn()
    c = conn.cursor()
    c.execute('''CREATE TABLE IF NOT EXISTS sensor_data (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    temperature REAL,
                    humidity REAL,
                    soil INTEGER,
                    timestamp TEXT
                )''')
    conn.commit()
    conn.close()


init_db()

@app.route("/health")
def health():
    return "ok", 200

@app.route("/data", methods=["GET", "POST"])
def receive_data():
    if API_KEY:
        key = request.args.get("key") or request.headers.get("X-API-Key")
        if key != API_KEY:
            return "unauthorized", 401

    if request.method == "POST" and request.is_json:
        payload = request.get_json(silent=True) or {}
        temp = payload.get("temp")
        hum = payload.get("hum")
        soil = payload.get("soil")
        ts = payload.get("ts")
    else:
        temp = request.args.get("temp", type=float)
        hum = request.args.get("hum", type=float)
        soil = request.args.get("soil", type=int)
        ts = request.args.get("ts")

    if temp is None or hum is None or soil is None:
        return "missing temp/hum/soil", 400

    try:
        temp = float(temp)
        hum = float(hum)
        soil = int(soil)
    except Exception:
        return "bad format", 400

    if ts:
        timestamp = ts
    else:
        timestamp = datetime.datetime.now().strftime("%Y-%m-%d %H:%M:%S")

    conn = get_conn()
    c = conn.cursor()
    c.execute(
        "INSERT INTO sensor_data (temperature, humidity, soil, timestamp) VALUES (?, ?, ?, ?)",
        (temp, hum, soil, timestamp),
    )
    conn.commit()
    conn.close()

    return jsonify({"status": "ok", "temp": temp, "hum": hum, "soil": soil, "timestamp": timestamp})

@app.route("/latest")
def latest():
    conn = get_conn()
    c = conn.cursor()
    c.execute("SELECT * FROM sensor_data ORDER BY id DESC LIMIT 1")
    row = c.fetchone()
    conn.close()
    if not row:
        return jsonify({})
    return jsonify(dict(row))

@app.route("/all")
def all_data():
    limit = request.args.get("limit", default=100, type=int)
    conn = get_conn()
    c = conn.cursor()
    c.execute("SELECT * FROM sensor_data ORDER BY id DESC LIMIT ?", (limit,))
    rows = [dict(r) for r in c.fetchall()]
    conn.close()
    return jsonify(rows)

@app.route("/")
def dashboard():
    return render_template("dashboard.html")

if __name__ == "__main__":
    app.run(host="0.0.0.0", port=int(os.environ.get("PORT", 5000)), debug=True)
