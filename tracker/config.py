"""
Fish tracker settings. Change these to tune detection for your tank.
Every value can also be overridden from the command line (see `python tracker.py --help`).
"""
import os

# ---------------- Camera / video source ----------------
# "4K Webcam" = camera NAME (best: camera numbers change when a phone or other camera is connected)
# 0, 1, 2  = camera number
# "demo"   = built-in simulated aquarium (no camera needed, good for testing)
# "C:/videos/tank.mp4" = a recorded video file
# See the names with:  python tracker.py --list-cameras
CAMERA_SOURCE = os.getenv("FISH_SOURCE", "4K Webcam")    # the USB camera above the aquarium
FRAME_WIDTH = 640               # frames are resized to this width (smaller = faster)

# ---------------- Detection ----------------
# How fish are found:
#   "color"        = pixels with the fish's colour (ignores shadows, also finds a fish that is standing still)
#   "motion"       = anything that moves (works for any fish colour, but also picks up shadows)
#   "motion+color" = moving AND fish-coloured
DETECTION_MODE = os.getenv("FISH_DETECTION_MODE", "color")

# Fish colour range in HSV (OpenCV: H 0-179, S 0-255, V 0-255). Default = orange/goldfish.
# Run `python calibrate_color.py` and click on your fish to measure and save these.
FISH_HSV_LOWER = (5, 90, 90)
FISH_HSV_UPPER = (28, 255, 255)

# Keep only the N biggest blobs (removes reflections in the glass). 0 = no limit.
MAX_FISH = 1

MIN_AREA = 300                 # ignore blobs smaller than this (noise, bubbles)
MAX_AREA = 20000                # ignore huge blobs (hand in tank, light change)
BG_HISTORY = 500                # frames the background model remembers
BG_VAR_THRESHOLD = 40           # higher = less sensitive to small changes
LEARNING_FRAMES = 60            # frames to learn the background before tracking

# Optional region of interest (only look inside the tank): (x, y, w, h) in resized pixels, or None
ROI = (130, 55, 400, 325)

# ---------------- Tracking ----------------
MAX_MATCH_DIST = 80             # max pixels a fish can move between two frames
HISTORY = 10                    # frames used to compute direction & speed
MIN_SPEED = 20                  # pixels per second; slower than this = "Stationary"
MAX_MISSED = 10                 # forget a fish after this many frames without seeing it
MIN_TRACK_FRAMES = 3            # a fish must be seen this many frames before it is reported

# ---------------- Output ----------------
PUBLISH_INTERVAL = 1.0          # seconds between data messages
LOG_DIR = os.path.join(os.path.dirname(__file__), "logs")   # CSV logs go here

# Transport for sending data to the dashboard backend:
#   "mqtt" = via an MQTT broker (IoT way; works when tracker runs on a Raspberry Pi)
#   "http" = POST directly to the backend (simple, same network)
#   "none" = only CSV + screen
TRANSPORT = os.getenv("FISH_TRANSPORT", "mqtt")

MQTT_BROKER = os.getenv("FISH_MQTT_BROKER", "broker.hivemq.com")
MQTT_PORT = int(os.getenv("FISH_MQTT_PORT", "1883"))
# Must be the SAME topic as in backend/config.py. Keep it unique: public brokers are shared.
MQTT_TOPIC = os.getenv("FISH_MQTT_TOPIC", "fishtracker-k7q3x9/data")

BACKEND_URL = os.getenv("FISH_BACKEND_URL", "http://localhost:8000")   # used when TRANSPORT = "http"

# ---------------- Car control (fish-driven omni car) ----------------
# The tracker sends the fish movement 10x per second to car/car_bridge.py on this laptop (UDP, no internet needed)
CAR_UDP_ENABLED = True
CAR_UDP_PORT = 5005
CAR_UDP_INTERVAL = 0.1          # seconds

# ---------------- Live video stream ----------------
STREAM_ENABLED = True
STREAM_PORT = int(os.getenv("FISH_STREAM_PORT", "8001"))   # open http://localhost:8001/video
STREAM_FPS = 15
