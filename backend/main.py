"""
Fish Tracker dashboard backend (FastAPI).

* Receives fish data from the tracker over MQTT (IoT) or HTTP POST /api/ingest
* Stores it in SQLite
* Pushes live updates to the React dashboard over WebSocket /ws
* Raises alerts (no fish movement, tracker offline)

Run:  uvicorn main:app --reload --port 8000     (from the backend folder)
"""
import asyncio
import csv
import io
import json
import os
import time
from contextlib import asynccontextmanager

from fastapi import FastAPI, Request, WebSocket, WebSocketDisconnect
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, StreamingResponse
from fastapi.staticfiles import StaticFiles

import config
import database as db


class State:
    def __init__(self):
        self.latest = None
        self.last_seen = 0.0
        self.last_movement = time.time()
        self.online = False
        self.inactive_alerted = False
        self.mqtt_connected = False
        self.clients: set[WebSocket] = set()
        self.queue: asyncio.Queue | None = None
        self.loop: asyncio.AbstractEventLoop | None = None


state = State()


# ---------------------------------------------------------------- broadcasting
async def broadcast(payload):
    text = json.dumps(payload)
    dead = []
    for ws in list(state.clients):
        try:
            await ws.send_text(text)
        except Exception:
            dead.append(ws)
    for ws in dead:
        state.clients.discard(ws)


def status_payload():
    return {
        "tracker_online": state.online,
        "last_seen": state.last_seen or None,
        "mqtt_enabled": config.MQTT_ENABLED,
        "mqtt_connected": state.mqtt_connected,
        "mqtt_topic": config.MQTT_TOPIC if config.MQTT_ENABLED else None,
        "video_url": config.VIDEO_URL,
        "inactivity_seconds": config.INACTIVITY_SECONDS,
        "clients": len(state.clients),
    }


async def raise_alert(level, message):
    alert = db.add_alert(level, message)
    print(f"[alert] {level}: {message}")
    await broadcast({"type": "alert", "data": alert})


# ---------------------------------------------------------------- processing
def valid(msg):
    return isinstance(msg, dict) and isinstance(msg.get("fish"), list) and all(
        isinstance(f, dict) and {"id", "direction", "x", "y", "speed"} <= f.keys() for f in msg["fish"])


async def process_messages():
    while True:
        msg = await state.queue.get()
        if not valid(msg):
            print("[ingest] ignored invalid message")
            continue
        now = time.time()
        msg["received"] = now
        db.save_snapshot(now, msg)
        state.latest = msg
        state.last_seen = now
        if any(f["direction"] != "Stationary" for f in msg["fish"]):
            state.last_movement = now
            if state.inactive_alerted:
                state.inactive_alerted = False
                await raise_alert("info", "Fish movement resumed")
        if not state.online:
            state.online = True
            state.last_movement = max(state.last_movement, now)
            await raise_alert("info", "Tracker online")
            await broadcast({"type": "status", "data": status_payload()})
        await broadcast({"type": "snapshot", "data": msg})


async def check_alerts():
    cleanup_at = 0
    while True:
        await asyncio.sleep(config.ALERT_CHECK_SECONDS)
        now = time.time()
        if state.online and now - state.last_seen > config.OFFLINE_SECONDS:
            state.online = False
            await raise_alert("warning", f"Tracker offline: no data for {config.OFFLINE_SECONDS}s")
            await broadcast({"type": "status", "data": status_payload()})
        if state.online and not state.inactive_alerted and now - state.last_movement > config.INACTIVITY_SECONDS:
            state.inactive_alerted = True
            mins = config.INACTIVITY_SECONDS / 60
            await raise_alert("danger", f"No fish movement for {mins:g} minutes. Check the fish and the water")
        if now > cleanup_at:
            db.cleanup()
            cleanup_at = now + 3600


# ---------------------------------------------------------------- MQTT
def start_mqtt():
    import paho.mqtt.client as mqtt

    client = mqtt.Client(mqtt.CallbackAPIVersion.VERSION2)

    def on_connect(c, userdata, flags, rc, props):
        state.mqtt_connected = not rc.is_failure
        print(f"[mqtt] connected to {config.MQTT_BROKER}: {rc}; subscribing to {config.MQTT_TOPIC}")
        c.subscribe(config.MQTT_TOPIC)

    def on_disconnect(c, userdata, flags, rc, props):
        state.mqtt_connected = False
        print(f"[mqtt] disconnected: {rc}")

    def on_message(c, userdata, m):
        try:
            msg = json.loads(m.payload)
        except ValueError:
            return
        state.loop.call_soon_threadsafe(state.queue.put_nowait, msg)

    client.on_connect = on_connect
    client.on_disconnect = on_disconnect
    client.on_message = on_message
    client.connect_async(config.MQTT_BROKER, config.MQTT_PORT, keepalive=30)
    client.loop_start()
    return client


# ---------------------------------------------------------------- app
@asynccontextmanager
async def lifespan(app):
    db.init()
    state.loop = asyncio.get_running_loop()
    state.queue = asyncio.Queue()
    tasks = [asyncio.create_task(process_messages()), asyncio.create_task(check_alerts())]
    client = start_mqtt() if config.MQTT_ENABLED else None
    yield
    for t in tasks:
        t.cancel()
    if client:
        client.loop_stop()
        client.disconnect()


app = FastAPI(title="Fish Tracker API", lifespan=lifespan)
app.add_middleware(CORSMiddleware, allow_origins=["*"], allow_methods=["*"], allow_headers=["*"])


@app.post("/api/ingest")
async def ingest(request: Request):
    """The tracker posts here when TRANSPORT = 'http'."""
    msg = await request.json()
    if not valid(msg):
        return {"ok": False, "error": "invalid message"}
    await state.queue.put(msg)
    return {"ok": True}


@app.get("/api/status")
def get_status():
    return status_payload()


@app.get("/api/latest")
def get_latest():
    return state.latest or {"fish": [], "count": 0}


@app.get("/api/history")
def get_history(minutes: int = 10):
    bucket = max(1, minutes * 60 // 120)       # about 120 points on the chart
    return db.history(minutes, bucket)


@app.get("/api/directions")
def get_directions(minutes: int = 10):
    return db.directions(minutes)


@app.get("/api/heatmap")
def get_heatmap(minutes: int = 60, cols: int = 32, rows: int = 24):
    return {"cols": cols, "rows": rows, "grid": db.heatmap(minutes, cols, rows)}


@app.get("/api/fish-stats")
def get_fish_stats(minutes: int = 10):
    return db.fish_stats(minutes)


@app.get("/api/alerts")
def get_alerts(limit: int = 20):
    return db.alerts(limit)


@app.get("/api/export.csv")
def export_csv(minutes: int = 60):
    buf = io.StringIO()
    w = csv.writer(buf)
    w.writerow(["time", "fish_id", "direction", "x", "y", "speed_px_s"])
    for r in db.export_rows(minutes):
        w.writerow([time.strftime("%Y-%m-%d %H:%M:%S", time.localtime(r["ts"])),
                    r["fish_id"], r["direction"], r["x"], r["y"], r["speed"]])
    buf.seek(0)
    return StreamingResponse(iter([buf.getvalue()]), media_type="text/csv",
                             headers={"Content-Disposition": "attachment; filename=fish_data.csv"})


@app.websocket("/ws")
async def websocket(ws: WebSocket):
    await ws.accept()
    state.clients.add(ws)
    await ws.send_text(json.dumps({"type": "status", "data": status_payload()}))
    if state.latest and state.online:
        await ws.send_text(json.dumps({"type": "snapshot", "data": state.latest}))
    try:
        while True:
            await ws.receive_text()      # keep the connection open
    except WebSocketDisconnect:
        pass
    finally:
        state.clients.discard(ws)


# Serve the built React dashboard (after `npm run build`) at http://localhost:8000
DIST = os.path.join(os.path.dirname(__file__), "..", "frontend", "dist")
if os.path.isdir(DIST):
    app.mount("/assets", StaticFiles(directory=os.path.join(DIST, "assets")), name="assets")

    @app.get("/")
    def index():
        return FileResponse(os.path.join(DIST, "index.html"))
