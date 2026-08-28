"""Rolling camera evidence.

GeoVision keeps a short window of recent annotated frames in memory. When
something worth keeping happens -- an RFID tap that resolved to a track, or
an explicit request -- the window around that instant is written to a file
and its *path* is announced to WASTRAQ.

The bytes never leave this machine on their own. Continuously streaming video
to WASTRAQ over site wifi is the fastest available way to destabilise the
capture loop, so WASTRAQ receives a reference and fetches the clip only if a
human actually reviews the claim.
"""

from .buffer import ClipRequest, RollingClipBuffer

__all__ = ["RollingClipBuffer", "ClipRequest"]
