"""GeoVision API.

Picker perception and worker identity for WASTRAQ::

    camera -> YOLO detects every person
           -> BoT-SORT tracks every person
           -> RFID tap identifies a collector
           -> the camera evidence zone identifies which track tapped
           -> only bound tracks become authorised pickers
           -> optional RealSense depth gives relative XYZ
           -> phone/laptop browser gives a coarse location
           -> clean worker observations for WASTRAQ to ingest

Property association is *not* done here. WASTRAQ owns the Property Master,
the surveyed PostGIS geometry and the final matching logic.

Runs with no camera, no RFID reader and no database attached: subsystems
report their state through ``/health`` instead of preventing startup.
"""

from __future__ import annotations

import logging

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles

import config
from routes import collectors, legacy, location, rfid, vision
from services import location_service, pipeline, rfid_service, worker_registry

config.configure_logging()
config.ensure_runtime_dirs()

logger = logging.getLogger("geovision")

app = FastAPI(
    title="GeoVision",
    description=(
        "Picker perception and RFID worker identity for WASTRAQ. "
        "Emits worker observations; does not perform property association."
    ),
    version="2.0.0",
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=config.CORS_ORIGINS,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.mount(
    "/captured_frames",
    StaticFiles(directory=str(config.CAPTURED_FRAMES_DIR)),
    name="captured_frames",
)

app.include_router(vision.router)
app.include_router(rfid.router)
app.include_router(location.router)
app.include_router(collectors.router)
app.include_router(legacy.router)


@app.get("/", tags=["health"])
def home():
    return {
        "status": "GeoVision Backend Running",
        "version": app.version,
        "session_id": worker_registry.session_id,
    }


@app.get("/health", tags=["health"])
def health():
    """Per-subsystem state. Nothing here raises; everything reports."""

    from database import check_connection

    return {
        "camera": pipeline.describe_camera(),
        "detector": {
            "loaded": pipeline.detector.loaded,
            "error": pipeline.detector.load_error,
            "model": config.YOLO_MODEL,
        },
        "identity": {
            "session_id": worker_registry.session_id,
            "bindings": len(worker_registry.bindings()),
            "zone": rfid_service.zone.to_dict(),
            "zone_configured": rfid_service.zone.is_valid(),
        },
        "location": location_service.describe(),
        "database": check_connection(),
        "capabilities": {
            "depth": pipeline.depth_available,
            # Stated explicitly so no consumer assumes these exist.
            "imu": False,
            "gnss_receiver": False,
            "heading": False,
            "face_recognition": False,
        },
    }


@app.on_event("shutdown")
def _shutdown() -> None:
    logger.info("Shutting down; releasing camera")
    pipeline.disconnect()


if __name__ == "__main__":
    import uvicorn

    uvicorn.run(app, host=config.HOST, port=config.PORT)
