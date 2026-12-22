"""SQLite storage for fish readings and alerts."""
import sqlite3
import threading
import time

import config

_lock = threading.Lock()
_conn = sqlite3.connect(config.DB_PATH, check_same_thread=False)
_conn.row_factory = sqlite3.Row

DIRECTIONS = ["Up", "Up-Right", "Right", "Down-Right", "Down", "Down-Left", "Left", "Up-Left", "Stationary"]


def init():
    with _lock:
        _conn.executescript("""
            CREATE TABLE IF NOT EXISTS readings (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                ts REAL NOT NULL, fish_id INTEGER, direction TEXT,
                x REAL, y REAL, nx REAL, ny REAL, speed REAL);
            CREATE INDEX IF NOT EXISTS idx_readings_ts ON readings(ts);
            CREATE TABLE IF NOT EXISTS snapshots (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                ts REAL NOT NULL, count INTEGER, avg_speed REAL, moving INTEGER);
            CREATE INDEX IF NOT EXISTS idx_snapshots_ts ON snapshots(ts);
            CREATE TABLE IF NOT EXISTS alerts (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                ts REAL NOT NULL, level TEXT, message TEXT);
        """)
        _conn.commit()


def save_snapshot(ts, msg):
    w = msg.get("frame_w") or 1
    h = msg.get("frame_h") or 1
    fish = msg.get("fish", [])
    rows = [(ts, f["id"], f["direction"], f["x"], f["y"], f["x"] / w, f["y"] / h, f["speed"]) for f in fish]
    speeds = [f["speed"] for f in fish]
    moving = sum(1 for f in fish if f["direction"] != "Stationary")
    with _lock:
        _conn.executemany(
            "INSERT INTO readings(ts, fish_id, direction, x, y, nx, ny, speed) VALUES (?,?,?,?,?,?,?,?)", rows)
        _conn.execute("INSERT INTO snapshots(ts, count, avg_speed, moving) VALUES (?,?,?,?)",
                      (ts, len(fish), sum(speeds) / len(speeds) if speeds else 0, moving))
        _conn.commit()


def add_alert(level, message):
    ts = time.time()
    with _lock:
        cur = _conn.execute("INSERT INTO alerts(ts, level, message) VALUES (?,?,?)", (ts, level, message))
        _conn.commit()
        return {"id": cur.lastrowid, "ts": ts, "level": level, "message": message}


def _query(sql, args=()):
    with _lock:
        return [dict(r) for r in _conn.execute(sql, args).fetchall()]


def alerts(limit=20):
    return _query("SELECT * FROM alerts ORDER BY id DESC LIMIT ?", (limit,))


def history(minutes, bucket_seconds):
    since = time.time() - minutes * 60
    return _query("""
        SELECT CAST(ts / ? AS INTEGER) * ? AS t,
               ROUND(AVG(count), 2) AS count,
               ROUND(AVG(avg_speed), 1) AS speed,
               ROUND(AVG(moving), 2) AS moving
        FROM snapshots WHERE ts >= ? GROUP BY CAST(ts / ? AS INTEGER) ORDER BY t
    """, (bucket_seconds, bucket_seconds, since, bucket_seconds))


def directions(minutes):
    since = time.time() - minutes * 60
    rows = _query("SELECT direction, COUNT(*) AS n FROM readings WHERE ts >= ? GROUP BY direction", (since,))
    counts = {d: 0 for d in DIRECTIONS}
    for r in rows:
        counts[r["direction"]] = r["n"]
    return counts


def heatmap(minutes, cols, rows):
    since = time.time() - minutes * 60
    cells = _query("""
        SELECT MIN(CAST(nx * ? AS INTEGER), ? - 1) AS cx, MIN(CAST(ny * ? AS INTEGER), ? - 1) AS cy, COUNT(*) AS n
        FROM readings WHERE ts >= ? GROUP BY cx, cy
    """, (cols, cols, rows, rows, since))
    grid = [[0] * cols for _ in range(rows)]
    for c in cells:
        if 0 <= c["cy"] < rows and 0 <= c["cx"] < cols:
            grid[c["cy"]][c["cx"]] = c["n"]
    return grid


def fish_stats(minutes):
    since = time.time() - minutes * 60
    return _query("""
        SELECT fish_id, COUNT(*) AS samples, ROUND(AVG(speed), 1) AS avg_speed, ROUND(MAX(speed), 1) AS max_speed,
               ROUND(SUM(CASE WHEN direction != 'Stationary' THEN 1 ELSE 0 END) * 100.0 / COUNT(*), 0) AS active_pct
        FROM readings WHERE ts >= ? GROUP BY fish_id ORDER BY samples DESC LIMIT 20
    """, (since,))


def export_rows(minutes):
    since = time.time() - minutes * 60
    return _query("SELECT ts, fish_id, direction, x, y, speed FROM readings WHERE ts >= ? ORDER BY ts", (since,))


def cleanup():
    cutoff = time.time() - config.KEEP_DAYS * 86400
    with _lock:
        _conn.execute("DELETE FROM readings WHERE ts < ?", (cutoff,))
        _conn.execute("DELETE FROM snapshots WHERE ts < ?", (cutoff,))
        _conn.commit()
