"""Settings for car_bridge.py (laptop side of the fish-controlled car)."""

# Serial port of the Arduino Mega. None = find it automatically (e.g. "COM7" to force one)
SERIAL_PORT = None
SERIAL_BAUD = 115200

# Fish data from tracker.py (must match CAR_UDP_PORT in tracker/config.py)
UDP_PORT = 5005

# How the fish moves the car:
#   "direction" = car drives in the fish's direction (8 directions) at CAR_SPEED
#   "follow"    = car speed is proportional to fish speed (smoother, more natural)
FISH_MODE = "follow"
CAR_SPEED = 100             # mm/s: speed in "direction" mode, and maximum speed in "follow" mode
FOLLOW_GAIN = 1.5           # "follow" mode: car mm/s per fish pixel/s
MIN_FISH_SPEED = 20         # fish slower than this (pixels/s) = car stops

# Camera orientation compared to the car.
# 0 = top of the camera picture is the FRONT of the car. Use 90 / 180 / 270 if the camera is turned.
CAMERA_ROTATION_DEG = 0
CAMERA_MIRROR = False       # True if left/right are swapped

SMOOTHING = 0.3             # 0..1 per update: lower = smoother but slower reaction
FISH_LOST_STOP_S = 1.0      # stop the car if no fish is seen for this long
SEND_INTERVAL = 0.1         # seconds between commands to the Arduino

# Keyboard (manual) mode speeds
MANUAL_SPEED = 100          # mm/s
MANUAL_TURN = 30            # deg/s
