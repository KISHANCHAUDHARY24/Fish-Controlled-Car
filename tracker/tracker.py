"""
Fish Tracker - detects fish in a top-view aquarium camera, tracks each fish,
and works out its direction and speed.

Outputs:
  * live window (unless --headless)
  * CSV log in tracker/logs/
  * JSON messages over MQTT or HTTP (for the dashboard)
  * MJPEG video stream at http://<this-pc>:8001/video

Run:   python tracker.py                 (camera 0)
       python tracker.py --source demo   (simulated fish, no camera needed)
       python tracker.py --source 1 --headless --transport http
"""
import argparse
import csv
import json
import math
import os
import threading
import time
import urllib.request
from collections import deque
from datetime import datetime
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

import cv2
import numpy as np

import config

DIRECTIONS = ["Right", "Up-Right", "Up", "Up-Left", "Left", "Down-Left", "Down", "Down-Right"]


# ======================================================================
# Direction / tracking
# ======================================================================
def get_direction(dx, dy, speed):
    if speed < config.MIN_SPEED:
        return "Stationary"
    angle = math.degrees(math.atan2(-dy, dx)) % 360   # -dy: image y axis points down
    return DIRECTIONS[int((angle + 22.5) // 45) % 8]


class Track:
    def __init__(self, tid, point, t):
        self.id = tid
        self.points = deque([(point[0], point[1], t)], maxlen=config.HISTORY)
        self.missed = 0
        self.seen = 1
        self.direction = "Stationary"
        self.speed = 0.0          # pixels per second
        self.vx = self.vy = 0.0   # velocity in pixels per second (image x right, y down)

    @property
    def pos(self):
        return self.points[-1][0], self.points[-1][1]

    def update(self, point, t):
        self.points.append((point[0], point[1], t))
        self.missed = 0
        self.seen += 1
        x0, y0, t0 = self.points[0]
        x1, y1, t1 = self.points[-1]
        dt = t1 - t0
        self.speed = math.hypot(x1 - x0, y1 - y0) / dt if dt > 0 else 0.0
        self.vx = (x1 - x0) / dt if dt > 0 else 0.0
        self.vy = (y1 - y0) / dt if dt > 0 else 0.0
        self.direction = get_direction(x1 - x0, y1 - y0, self.speed)


class FishTracker:
    def __init__(self):
        self.bg = cv2.createBackgroundSubtractorMOG2(
            history=config.BG_HISTORY, varThreshold=config.BG_VAR_THRESHOLD, detectShadows=True)
        self.kernel = cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (5, 5))
        self.tracks = []
        self.next_id = 0
        self.frame_no = 0

    @property
    def uses_motion(self):
        return config.DETECTION_MODE in ("motion", "motion+color")

    @staticmethod
    def color_mask(blur):
        hsv = cv2.cvtColor(blur, cv2.COLOR_BGR2HSV)
        lo, hi = config.FISH_HSV_LOWER, config.FISH_HSV_UPPER
        if lo[0] <= hi[0]:
            return cv2.inRange(hsv, lo, hi)
        # hue range wraps around red (e.g. 170..10)
        return cv2.inRange(hsv, lo, (179, hi[1], hi[2])) | cv2.inRange(hsv, (0, lo[1], lo[2]), hi)

    def detect(self, frame):
        """Return list of (cx, cy, (x, y, w, h), area) for fish blobs (biggest first), and the mask."""
        blur = cv2.GaussianBlur(frame, (5, 5), 0)
        mode = config.DETECTION_MODE
        if self.uses_motion:
            motion = self.bg.apply(blur)
            _, motion = cv2.threshold(motion, 200, 255, cv2.THRESH_BINARY)   # drop grey "shadow" pixels (127)
        if mode == "motion":
            mask = motion
        elif mode == "color":
            mask = self.color_mask(blur)
        else:  # motion+color: moving pixels that are also fish-coloured
            mask = cv2.bitwise_and(motion, cv2.dilate(self.color_mask(blur), self.kernel, iterations=2))
        mask = cv2.morphologyEx(mask, cv2.MORPH_OPEN, self.kernel, iterations=1)
        mask = cv2.morphologyEx(mask, cv2.MORPH_CLOSE, self.kernel, iterations=2)
        if config.ROI:
            x, y, w, h = config.ROI
            roi_mask = np.zeros_like(mask)
            roi_mask[y:y + h, x:x + w] = 255
            mask = cv2.bitwise_and(mask, roi_mask)

        contours, _ = cv2.findContours(mask, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)
        dets = []
        for c in contours:
            area = cv2.contourArea(c)
            if config.MIN_AREA < area < config.MAX_AREA:
                x, y, w, h = cv2.boundingRect(c)
                dets.append((x + w // 2, y + h // 2, (x, y, w, h), area))
        dets.sort(key=lambda d: d[3], reverse=True)
        if config.MAX_FISH:
            dets = dets[:config.MAX_FISH]
        return dets, mask

    @property
    def learning(self):
        return self.uses_motion and self.frame_no <= config.LEARNING_FRAMES

    def update(self, frame):
        self.frame_no += 1
        now = time.time()
        dets, mask = self.detect(frame)
        if self.learning:      # still learning the background
            return [], dets, mask

        # Greedy nearest-neighbour matching, closest pairs first
        pairs = []
        for ti, t in enumerate(self.tracks):
            for di, d in enumerate(dets):
                dist = math.dist(t.pos, d[:2])
                if dist < config.MAX_MATCH_DIST:
                    pairs.append((dist, ti, di))
        pairs.sort()
        used_t, used_d = set(), set()
        for _, ti, di in pairs:
            if ti in used_t or di in used_d:
                continue
            self.tracks[ti].update(dets[di][:2], now)
            used_t.add(ti)
            used_d.add(di)
        for ti, t in enumerate(self.tracks):
            if ti not in used_t:
                t.missed += 1
        self.tracks = [t for t in self.tracks if t.missed <= config.MAX_MISSED]
        for di, d in enumerate(dets):
            if di not in used_d:
                self.tracks.append(Track(self.next_id, d[:2], now))
                self.next_id += 1

        confirmed = [t for t in self.tracks if t.seen >= config.MIN_TRACK_FRAMES]
        if config.MAX_FISH:   # never report more fish than there are: prefer currently-seen, long-lived tracks
            confirmed.sort(key=lambda t: (t.missed, -t.seen))
            confirmed = confirmed[:config.MAX_FISH]
        return confirmed, dets, mask


# ======================================================================
# Video sources
# ======================================================================
class DemoSource:
    """Simulated top-view aquarium: dark fish swimming over light sand."""

    def __init__(self, w=640, h=480, n_fish=4, fps=30):
        self.w, self.h, self.fps = w, h, fps
        self.rng = np.random.default_rng()
        self.bg = np.full((h, w, 3), (205, 195, 175), np.uint8)
        noise = self.rng.integers(-12, 12, (h, w, 1), dtype=np.int16)
        self.bg = np.clip(self.bg.astype(np.int16) + noise, 0, 255).astype(np.uint8)
        cv2.rectangle(self.bg, (0, 0), (w - 1, h - 1), (90, 80, 60), 8)   # tank glass
        colors = [(30, 90, 230), (40, 40, 40), (200, 120, 30), (60, 160, 60), (150, 50, 150)]
        self.fish = []
        for i in range(n_fish):
            ang = self.rng.uniform(0, 2 * math.pi)
            self.fish.append({"x": self.rng.uniform(80, w - 80), "y": self.rng.uniform(80, h - 80),
                              "ang": ang, "spd": self.rng.uniform(1.5, 3.5), "pause": 0,
                              "color": colors[i % len(colors)]})
        self.last = time.time()

    def read(self):
        frame = self.bg.copy()
        for f in self.fish:
            if f["pause"] > 0:
                f["pause"] -= 1
            else:
                f["ang"] += self.rng.normal(0, 0.08)
                if self.rng.random() < 0.003:
                    f["pause"] = int(self.rng.integers(30, 120))   # fish rests sometimes
                f["x"] += math.cos(f["ang"]) * f["spd"]
                f["y"] += math.sin(f["ang"]) * f["spd"]
                if not 40 < f["x"] < self.w - 40:
                    f["ang"] = math.pi - f["ang"]
                    f["x"] = min(max(f["x"], 41), self.w - 41)
                if not 40 < f["y"] < self.h - 40:
                    f["ang"] = -f["ang"]
                    f["y"] = min(max(f["y"], 41), self.h - 41)
            c = (int(f["x"]), int(f["y"]))
            deg = math.degrees(f["ang"])
            cv2.ellipse(frame, c, (22, 9), deg, 0, 360, f["color"], -1)
            tail = (int(f["x"] - math.cos(f["ang"]) * 26), int(f["y"] - math.sin(f["ang"]) * 26))
            cv2.ellipse(frame, tail, (8, 6), deg, 0, 360, f["color"], -1)
        # sleep to keep a steady frame rate
        delay = 1 / self.fps - (time.time() - self.last)
        if delay > 0:
            time.sleep(delay)
        self.last = time.time()
        return True, frame

    def release(self):
        pass


def list_cameras():
    """Camera names in the same order as OpenCV's camera numbers (Windows only)."""
    try:
        from pygrabber.dshow_graph import FilterGraph
        return FilterGraph().get_input_devices()
    except Exception:
        return []


def open_source(src):
    src = str(src)
    if src.lower() == "demo":
        print("[source] Using simulated demo aquarium")
        return DemoSource()
    backend = cv2.CAP_DSHOW if os.name == "nt" else cv2.CAP_ANY
    if src.isdigit():
        cap = cv2.VideoCapture(int(src), backend)
    elif os.path.exists(src):
        cap = cv2.VideoCapture(src)
    else:
        # a camera NAME, e.g. "4K Webcam": find its current number (numbers change when devices are plugged in)
        cams = list_cameras()
        matches = [i for i, name in enumerate(cams) if src.lower() in name.lower()]
        if not matches:
            found = "\n".join(f"   {i}: {n}" for i, n in enumerate(cams)) or "   (none found)"
            raise SystemExit(f"[source] No camera named {src!r} is connected. Cameras found:\n{found}\n"
                             "Check the USB cable, or pass a name/number from this list with --source")
        print(f"[source] Camera {src!r} is number {matches[0]} right now")
        cap = cv2.VideoCapture(matches[0], backend)
    if not cap.isOpened():
        raise SystemExit(f"[source] Could not open video source {src!r}. "
                         "Is another program (Camera app, Zoom, another tracker) using it? "
                         "Run `python tracker.py --list-cameras` to see all cameras")
    print(f"[source] Opened {src!r}")
    return cap


# ======================================================================
# Outputs: CSV, publisher (MQTT/HTTP), MJPEG stream
# ======================================================================
class CsvLogger:
    def __init__(self, folder):
        os.makedirs(folder, exist_ok=True)
        self.path = os.path.join(folder, f"fish_log_{datetime.now():%Y%m%d_%H%M%S}.csv")
        self.file = open(self.path, "w", newline="")
        self.writer = csv.writer(self.file)
        self.writer.writerow(["time", "fish_id", "direction", "x", "y", "speed_px_s"])
        print(f"[csv] Logging to {self.path}")

    def write(self, msg):
        for f in msg["fish"]:
            self.writer.writerow([msg["time"], f["id"], f["direction"], f["x"], f["y"], f["speed"]])
        self.file.flush()

    def close(self):
        self.file.close()


class Publisher:
    def __init__(self, transport):
        self.transport = transport
        self.client = None
        if transport == "mqtt":
            import paho.mqtt.client as mqtt
            self.client = mqtt.Client(mqtt.CallbackAPIVersion.VERSION2)
            self.client.on_connect = lambda c, u, f, rc, p: print(f"[mqtt] Connected to {config.MQTT_BROKER} ({rc})")
            self.client.on_disconnect = lambda c, u, f, rc, p: print(f"[mqtt] Disconnected ({rc})")
            self.client.connect_async(config.MQTT_BROKER, config.MQTT_PORT, keepalive=30)
            self.client.loop_start()
            print(f"[mqtt] Publishing to topic '{config.MQTT_TOPIC}'")
        elif transport == "http":
            print(f"[http] Posting to {config.BACKEND_URL}/api/ingest")

    def send(self, msg):
        body = json.dumps(msg)
        if self.transport == "mqtt":
            self.client.publish(config.MQTT_TOPIC, body, qos=0)
        elif self.transport == "http":
            threading.Thread(target=self._post, args=(body,), daemon=True).start()

    @staticmethod
    def _post(body):
        try:
            req = urllib.request.Request(f"{config.BACKEND_URL}/api/ingest", data=body.encode(),
                                         headers={"Content-Type": "application/json"})
            urllib.request.urlopen(req, timeout=2).close()
        except Exception as e:   # backend not running: keep tracking anyway
            print(f"[http] send failed: {e}")

    def close(self):
        if self.client:
            self.client.loop_stop()
            self.client.disconnect()


class StreamServer:
    """Serves the processed frames as MJPEG at /video and a single JPEG at /snapshot."""

    def __init__(self, port, fps):
        self.jpeg = None
        self.lock = threading.Lock()
        self.interval = 1 / fps
        self.httpd = ThreadingHTTPServer(("0.0.0.0", port), self._handler())
        self.httpd.daemon_threads = True
        threading.Thread(target=self.httpd.serve_forever, daemon=True).start()
        print(f"[stream] Live video at http://localhost:{port}/video")

    def update(self, frame):
        ok, buf = cv2.imencode(".jpg", frame, [cv2.IMWRITE_JPEG_QUALITY, 70])
        if ok:
            with self.lock:
                self.jpeg = buf.tobytes()

    def _handler(self):
        server = self

        class Handler(BaseHTTPRequestHandler):
            def do_GET(self):
                if self.path.startswith("/video"):
                    self.send_response(200)
                    self.send_header("Content-Type", "multipart/x-mixed-replace; boundary=frame")
                    self.send_header("Cache-Control", "no-cache")
                    self.send_header("Access-Control-Allow-Origin", "*")
                    self.end_headers()
                    try:
                        while True:
                            with server.lock:
                                data = server.jpeg
                            if data:
                                self.wfile.write(b"--frame\r\nContent-Type: image/jpeg\r\nContent-Length: "
                                                 + str(len(data)).encode() + b"\r\n\r\n" + data + b"\r\n")
                            time.sleep(server.interval)
                    except (BrokenPipeError, ConnectionResetError, ConnectionAbortedError):
                        pass
                elif self.path.startswith("/snapshot"):
                    with server.lock:
                        data = server.jpeg
                    if not data:
                        self.send_error(503, "No frame yet")
                        return
                    self.send_response(200)
                    self.send_header("Content-Type", "image/jpeg")
                    self.send_header("Access-Control-Allow-Origin", "*")
                    self.end_headers()
                    self.wfile.write(data)
                else:
                    self.send_error(404)

            def log_message(self, *args):
                pass

        return Handler

    def close(self):
        self.httpd.shutdown()


# ======================================================================
# Drawing
# ======================================================================
def draw(frame, tracks, dets, learning):
    for _, _, (x, y, w, h), _ in dets:
        cv2.rectangle(frame, (x, y), (x + w, y + h), (0, 200, 0), 1)
    for t in tracks:
        pts = [(int(p[0]), int(p[1])) for p in t.points]
        for a, b in zip(pts, pts[1:]):
            cv2.line(frame, a, b, (0, 200, 255), 1)
        if len(pts) >= 2 and t.direction != "Stationary":
            cv2.arrowedLine(frame, pts[0], pts[-1], (0, 0, 255), 2, tipLength=0.4)
        x, y = pts[-1]
        label = f"#{t.id} {t.direction} {t.speed:.0f}px/s"
        cv2.putText(frame, label, (x + 10, y - 10), cv2.FONT_HERSHEY_SIMPLEX, 0.45, (0, 0, 0), 3)
        cv2.putText(frame, label, (x + 10, y - 10), cv2.FONT_HERSHEY_SIMPLEX, 0.45, (255, 255, 0), 1)
    status = "Learning background..." if learning else f"Fish: {len(tracks)}"
    cv2.putText(frame, status, (10, 25), cv2.FONT_HERSHEY_SIMPLEX, 0.7, (0, 0, 0), 3)
    cv2.putText(frame, status, (10, 25), cv2.FONT_HERSHEY_SIMPLEX, 0.7, (255, 255, 255), 1)
    cv2.putText(frame, datetime.now().strftime("%H:%M:%S"), (frame.shape[1] - 90, 25),
                cv2.FONT_HERSHEY_SIMPLEX, 0.6, (255, 255, 255), 1)
    if config.ROI:
        x, y, w, h = config.ROI
        cv2.rectangle(frame, (x, y), (x + w, y + h), (255, 0, 0), 1)


# ======================================================================
# Main
# ======================================================================
def main():
    ap = argparse.ArgumentParser(description="Aquarium fish movement tracker")
    ap.add_argument("--source", default=config.CAMERA_SOURCE, help="camera index, video file, or 'demo'")
    ap.add_argument("--transport", default=config.TRANSPORT, choices=["mqtt", "http", "none"])
    ap.add_argument("--headless", action="store_true", help="no windows (e.g. Raspberry Pi without screen)")
    ap.add_argument("--no-stream", action="store_true", help="disable the MJPEG video stream")
    ap.add_argument("--mode", default=config.DETECTION_MODE, choices=["color", "motion", "motion+color"],
                    help="how fish are detected (see config.py)")
    ap.add_argument("--max-fish", type=int, default=config.MAX_FISH, help="keep only the N biggest blobs (0 = no limit)")
    ap.add_argument("--max-seconds", type=float, default=0, help="stop after N seconds (0 = run forever)")
    ap.add_argument("--list-cameras", action="store_true", help="show connected cameras and exit")
    args = ap.parse_args()
    if args.list_cameras:
        for i, name in enumerate(list_cameras()):
            print(f"{i}: {name}")
        return
    config.DETECTION_MODE = args.mode
    config.MAX_FISH = args.max_fish
    print(f"[tracker] Detection mode: {args.mode}, max fish: {args.max_fish or 'no limit'}")

    cap = open_source(args.source)
    tracker = FishTracker()
    logger = CsvLogger(config.LOG_DIR)
    pub = Publisher(args.transport)
    stream = None if (args.no_stream or not config.STREAM_ENABLED) else StreamServer(config.STREAM_PORT, config.STREAM_FPS)

    car_sock = None
    if config.CAR_UDP_ENABLED:
        import socket
        car_sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        print(f"[car] Sending fish movement to udp://127.0.0.1:{config.CAR_UDP_PORT} (car_bridge.py)")
    last_car = 0

    start = last_pub = time.time()
    print("[tracker] Running. Press q in the video window (or Ctrl+C) to stop.")
    try:
        while True:
            ok, frame = cap.read()
            if not ok:
                print("[tracker] End of video / camera disconnected")
                break
            h = int(frame.shape[0] * config.FRAME_WIDTH / frame.shape[1])
            frame = cv2.resize(frame, (config.FRAME_WIDTH, h))
            if tracker.frame_no == 90 and frame.mean() < 5:
                print("[source] WARNING: the camera picture is completely black. This is probably the wrong camera "
                      "(e.g. a phone virtual camera) or the lens is covered. "
                      "Run `python tracker.py --list-cameras` and choose the right one with --source")

            tracks, dets, mask = tracker.update(frame)
            learning = tracker.learning
            draw(frame, tracks, dets, learning)
            if stream:
                stream.update(frame)

            now = time.time()
            if car_sock and now - last_car >= config.CAR_UDP_INTERVAL:
                car_msg = {"t": now, "frame_w": frame.shape[1], "frame_h": frame.shape[0],
                           "fish": [{"id": t.id, "direction": t.direction, "speed": round(t.speed, 1),
                                     "vx": round(t.vx, 1), "vy": round(t.vy, 1),
                                     "x": int(t.pos[0]), "y": int(t.pos[1])}
                                    for t in tracks if t.missed == 0]}
                try:
                    car_sock.sendto(json.dumps(car_msg).encode(), ("127.0.0.1", config.CAR_UDP_PORT))
                except OSError:
                    pass
                last_car = now
            if not learning and now - last_pub >= config.PUBLISH_INTERVAL:
                msg = {
                    "time": datetime.now().isoformat(timespec="seconds"),
                    "frame_w": frame.shape[1],
                    "frame_h": frame.shape[0],
                    "count": len(tracks),
                    "fish": [{"id": t.id, "direction": t.direction,
                              "x": int(t.pos[0]), "y": int(t.pos[1]),
                              "speed": round(t.speed, 1)} for t in tracks],
                }
                logger.write(msg)
                pub.send(msg)
                print(f"[{msg['time']}] {msg['count']} fish: " +
                      ", ".join(f"#{f['id']} {f['direction']}" for f in msg["fish"]))
                last_pub = now

            if not args.headless:
                cv2.imshow("Fish Tracker", frame)
                cv2.imshow("Mask (white = movement)", mask)
                if cv2.waitKey(1) & 0xFF == ord("q"):
                    break
            if args.max_seconds and now - start > args.max_seconds:
                break
    except KeyboardInterrupt:
        pass
    finally:
        cap.release()
        logger.close()
        pub.close()
        if stream:
            stream.close()
        cv2.destroyAllWindows()
        print("[tracker] Stopped")


if __name__ == "__main__":
    main()
