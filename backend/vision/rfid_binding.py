"""RFID tap -> camera track attribution.

This is the subsystem that establishes *worker identity*. The rule it exists
to enforce:

    A person is never a garbage worker because they were detected first.
    RFID says *who*. The camera evidence zone says *which track*.

The physical RFID reader occupies a known rectangle of the camera image (the
"evidence zone"). Whoever taps the reader must be standing in that rectangle,
so a tap at time T can be attributed to the track that most strongly occupied
the zone around T.

When the evidence does not single out one person the answer is AMBIGUOUS and
nothing is bound. Guessing here would silently mislabel a pedestrian as an
authorised picker, which is the exact failure this module replaces.

Imports stdlib only -- no numpy, no OpenCV -- so the logic is testable with
no hardware and no vision stack.
"""

from __future__ import annotations

import logging
from dataclasses import dataclass
from typing import Callable, Dict, List, Optional, Sequence

from .types import (
    BBox,
    BindingResolution,
    BindingStatus,
    TrackCandidate,
    TrackSnapshot,
)

logger = logging.getLogger(__name__)


# ---------------------------------------------------------------------------
# Evidence zone
# ---------------------------------------------------------------------------


@dataclass(frozen=True)
class RFIDEvidenceZone:
    """Rectangle in image coordinates covering the physical RFID reader.

    Coordinates come from configuration, never from detection code, so the
    installation can be re-surveyed without touching the pipeline.
    """

    x1: int
    y1: int
    x2: int
    y2: int

    @classmethod
    def from_tuple(cls, values: Sequence[int]) -> "RFIDEvidenceZone":
        x1, y1, x2, y2 = values
        return cls(
            x1=int(min(x1, x2)),
            y1=int(min(y1, y2)),
            x2=int(max(x1, x2)),
            y2=int(max(y1, y2)),
        )

    @property
    def area(self) -> int:
        return max(0, self.x2 - self.x1) * max(0, self.y2 - self.y1)

    def is_valid(self) -> bool:
        return self.area > 0

    def overlap_ratio(self, bbox: BBox) -> float:
        """Fraction of ``bbox`` that falls inside the zone (0.0 .. 1.0).

        Normalised by the *person's* area rather than the zone's: a person
        standing squarely at the reader is fully inside the zone even if they
        are small in frame, which is the property we actually want.
        """

        bx1, by1, bx2, by2 = bbox
        box_area = max(0, bx2 - bx1) * max(0, by2 - by1)
        if box_area <= 0:
            return 0.0

        inter_w = max(0, min(bx2, self.x2) - max(bx1, self.x1))
        inter_h = max(0, min(by2, self.y2) - max(by1, self.y1))
        return (inter_w * inter_h) / float(box_area)

    def to_dict(self) -> dict:
        return {"x1": self.x1, "y1": self.y1, "x2": self.x2, "y2": self.y2}


# ---------------------------------------------------------------------------
# Candidate scoring
# ---------------------------------------------------------------------------


def collect_candidates(
    zone: RFIDEvidenceZone,
    snapshots: Sequence[TrackSnapshot],
    min_overlap: float,
) -> List[TrackCandidate]:
    """Rank tracks by their strongest occupation of the zone in the window.

    A track is scored by its *best* frame in the window rather than its mean:
    a tap is an instant, and a worker who steps in, taps and steps out should
    not be penalised for the frames either side.
    """

    best: Dict[int, TrackCandidate] = {}

    for snapshot in snapshots:
        for detection in snapshot.detections:
            if detection.track_id is None:
                continue
            overlap = zone.overlap_ratio(detection.bbox)
            previous = best.get(detection.track_id)
            if previous is None or overlap > previous.overlap:
                best[detection.track_id] = TrackCandidate(
                    track_id=detection.track_id,
                    overlap=overlap,
                    bbox=detection.bbox,
                )

    candidates = [c for c in best.values() if c.overlap >= min_overlap]
    candidates.sort(key=lambda c: (-c.overlap, c.track_id))
    return candidates


def _confidence(best: float, runner_up: float) -> float:
    """Blend how *well* the winner occupied the zone with how *clearly* it won.

    Both halves matter. High coverage with a close rival is not confident;
    a lone candidate barely clipping the zone is not confident either.
    """

    if best <= 0:
        return 0.0
    coverage = min(1.0, best)
    separation = (best - runner_up) / best
    separation = max(0.0, min(1.0, separation))
    return round(min(0.99, 0.5 * coverage + 0.5 * separation), 3)


def resolve_tap(
    zone: RFIDEvidenceZone,
    snapshots: Sequence[TrackSnapshot],
    min_overlap: float,
    ambiguity_margin: float,
) -> BindingResolution:
    """Decide which track, if any, produced an RFID tap.

    Returns a resolution whose ``status`` is one of
    ``BOUND`` / ``AMBIGUOUS`` / ``NO_TRACK_IN_READER_ZONE`` / ``NO_TRACK_DATA``.
    It never picks a winner on weak evidence.
    """

    if not zone.is_valid():
        return BindingResolution(
            status=BindingStatus.NO_TRACK_DATA,
            reason="RFID evidence zone is not configured (zero area).",
        )

    if not snapshots:
        return BindingResolution(
            status=BindingStatus.NO_TRACK_DATA,
            reason="No tracking frames recorded around the tap timestamp.",
        )

    candidates = collect_candidates(zone, snapshots, min_overlap)

    if not candidates:
        return BindingResolution(
            status=BindingStatus.NO_TRACK_IN_READER_ZONE,
            reason=(
                "No tracked person occupied at least "
                f"{min_overlap:.0%} of the reader zone."
            ),
        )

    if len(candidates) == 1:
        winner = candidates[0]
        return BindingResolution(
            status=BindingStatus.BOUND,
            track_id=winner.track_id,
            confidence=_confidence(winner.overlap, 0.0),
            candidates=candidates,
        )

    winner, runner_up = candidates[0], candidates[1]
    if (winner.overlap - runner_up.overlap) < ambiguity_margin:
        return BindingResolution(
            status=BindingStatus.AMBIGUOUS,
            candidates=candidates,
            reason=(
                f"Tracks {winner.track_id} and {runner_up.track_id} both occupy "
                f"the reader zone ({winner.overlap:.2f} vs "
                f"{runner_up.overlap:.2f}); separation is below the "
                f"{ambiguity_margin:.2f} margin."
            ),
        )

    return BindingResolution(
        status=BindingStatus.BOUND,
        track_id=winner.track_id,
        confidence=_confidence(winner.overlap, runner_up.overlap),
        candidates=candidates,
    )


# ---------------------------------------------------------------------------
# Service
# ---------------------------------------------------------------------------

#: Maps an RFID tag to a collector id, or ``None`` if the tag is unknown.
#: Injected so this module never imports the database layer.
CollectorLookup = Callable[[str], Optional[str]]


class RFIDBindingService:
    """Wires RFID identity, camera evidence and the worker registry together."""

    def __init__(
        self,
        zone: RFIDEvidenceZone,
        history,
        registry,
        collector_lookup: CollectorLookup,
        match_window_s: float,
        min_overlap: float,
        ambiguity_margin: float,
    ) -> None:
        self.zone = zone
        self.history = history
        self.registry = registry
        self.collector_lookup = collector_lookup
        self.match_window_s = match_window_s
        self.min_overlap = min_overlap
        self.ambiguity_margin = ambiguity_margin

    def handle_tap(self, rfid_id: str, timestamp: float) -> dict:
        """Process one RFID tap. Returns the API-shaped binding result."""

        rfid_id = (rfid_id or "").strip()
        if not rfid_id:
            return {
                "status": BindingStatus.UNKNOWN_RFID,
                "rfid_id": rfid_id,
                "collector_id": None,
                "track_id": None,
                "reason": "Empty RFID id.",
            }

        # 1. RFID -> collector. Identity first; an unknown tag is never bound.
        collector_id = self.collector_lookup(rfid_id)
        if not collector_id:
            logger.info("RFID tap from unknown tag %s rejected", rfid_id)
            return {
                "status": BindingStatus.UNKNOWN_RFID,
                "rfid_id": rfid_id,
                "collector_id": None,
                "track_id": None,
                "reason": "RFID tag is not assigned to any collector.",
            }

        # 2. Camera evidence around the tap instant.
        snapshots = self.history.window(timestamp, self.match_window_s)
        resolution = resolve_tap(
            zone=self.zone,
            snapshots=snapshots,
            min_overlap=self.min_overlap,
            ambiguity_margin=self.ambiguity_margin,
        )

        payload = resolution.to_dict()
        payload["rfid_id"] = rfid_id
        payload["collector_id"] = collector_id
        payload["event_timestamp"] = timestamp
        payload["frames_considered"] = len(snapshots)
        payload["zone"] = self.zone.to_dict()

        if resolution.status != BindingStatus.BOUND:
            logger.info(
                "RFID tap %s (%s) unresolved: %s",
                rfid_id,
                collector_id,
                resolution.status,
            )
            payload["collector_id"] = collector_id
            payload["track_id"] = None
            return payload

        # 3. Bind. Only reached when the evidence is unambiguous.
        binding = self.registry.bind(
            collector_id=collector_id,
            rfid_id=rfid_id,
            track_id=resolution.track_id,
            confidence=resolution.confidence,
            event_timestamp=timestamp,
        )
        payload["session_id"] = binding.session_id
        payload["bound_at"] = binding.bound_at
        logger.info(
            "Bound collector %s to track %s (confidence %.2f)",
            collector_id,
            resolution.track_id,
            resolution.confidence,
        )
        return payload
