"""FastAPI routers.

``vision``, ``rfid`` and ``location`` are the upgraded subsystems.
``collectors`` is preserved CRUD. ``legacy`` is quarantined demo-only
proximity matching that nothing new should depend on.
"""

from . import collectors, legacy, location, rfid, vision

__all__ = ["vision", "rfid", "location", "collectors", "legacy"]
