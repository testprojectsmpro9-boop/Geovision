from ultralytics import YOLO
import cv2
from pathlib import Path

print("Loading YOLO model...")

MODEL_PATH = Path(__file__).parent / "weights" / "best.pt"

model = YOLO(str(MODEL_PATH))


print("Model classes:", model.names)
print("YOLO model loaded successfully.")


class YOLODetector:

    def __init__(self):
        self.model = model

    def detect(self, frame):

        results = self.model.predict(
            source=frame,
            conf=0.10,
            verbose=False
        )

        result = results[0]

        annotated = result.plot()

        count = len(result.boxes)

        detected = count > 0

        detected_properties = []

        for box in result.boxes:
            cls = int(box.cls.item())
            conf = float(box.conf.item())

            detected_properties.append({
                "name": self.model.names[cls],
                "confidence": round(conf, 2)
            })

        return annotated, detected, count, detected_properties


yolo_detector = YOLODetector()