# Aquarium Fish Tracker (IoT + Computer Vision)

A camera above the aquarium watches the fish. The tracker finds each fish, follows it, and works out its
**direction** (Up, Down, Left, Right and the diagonals, or Stationary) and **speed**. The data is sent over
**MQTT** (the IoT part) to a **FastAPI** backend, which stores it and pushes it live to a **React dashboard**.

```
Camera ─▶ tracker/ (Python + OpenCV) ──MQTT──▶ backend/ (FastAPI + SQLite) ──WebSocket──▶ frontend/ (React)
              │  └─ CSV log (tracker/logs)                    └─ alerts
              └─ live video stream http://localhost:8001/video ─────────────────────────▶ dashboard
```

## Folder layout

| Folder | What it does |
|---|---|
| `tracker/` | `tracker.py` does detection, tracking, direction, speed, CSV log, MQTT/HTTP publishing and the MJPEG video stream. `config.py` holds all the settings. |
| `backend/` | `main.py` is the FastAPI app (MQTT subscriber, REST API, WebSocket, alerts). `database.py` handles SQLite. |
| `frontend/` | The React (Vite) dashboard: live video, tank map, fish cards, direction compass, charts, heatmap, alerts. |
| `car/` | **Fish-controlled omni wheel car**: Arduino Mega firmware + laptop bridge. See **[car/GUIDE.md](car/GUIDE.md)** |
| `start_all.ps1` | Starts everything with one command (`-Car` also starts the car bridge). |

## First-time setup (Windows)

You need Python 3.10+ and Node.js 18+. Run these in PowerShell inside `C:\Fish-Controlled-Car`:

```powershell
python -m venv venv
.\venv\Scripts\pip install -r tracker\requirements.txt -r backend\requirements.txt -r car\requirements.txt
cd frontend; npm install; npm run build; cd ..
```

## Run it

**Easiest:** start everything at once.

```powershell
.\start_all.ps1 -Source demo     # simulated fish, no camera needed
.\start_all.ps1                  # USB aquarium camera (index 2 on this laptop)
.\start_all.ps1 -Source 0        # a different camera index
```

Then open **http://localhost:8000**.

**Manually, in 2 terminals:**

```powershell
# Terminal 1: backend + dashboard
cd backend; ..\venv\Scripts\python -m uvicorn main:app --host 0.0.0.0 --port 8000

# Terminal 2: tracker
cd tracker; ..\venv\Scripts\python tracker.py --source 0
```

Tracker options:

| Option | Meaning |
|---|---|
| `--source 2` / `0` / `demo` / `video.mp4` | Camera index (2 = the USB aquarium camera on this laptop), simulated tank, or a recorded video |
| `--mode color` / `motion` / `motion+color` | Detection method (see below) |
| `--max-fish 1` | Keep only the N biggest blobs (0 = no limit) |
| `--transport mqtt` / `http` / `none` | How data is sent to the backend (default `mqtt`) |
| `--headless` | No video windows (for a Raspberry Pi without a screen) |
| `--no-stream` | Turn off the live video stream |

Press **q** in the video window to stop the tracker.

**Dashboard development mode (hot reload):** `cd frontend; npm run dev`, then open http://localhost:5173.

## Calibrate for your fish (do this once)

```powershell
cd tracker; ..\venv\Scripts\python calibrate_color.py
```

1. **Click on the fish** in the "Camera" window. Its colour range is measured automatically.
2. Adjust the sliders until **only the fish** is white in the "Mask" window: no shadow, water or gravel.
3. Press **r** and drag a box around the water/tank floor, then press ENTER. This removes reflections of the fish in the side glass.
4. Press **s** to save to `config.py`, then **q** to quit.

## How the detection works

`DETECTION_MODE` in `config.py` chooses the method:

| Mode | How | Good for |
|---|---|---|
| `color` (default) | Pixels with the fish's colour (`FISH_HSV_LOWER`/`UPPER`) | **Ignores shadows** and also finds a fish that is standing still |
| `motion` | Background subtraction (MOG2): anything that changes | Fish of any colour, but also picks up shadows |
| `motion+color` | Moving and fish-coloured | Coloured fish when there are static orange decorations |

1. **Finding fish:** see the table above. In `motion` mode the program first learns the empty tank for ~2 seconds (`LEARNING_FRAMES`).
2. **Cleaning:** blur and morphology remove noise. Blobs between `MIN_AREA` and `MAX_AREA` count as fish.
   Only the `MAX_FISH` biggest are kept (set it to your number of fish; 0 = no limit), and only inside `ROI` if one is set.
3. **Tracking:** each blob is matched to the nearest fish from the previous frame (`MAX_MATCH_DIST`), so every fish keeps an ID.
4. **Direction and speed:** from the fish's last `HISTORY` positions. If the speed is below `MIN_SPEED` px/s,
   the fish is "Stationary". Otherwise the movement angle is rounded to one of 8 directions.
   "Up" means towards the top edge of the camera picture.

## Tuning (`tracker/config.py`)

| Problem | Change |
|---|---|
| Shadow of the fish detected | Use `DETECTION_MODE = "color"` and run `calibrate_color.py` |
| Reflections in the glass detected | Set `MAX_FISH` to your number of fish, and draw the tank box (`r`) in `calibrate_color.py` |
| Fish not detected in colour mode | Run `calibrate_color.py` again (the lighting may have changed) |
| Many tiny false detections | Increase `MIN_AREA` or `BG_VAR_THRESHOLD` |
| Small fish not detected | Decrease `MIN_AREA` |
| Fish IDs change a lot | Increase `MAX_MATCH_DIST` / `MAX_MISSED` |
| Direction flickers | Increase `HISTORY` or `MIN_SPEED` |
| Bubbles or the tank edge detected | Set `ROI = (x, y, w, h)` to only look inside the water |
| Everything turns white | The camera moved or the lighting changed. Fix the mount and the light |

Note: in `motion` mode, a fish that stops completely fades into the background after a while. `color` mode doesn't have this problem.

## IoT / MQTT

By default both the tracker and the backend use the public broker `broker.hivemq.com` and topic
`fishtracker-k7q3x9/data`. You can also watch the data on your phone with **IoT MQTT Panel** (Android) or
**MQTTool** (iOS): connect to the same broker and subscribe to the topic.

Message format (once per second):

```json
{"time": "2026-12-21T11:40:05", "frame_w": 640, "frame_h": 480, "count": 2,
 "fish": [{"id": 3, "direction": "Left", "x": 310, "y": 145, "speed": 42.5}]}
```

The public broker is readable by anyone who knows the topic. For a private setup, install Mosquitto and set
`FISH_MQTT_BROKER` (or edit both `config.py` files). If there is no internet, run the tracker with
`--transport http` and it posts straight to the backend.

## Running the tracker on a Raspberry Pi

1. Install Raspberry Pi OS (64-bit) and plug in the USB camera.
2. `sudo apt install python3-opencv python3-numpy && pip install paho-mqtt --break-system-packages`
3. Copy the `tracker/` folder and run `python3 tracker.py --source 0 --headless`.
4. On the PC running the backend, set the video URL to the Pi:
   `$env:FISH_VIDEO_URL="http://<pi-ip>:8001/video"` before starting uvicorn.
5. To start the tracker at boot: `crontab -e` → `@reboot cd /home/pi/tracker && python3 tracker.py --headless`

## Backend API

| Endpoint | Returns |
|---|---|
| `GET /api/status` | Tracker online/offline, MQTT state, video URL |
| `GET /api/latest` | Latest fish snapshot |
| `GET /api/history?minutes=10` | Fish count, moving fish and average speed over time |
| `GET /api/directions?minutes=10` | How often each direction occurred |
| `GET /api/heatmap?minutes=60` | Grid of where fish spent time |
| `GET /api/fish-stats?minutes=10` | Per-fish average/max speed and % active |
| `GET /api/alerts` | Recent alerts |
| `GET /api/export.csv?minutes=60` | Download data as CSV |
| `POST /api/ingest` | Tracker sends data here in `http` mode |
| `WS /ws` | Live snapshots, alerts and status |

Alerts: **no fish movement for 10 minutes** (`FISH_INACTIVITY_SECONDS`) and **tracker offline**.
Click "Enable alerts" in the dashboard to get browser notifications.

## Next steps

- Train **YOLOv8** (`pip install ultralytics`) on photos of your fish for better detection and species names.
- Add DS18B20 temperature and pH sensors on the Pi and publish them on the same MQTT broker.
- Convert speed from px/s to cm/s: measure the tank width in cm and divide by its width in pixels.
