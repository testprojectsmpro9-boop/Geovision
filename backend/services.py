"""Application singletons, wired in one place.

Routers import from here rather than constructing their own instances, and
nothing here imports a router, so the dependency graph stays acyclic.
"""

from __future__ import annotations

import config
from database import collector_for_rfid
from location import LocationService, MockLocationProvider
from vision import RFIDBindingService, RFIDEvidenceZone, TrackHistory, WorkerRegistry
from vision.pipeline import VisionPipeline

# --- identity -------------------------------------------------------------

worker_registry = WorkerRegistry(
    grace_s=config.BINDING_GRACE_S,
    max_age_s=config.BINDING_MAX_AGE_S,
)

track_history = TrackHistory(maxlen=300)

rfid_zone = RFIDEvidenceZone.from_tuple(config.RFID_ZONE)

rfid_service = RFIDBindingService(
    zone=rfid_zone,
    history=track_history,
    registry=worker_registry,
    # Injected: the vision layer never imports the database.
    collector_lookup=collector_for_rfid,
    match_window_s=config.RFID_MATCH_WINDOW_S,
    min_overlap=config.RFID_MIN_OVERLAP,
    ambiguity_margin=config.RFID_AMBIGUITY_MARGIN,
)

# --- location -------------------------------------------------------------

location_service = LocationService(
    preferred=config.LOCATION_PROVIDER,
    max_age_s=config.LOCATION_MAX_AGE_S,
    max_accuracy_m=config.LOCATION_MAX_ACCURACY_M,
    mock_provider=MockLocationProvider(
        latitude=config.MOCK_LOCATION_LAT,
        longitude=config.MOCK_LOCATION_LON,
        accuracy_m=config.MOCK_LOCATION_ACCURACY_M,
    ),
)

# --- vision ---------------------------------------------------------------

pipeline = VisionPipeline(
    settings=config,
    registry=worker_registry,
    history=track_history,
    location_service=location_service,
)
