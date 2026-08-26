"""Request bodies for the upgraded endpoints.

The preserved collector / RFID CRUD endpoints keep their original
query-parameter signatures because the existing dashboard calls them that
way; only the new subsystems take JSON.
"""

from __future__ import annotations

from typing import Optional, Union

from pydantic import BaseModel, Field


class RFIDEventIn(BaseModel):
    """One RFID tap, as reported by the reader bridge."""

    rfid_id: str = Field(..., min_length=1, description="Tag UID as read")
    timestamp: Optional[Union[str, float]] = Field(
        default=None,
        description=(
            "When the tap happened: ISO-8601, epoch seconds or epoch "
            "milliseconds. Defaults to now."
        ),
    )


class LocationIn(BaseModel):
    """A position pushed from a phone or laptop browser."""

    latitude: float
    longitude: float
    accuracy_m: Optional[float] = None
    timestamp: Optional[Union[str, float]] = None
    source: str = Field(default="PHONE", description="PHONE or LAPTOP")
