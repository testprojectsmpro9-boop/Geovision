import time
from fastapi.responses import StreamingResponse
from camera import camera_manager


class VideoStreamer:
    """
    MJPEG Video Stream Generator
    Uses the latest frame from CameraManager.
    """

    def __init__(self):
        self.boundary = "frame"

    def generate(self):
        """
        MJPEG generator.
        Stops automatically when camera_manager.running becomes False.
        """

        print(">>> Video stream generator started")

        try:
            while camera_manager.running:

                frame = camera_manager.get_jpeg_frame()

                if frame is None:
                    time.sleep(0.03)
                    continue

                yield (
                    b"--frame\r\n"
                    b"Content-Type: image/jpeg\r\n\r\n"
                    + frame +
                    b"\r\n"
                )

        except GeneratorExit:
            print(">>> Video stream client disconnected")

        except Exception as e:
            print("STREAM ERROR:", repr(e))

        finally:
            print(">>> Video stream generator exited")

    def response(self):
        return StreamingResponse(
            self.generate(),
            media_type="multipart/x-mixed-replace; boundary=frame"
        )


video_stream = VideoStreamer()