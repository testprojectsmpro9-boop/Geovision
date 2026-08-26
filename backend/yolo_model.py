from ultralytics import YOLO
import cv2
import time
from pathlib import Path


# ==========================================
# PERSON CROP COLLECTION
# ==========================================

CROP_DIR = Path(__file__).parent / "person_crops"
CROP_DIR.mkdir(exist_ok=True)

# Stores the last time each tracked ID was saved
last_saved = {}
crop_counts = {}

# Save one crop per tracked ID every 1 second
CROP_INTERVAL = 1.0

# Don't save low-confidence detections
MIN_CONFIDENCE = 0.60


MAX_CROPS_PER_ID = 50
# ==========================================
# GARBAGE COLLECTOR TARGET
# ==========================================

TARGET_ID = None
TARGET_MISSING_FRAMES = 0
MAX_MISSING_FRAMES = 30
# ==========================================
# LOAD YOLO MODEL
# ==========================================

print("Loading person detection model...")

model = YOLO("yolo11n.pt")

print("Person detection model loaded successfully.")
print("Model classes:", model.names)


# ==========================================
# YOLO DETECTOR
# ==========================================

class YOLODetector:

    def __init__(self):
        self.model = model

        # Garbage collector tracking
        self.target_id = None

        # Number of consecutive frames where target is missing
        self.target_missing_frames = 0

        # Maximum frames target can disappear before losing target
        self.max_missing_frames = 30
    def set_target(self, track_id):
        global TARGET_ID
        global TARGET_MISSING_FRAMES

        TARGET_ID = int(track_id)
        TA

        print(
            f"🎯 Garbage Collector selected: ID {TARGET_ID}"
        )
    def detect(self, frame):

        # ======================================
        # PERSON DETECTION + BOT-SORT TRACKING
        # ======================================

        results = self.model.track(
            source=frame,
            persist=True,
            tracker="botsort.yaml",
            classes=[0],          # COCO class 0 = person
            conf=0.40,
            verbose=False
        )

        result = results[0]

        # ======================================
        # DRAW DETECTIONS
        # ======================================

        annotated = result.plot()

        people = []
        target_person = None

        # ======================================
        # PROCESS PEOPLE
        # ======================================

        if result.boxes is not None:

            for box in result.boxes:

                confidence = float(
                    box.conf.item()
                )

                class_id = int(
                    box.cls.item()
                )

                # ----------------------------------
                # GET TRACK ID
                # ----------------------------------

                track_id = None

                if box.id is not None:

                    track_id = int(
                        box.id.item()
                    )

                # ----------------------------------
                # GET BOUNDING BOX
                # ----------------------------------

                x1, y1, x2, y2 = map(
                    int,
                    box.xyxy[0].tolist()
                )
                # ==================================
                # CHECK GARBAGE COLLECTOR
                # ==================================

                # ======================================
# GARBAGE COLLECTOR TRACKING
# ======================================

# Automatically select the first detected person
# as the garbage collector
                if self.target_id is None and track_id is not None:

                    if self.target_id is None and track_id is not None:
                        self.target_id = track_id

                    print(
                        f"🎯 Garbage collector selected: ID {self.target_id}"
                    )


                # Check whether this person is the garbage collector
                is_target = (
                    self.target_id is not None
                    and track_id == self.target_id
                )

                # ----------------------------------
                # STORE PERSON INFORMATION
                # ----------------------------------

                people.append({
                    "id": track_id,
                    "name": "garbage_collector" if is_target else "person",
                    "confidence": round(
                        confidence,
                        2
                    ),
                    "bbox": [
                        x1,
                        y1,
                        x2,
                        y2
                    ],
                    "is_target": is_target
              })

                # ==================================
                # SAVE PERSON CROP
                # ==================================

                if (
                    track_id is not None
                    and confidence >= MIN_CONFIDENCE
                    and crop_counts.get(track_id, 0) < MAX_CROPS_PER_ID
                ):

                    now = time.time()

                    previous_time = last_saved.get(
                        track_id,
                        0
                    )

                    # Save only once per interval
                    if (
                        now - previous_time
                        >= CROP_INTERVAL
                    ):

                        # --------------------------
                        # KEEP BOX INSIDE FRAME
                        # --------------------------

                        h, w = frame.shape[:2]

                        crop_x1 = max(
                            0,
                            x1
                        )

                        crop_y1 = max(
                            0,
                            y1
                        )

                        crop_x2 = min(
                            w,
                            x2
                        )

                        crop_y2 = min(
                            h,
                            y2
                        )

                        # --------------------------
                        # CROP ORIGINAL IMAGE
                        # --------------------------

                        person_crop = frame[
                            crop_y1:crop_y2,
                            crop_x1:crop_x2
                        ]

                        # --------------------------
                        # VALIDATE CROP
                        # --------------------------

                        if (
                            person_crop.size > 0
                            and person_crop.shape[0] >= 80
                            and person_crop.shape[1] >= 40
                        ):

                            filename = (
                                f"id_{track_id}_"
                                f"{int(now * 1000)}.jpg"
                            )

                            filepath = (
                                CROP_DIR / filename
                            )

                            # ----------------------
                            # SAVE IMAGE
                            # ----------------------

                            success = cv2.imwrite(
                                str(filepath),
                                person_crop
                            )

                            if success:

                                last_saved[
                                    track_id
                                ] = now
                                crop_counts[track_id] = (
                                    crop_counts.get(track_id, 0) + 1
                                )
                                print(
                                    "📸 Saved person crop: "
                                    f"ID {track_id} → "
                                    f"{filename}"
                                )

                            else:

                                print(
                                    "❌ Failed to save crop: "
                                    f"ID {track_id}"
                                )
            # ==========================================
# TARGET MISSING HANDLING
# ==========================================

            # ======================================
# CHECK IF TARGET IS STILL VISIBLE
# ======================================

        if self.target_id is not None:

            target_visible = any(
                person["id"] == self.target_id
                for person in people
            )

            if target_visible:

                self.target_missing_frames = 0

            else:

                self.target_missing_frames += 1

                print(
                    f"⚠️ Target ID {self.target_id} missing "
                    f"({self.target_missing_frames}/"
                    f"{self.max_missing_frames})"
                )

                # Forget target after too many missing frames
                if (
                    self.target_missing_frames
                    >= self.max_missing_frames
                ):

                    print(
                        f"❌ Lost garbage collector ID "
                        f"{self.target_id}"
                    )

                    self.target_id = None
                    self.target_missing_frames = 0
        # ======================================
        # RETURN RESULTS
        # ======================================

        return annotated, people


# ==========================================
# GLOBAL DETECTOR
# ==========================================

yolo_detector = YOLODetector()