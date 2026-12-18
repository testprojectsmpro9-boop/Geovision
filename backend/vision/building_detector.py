"""Building/property detector for the original GeoVision demo."""

from __future__ import annotations

import logging
from dataclasses import dataclass
from typing import List, Optional, Tuple

logger = logging.getLogger(__name__)


@dataclass
class BuildingDetection:
    class_id: int
    class_name: str
    confidence: float
    bbox: Tuple[int, int, int, int]


class BuildingDetector:
    """
    Original GeoVision demo detector.

    Uses the custom segmentation model:
        models/house_segmentation.pt

    Unlike PersonDetector, this does NOT use tracking.
    It identifies buildings/properties directly.
    """

    def __init__(
        self,
        model_path: str = "models/house_segmentation.pt",
        confidence: float = 0.25,
    ) -> None:
        self.model_path = model_path
        self.confidence = confidence

        self._model = None
        self._load_error: Optional[str] = None

    @property
    def loaded(self) -> bool:
        return self._model is not None

    @property
    def load_error(self) -> Optional[str]:
        return self._load_error

    def load(self):
        """Load the YOLO segmentation model lazily."""

        if self._model is not None:
            return self._model

        try:
            from ultralytics import YOLO
        except Exception as exc:
            self._load_error = f"ultralytics unavailable: {exc}"
            logger.warning(self._load_error)
            return None

        try:
            logger.info(
                "Loading building/property model %s",
                self.model_path,
            )

            self._model = YOLO(self.model_path)

            self._load_error = None

            logger.info(
                "Building/property model ready: %s",
                self._model.names,
            )

        except Exception as exc:
            self._load_error = (
                f"failed to load {self.model_path}: {exc}"
            )
            logger.error(self._load_error)
            return None

        return self._model

    def detect(
        self,
        frame,
    ) -> Tuple[object, List[BuildingDetection]]:
        """
        Run building/property segmentation on one BGR frame.

        Returns:
            annotated_frame, detections
        """

        model = self.load()

        if model is None:
            return frame, []

        try:
            results = model.predict(
                source=frame,
                conf=self.confidence,
                verbose=False,
            )

        except Exception as exc:
            logger.error(
                "Building detection failed: %s",
                exc,
            )
            return frame, []

        if not results:
            return frame, []

        result = results[0]

        # YOLO automatically draws segmentation masks,
        # boxes and class labels.
        try:
            annotated = result.plot()
        except Exception:
            annotated = frame

        detections: List[BuildingDetection] = []

        boxes = getattr(result, "boxes", None)

        if boxes is None:
            return annotated, detections

        names = getattr(result, "names", None)

        for box in boxes:
            try:
                class_id = int(box.cls.item())
                confidence = float(box.conf.item())

                x1, y1, x2, y2 = (
                    int(v)
                    for v in box.xyxy[0].tolist()
                )

                if isinstance(names, dict):
                    class_name = names.get(
                        class_id,
                        str(class_id),
                    )
                else:
                    class_name = str(class_id)

            except Exception:
                continue

            detections.append(
                BuildingDetection(
                    class_id=class_id,
                    class_name=class_name,
                    confidence=confidence,
                    bbox=(x1, y1, x2, y2),
                )
            )

        return annotated, detections