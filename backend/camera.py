print("===== CAMERA.PY LOADED =====")

from gps import gps_manager
from yolo_model import yolo_detector

import threading
import time
from datetime import datetime
import cv2
import numpy as np
import pyrealsense2 as rs


class CameraManager:

    def __init__(self):

        self.width = 640
        self.height = 480
        self.fps_target = 30

        self.pipeline = None
        self.config = None

        self.camera_connected = False
        self.running = False
        self.recording = False

        self.capture_thread = None
        self.frame_lock = threading.Lock()

        self.latest_frame = None
        self.latest_depth = None

        self.frames = 0
        self.fps = 0
        self.start_time = None

        # Current tracked people
        self.people = []

    # --------------------------------------------------
    # CONNECT CAMERA
    # --------------------------------------------------

    def connect(self):

        print("CONNECT CALLED")

        if self.camera_connected:
            print("Already connected")
            return True

        print("Checking devices...")

        devices = rs.context().query_devices()

        print("Devices found:", len(devices))

        if len(devices) == 0:
            raise RuntimeError(
                "No Intel RealSense device detected."
            )

        self.pipeline = rs.pipeline()

        self.config = rs.config()

        self.config.enable_stream(
            rs.stream.color,
            self.width,
            self.height,
            rs.format.bgr8,
            self.fps_target
        )

        self.config.enable_stream(
            rs.stream.depth,
            self.width,
            self.height,
            rs.format.z16,
            self.fps_target
        )

        self.pipeline.start(self.config)

        print("Pipeline started successfully")

        self.camera_connected = True

        return True

    # --------------------------------------------------
    # START
    # --------------------------------------------------

    def start(self):

        print(">>> start() called")

        if self.running:
            print("Already running")
            return

        print("Starting GPS...")

        gps_manager.start()

        print("GPS started")

        self.running = True
        self.recording = True

        self.frames = 0
        self.start_time = time.time()

        self.capture_thread = threading.Thread(
            target=self._loop,
            daemon=True
        )

        self.capture_thread.start()

        print("Camera thread started")

    # --------------------------------------------------
    # STOP
    # --------------------------------------------------

    def stop(self):

        print(">>> stop() called")

        self.running = False
        self.recording = False

        if (
            self.capture_thread
            and self.capture_thread.is_alive()
        ):

            self.capture_thread.join(timeout=3)

        self.capture_thread = None

        self.start_time = None
        self.fps = 0

        print("Streaming stopped")

    # --------------------------------------------------
    # MAIN CAMERA LOOP
    # --------------------------------------------------

    def _loop(self):

        print(">>> _loop started")

        prev = time.time()

        while self.running:

            try:

                # --------------------------------------
                # GET REALSENSE FRAME
                # --------------------------------------

                frames = self.pipeline.wait_for_frames()

                color_frame = frames.get_color_frame()
                depth_frame = frames.get_depth_frame()

                if not color_frame or not depth_frame:
                    continue

                color = np.asanyarray(
                    color_frame.get_data()
                )

                depth = np.asanyarray(
                    depth_frame.get_data()
                )

                # --------------------------------------
                # PERSON DETECTION + TRACKING
                # --------------------------------------

                annotated, people = yolo_detector.detect(
                    color
                )

                self.people = people

                # --------------------------------------
                # PRINT TRACKING INFORMATION
                # --------------------------------------

                print("=" * 50)

                print(
                    f"People detected: {len(people)}"
                )

                for person in people:

                    print(
                        f"ID: {person['id']} | "
                        f"Confidence: {person['confidence']} | "
                        f"BBox: {person['bbox']}"
                    )

                print("=" * 50)

                # --------------------------------------
                # STORE LATEST FRAME
                # --------------------------------------

                with self.frame_lock:

                    self.latest_frame = annotated.copy()

                    self.latest_depth = depth.copy()

                self.frames += 1

                # --------------------------------------
                # FPS
                # --------------------------------------

                now = time.time()

                if now > prev:

                    self.fps = round(
                        1 / (now - prev),
                        2
                    )

                prev = now

            except Exception as e:

                print(
                    "LOOP ERROR:",
                    repr(e)
                )

                break

        print("Capture thread exited")

    # --------------------------------------------------
    # JPEG FRAME FOR STREAMING
    # --------------------------------------------------

    def get_jpeg_frame(self):

        with self.frame_lock:

            if self.latest_frame is None:

                return None

            ok, buf = cv2.imencode(
                ".jpg",
                self.latest_frame
            )

            if not ok:

                return None

            return buf.tobytes()

    # --------------------------------------------------
    # GET TRACKED PEOPLE
    # --------------------------------------------------

    def get_people(self):

        return self.people

    # --------------------------------------------------
    # CAMERA STATS
    # --------------------------------------------------

    def get_stats(self):

        duration = "00:00:00"

        if self.running and self.start_time:

            elapsed = int(
                time.time() - self.start_time
            )

            duration = (
                f"{elapsed // 3600:02}:"
                f"{(elapsed % 3600) // 60:02}:"
                f"{elapsed % 60:02}"
            )

        return {

            "camera": self.camera_connected,

            "recording": self.recording,

            "fps": self.fps,

            "frames": self.frames,

            "duration": duration,

            "resolution":
                f"{self.width}x{self.height}",

            "people":
                len(self.people)
        }

    # --------------------------------------------------
    # DISCONNECT
    # --------------------------------------------------

    def disconnect(self):

        print(">>> disconnect() called")

        self.stop()

        if self.pipeline is not None:

            try:

                self.pipeline.stop()

                print(
                    "Pipeline stopped"
                )

            except Exception as e:

                print(
                    "Pipeline stop error:",
                    e
                )

        self.camera_connected = False

        try:

            gps_manager.stop()

            print("GPS stopped")

        except Exception as e:

            print(
                "GPS stop error:",
                e
            )


camera_manager = CameraManager()