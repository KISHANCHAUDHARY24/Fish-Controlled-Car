"""Dashboard backend settings. Keep MQTT values the same as tracker/config.py."""
import os

MQTT_ENABLED = os.getenv("FISH_MQTT_ENABLED", "1") == "1"
MQTT_BROKER = os.getenv("FISH_MQTT_BROKER", "broker.hivemq.com")
MQTT_PORT = int(os.getenv("FISH_MQTT_PORT", "1883"))
MQTT_TOPIC = os.getenv("FISH_MQTT_TOPIC", "fishtracker-k7q3x9/data")

DB_PATH = os.getenv("FISH_DB_PATH", os.path.join(os.path.dirname(__file__), "fish.db"))

# URL of the tracker's live video (the browser loads this directly)
VIDEO_URL = os.getenv("FISH_VIDEO_URL", "http://localhost:8001/video")

# Alerts
INACTIVITY_SECONDS = int(os.getenv("FISH_INACTIVITY_SECONDS", "600"))   # no fish movement for 10 min
OFFLINE_SECONDS = int(os.getenv("FISH_OFFLINE_SECONDS", "15"))          # no data from tracker
ALERT_CHECK_SECONDS = 5

# Delete readings older than this many days
KEEP_DAYS = 7
