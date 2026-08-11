print("===== CAMERA.PY LOADED =====")
# GeoVision CameraManager (starter version)
from gps import gps_manager
from database import insert_frame
from yolo_model import yolo_detector
import threading,time
from datetime import datetime
from pathlib import Path
import cv2, numpy as np, pyrealsense2 as rs

class CameraManager:
    def __init__(self):
        self.width=640; self.height=480; self.fps_target=30
        self.pipeline=None; self.config=None
        self.camera_connected=False; self.running=False; self.recording=False
        self.capture_thread=None; self.frame_lock=threading.Lock()
        self.latest_frame=None; self.latest_depth=None
        self.frames=0; self.fps=0; self.start_time=None
        self.save_folder=Path("captured_frames"); self.save_folder.mkdir(exist_ok=True)
        self.last_saved=0; self.save_interval=1

    def connect(self):
        print("CONNECT CALLED")

        if self.camera_connected:
            print("Already connected")
            return True

        print("Checking devices...")

        devices = rs.context().query_devices()
        print("Devices found:", len(devices))

        if len(devices) == 0:
            raise RuntimeError("No Intel RealSense device detected.")

        self.pipeline = rs.pipeline()
        print("CameraManager id:", id(self))
        print("Pipeline created:", id(self.pipeline))

        self.config = rs.config()

        self.config.enable_stream(rs.stream.color,640,480,rs.format.bgr8,30)
        self.config.enable_stream(rs.stream.depth,640,480,rs.format.z16,30)

        self.pipeline.start(self.config)

        print("Pipeline started successfully")
        self.camera_connected = True
       
       

        return True

    def start(self):

        print(">>> start() called")

        if self.running:
            print("Already running")
            return

        # Start GPS
        print("Starting GPS...")
        gps_manager.start()
        print("GPS started")

        self.running = True
        self.recording = True
        self.frames = 0
        self.start_time = time.time()

        print("CameraManager id in start:", id(self))
        print("Pipeline in start:", self.pipeline)
        print(
            "Pipeline id in start:",
            id(self.pipeline) if self.pipeline else None
        )

        print("Creating thread...")

        self.capture_thread = threading.Thread(
            target=self._loop,
            daemon=True
        )

        print("Starting thread...")

        self.capture_thread.start()

        print("Thread alive:", self.capture_thread.is_alive())

    def stop(self):

        print(">>> stop() called")

        self.running = False
        self.recording = False

        # Wait for capture thread to exit
        if self.capture_thread and self.capture_thread.is_alive():

            self.capture_thread.join(timeout=3)

            if self.capture_thread.is_alive():
                print("WARNING: Capture thread did not exit within timeout")
            else:
                print("Capture thread stopped successfully")

        self.capture_thread = None

        if self.start_time:
            e = int(time.time() - self.start_time)
            self.last_duration = (
                f"{e//3600:02}:{(e%3600)//60:02}:{e%60:02}"
            )

        self.start_time = None
        self.fps = 0

        print("Streaming stopped")
    def _loop(self):
        print(">>> _loop started")
        print("CameraManager id in loop:", id(self))
        print("Pipeline in loop:", self.pipeline)
        print("Pipeline id in loop:", id(self.pipeline) if self.pipeline else None)

        prev = time.time()

        while self.running:
            try:
                print("Waiting for frames...")

                frames = self.pipeline.wait_for_frames()

                print("Frames received")

                color_frame = frames.get_color_frame()
                depth_frame = frames.get_depth_frame()

                if not color_frame or not depth_frame:
                    print("No color/depth frame")
                    continue

                color = np.asanyarray(color_frame.get_data())
                depth = np.asanyarray(depth_frame.get_data())

                print("Frame OK")

            # Run YOLO
                annotated, detected, count,properties = yolo_detector.detect(color)

                print("=" * 50)
                print(f"YOLO Detected : {detected}")
                print(f"Building Count: {count}")
                for p in properties:
                    print(f"{p['name']} ({p['confidence']})")

                print("=" * 50)

                with self.frame_lock:
                    self.latest_frame = annotated.copy()
                    self.latest_depth = depth.copy()

                self.frames += 1

                now = time.time()

                if now > prev:
                    self.fps = round(1 / (now - prev), 2)

                prev = now

            # Save only once every save_interval seconds
                if now - self.last_saved >= self.save_interval:

                    if detected and count >= 1:

                        print("Entering database save block...")

                        filename = datetime.now().strftime("%Y%m%d_%H%M%S.jpg")
                        image_path = self.save_folder / filename

                        cv2.imwrite(str(image_path), annotated)

                        print(f"🏠 Building detected ({count})")
                        print(f"Image saved: {filename}")
                        gps = gps_manager.get()

                        print("================================")
                        print("CURRENT GPS:", gps)
                        print("================================")

                        if gps["latitude"] is None:
                            print("⚠️ NO GPS FIX - NOT USING DEMO COORDINATES")
                        else:
                            print(
                                f"📍 GPS: "
                                f"{gps['latitude']}, "
                                f"{gps['longitude']} "
                                f"Altitude: {gps['altitude']}"
                            )
                        print("Calling insert_frame()")
                        if properties:
                            best = max(properties, key=lambda x: x["confidence"])

                            insert_frame(
                                str(image_path),
                                gps,
                            
                                best["confidence"]
                            )
                        print("Database updated.")

                    else:
                        print("No building detected.")

                    self.last_saved = now

            except Exception as e:
                print("LOOP ERROR:", repr(e))
                break

        print("Capture thread exited")
    def get_jpeg_frame(self):
        with self.frame_lock:

            if self.latest_frame is None:
                print("latest_frame is None")
                return None

            print("Sending frame")

            ok, buf = cv2.imencode(".jpg", self.latest_frame)

            if not ok:
                print("JPEG encoding failed")
                return None

            return buf.tobytes()
    def get_stats(self):
        dur="00:00:00"
        if self.running and self.start_time:
            e=int(time.time()-self.start_time)
            dur=f"{e//3600:02}:{(e%3600)//60:02}:{e%60:02}"
        return {"camera":self.camera_connected,"recording":self.recording,"fps":self.fps,"frames":self.frames,"duration":dur,"resolution":"640x480"}

    def disconnect(self):

        print(">>> disconnect() called")

        self.stop()

        if self.pipeline is not None:
            try:
                self.pipeline.stop()
                print("Pipeline stopped")
            except Exception as e:
                print("Pipeline stop error:", e)

        self.camera_connected = False

        try:
            gps_manager.stop()
            print("GPS stopped")
        except Exception as e:
            print("GPS stop error:", e)

camera_manager=CameraManager()