import os

# -----------------------------
# Camera
# -----------------------------

CAMERA_WIDTH = 640
CAMERA_HEIGHT = 480
CAMERA_FPS = 30

# -----------------------------
# GPS
# -----------------------------

GPS_PORT = "COM9"
GPS_BAUD = 115200

# -----------------------------
# Saving
# -----------------------------

SAVE_FOLDER = "captured_frames"

os.makedirs(SAVE_FOLDER, exist_ok=True)

SAVE_INTERVAL = 1

# -----------------------------
# API
# -----------------------------

HOST = "0.0.0.0"
PORT = 8000