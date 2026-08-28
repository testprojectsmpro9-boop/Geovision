"""FastAPI routers.

``vision``, ``rfid``, ``location`` and ``integration`` are the upgraded
subsystems. ``collectors`` is preserved CRUD. ``legacy`` is quarantined
demo-only proximity matching that nothing new should depend on -- and that is
never included in a WASTRAQ event.
"""

from . import collectors, integration, legacy, location, rfid, vision

__all__ = [
    "vision",
    "rfid",
    "location",
    "integration",
    "collectors",
    "legacy",
]
