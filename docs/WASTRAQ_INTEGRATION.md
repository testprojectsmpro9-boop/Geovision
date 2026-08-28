# GeoVision → WASTRAQ integration

GeoVision is the **edge / perception** service. WASTRAQ is the **system of
record**. This document is the contract between them.

---

## 1. The architecture boundary

One rule decides where every piece of logic belongs:

> GeoVision reports **what the camera saw**.
> WASTRAQ decides **which house that means**.

GeoVision cannot see a service zone. It has a camera, a depth sensor, a
tracker, an RFID tap and a coarse browser location. Turning that into "the
waste at PROP-003 was not segregated" needs surveyed PostGIS geometry,
entrances, frontages and an ambiguity policy — none of which live here.

### What GeoVision owns

| | |
|---|---|
| RealSense colour + depth acquisition | `backend/vision/camera.py` |
| YOLO person detection, BoT-SORT track ids | `backend/vision/detector.py` |
| Per-track depth and camera-relative XYZ | `backend/vision/depth_position.py` |
| Absolute UTC timestamps on every observation | `backend/vision/pipeline.py` |
| RFID tap → which camera track tapped | `backend/vision/rfid_binding.py` |
| Live `collector_id ↔ track_id` bindings | `backend/vision/worker_registry.py` |
| Coarse location (phone/laptop browser) | `backend/location/` |
| Rolling evidence clips (local files) | `backend/evidence/buffer.py` |
| Rate-limited, retrying outbound events | `backend/integration/` |

### What WASTRAQ owns

Property Master · PostGIS service zones, entrances, frontages · world
trajectory interpretation · collection episode detection · candidate
property generation · the property matcher · confidence and ambiguity
policy · final property association · non-segregation claim state ·
evidence review and dashboards.

### What GeoVision must never send

No event contains `property_id`, `property_name`, `service_zone_id`,
`segregation_status`, `collection_event_id` or any sibling. This is not left
to discipline: `integration/events.py` defines `PROPERTY_FIELDS` and every
builder runs `reject_property_fields()`, which strips and logs an error if
one ever appears. A test asserts it for all five event types.

GeoVision still contains a legacy 50 m nearest-GPS property matcher
(`backend/legacy_property_match.py`, `routes/legacy.py`). It is **demo-only
and quarantined**. It is not authoritative, and nothing it produces enters a
WASTRAQ event.

---

## 2. Environment variables

Copy the template and edit it — `backend/.env` is git-ignored:

```powershell
Copy-Item backend\.env.example backend\.env
notepad backend\.env
```

The variables that matter for integration:

| Variable | Default | Meaning |
|---|---|---|
| `WASTRAQ_BASE_URL` | *(empty)* | e.g. `http://192.168.1.23:8000`. Never hard-coded in source. |
| `WASTRAQ_INTEGRATION_ENABLED` | `false` | Master switch. Nothing is sent until this is `true` **and** a base URL is set. |
| `WASTRAQ_SOURCE_ID` | `GEOVISION-D455-01` | Which edge node produced the observation. |
| `WASTRAQ_EVENTS_PATH` | `/integrations/geovision/events` | Path appended to the base URL. |
| `WASTRAQ_TIMEOUT_S` | `2.0` | Per-request timeout. Short by design. |
| `WASTRAQ_TRACK_PUBLISH_HZ` | `5` | Outbound TRACK_UPDATE rate **per track**. `0` disables. |
| `WASTRAQ_QUEUE_MAX` | `500` | Bounded retry buffer; oldest dropped when full. |
| `WASTRAQ_RETRY_BACKOFF_S` | `5` | Delay before retrying a failed event. |
| `WASTRAQ_MAX_ATTEMPTS` | `5` | Attempts before an event is abandoned. |
| `WASTRAQ_HEARTBEAT_S` | `0` | Optional liveness beat. `0` = off. |
| `WASTRAQ_INCLUDE_GPS` | `true` | Attach the coarse fix to TRACK_UPDATE, in its own `gps` object. |
| `GEOVISION_GPS_SOURCE_ID` | `GEOVISION-GPS-01` | Source id on `/gps`. |
| `GEOVISION_RFID_SOURCE_ID` | `GEOVISION-RFID-01` | Source id on RFID_TAP. |
| `GEOVISION_EVIDENCE_ENABLED` | `true` | Rolling clip buffer on/off. |
| `GEOVISION_EVIDENCE_BUFFER_S` | `20` | Seconds retained in memory. |
| `GEOVISION_EVIDENCE_CAPTURE_HZ` | `10` | Frames retained per second (below camera FPS on purpose). |
| `GEOVISION_EVIDENCE_PRE_S` / `_POST_S` | `10` / `3` | Clip window around a trigger. |
| `GEOVISION_EVIDENCE_AUTO_ON_RFID` | `true` | Save a clip when a tap resolves to a track. |

Secrets: the only credential in this backend is `GEOVISION_DB_PASSWORD`, and
it has **no default** — an unset password fails loudly at first use rather
than shipping in source. Nothing logs it.

---

## 3. Endpoints

### Perception

| Method | Path | Purpose |
|---|---|---|
| `GET` | `/tracks` | Normalised live track observations (WASTRAQ-facing name). |
| `GET` | `/people` | Identical payload (dashboard-facing name). |
| `GET` | `/observations` | Full internal observation records. |
| `GET` | `/stats` | FPS, frame count, session, authorised count. |
| `GET` | `/camera` | Negotiated RealSense profile, intrinsics, depth scale. |
| `GET` | `/video_feed` | MJPEG stream of annotated frames. |
| `POST` | `/connect` `/start` `/stop` `/disconnect` | Camera lifecycle. |

### Identity

| Method | Path | Purpose |
|---|---|---|
| `POST` | `/rfid/events` | Ingest one RFID tap. Body: `{"rfid_uid": "...", "timestamp": "..."}` (or `rfid_id`). |
| `GET` | `/rfid/zone` | The configured evidence zone, for drawing on the preview. |
| `GET` | `/worker-bindings` | Live `collector_id ↔ track_id` bindings. |
| `DELETE` | `/worker-bindings/{collector_id}` | Release a binding (end of shift). |

### Location

| Method | Path | Purpose |
|---|---|---|
| `POST` | `/location` | Push one browser Geolocation fix. |
| `GET` | `/location` | Best fix with source, accuracy, staleness. |
| `GET` | `/gps` | The same fix in the normalised GPS shape. |

### Integration

| Method | Path | Purpose |
|---|---|---|
| `GET` | `/integration/status` | The live diagnostic panel (section 7). |
| `POST` | `/integration/ping` | Send one HEARTBEAT now; reports success/failure. |
| `GET` | `/integration/queue` | Publisher counters. |
| `POST` | `/integration/evidence` | Manually request a clip. |
| `GET` | `/integration/evidence` | Recent clips and buffer state. |
| `GET` | `/health` | Every subsystem, including WASTRAQ and evidence. |

---

## 4. Event payloads

All events are `POST`ed as JSON to
`{WASTRAQ_BASE_URL}{WASTRAQ_EVENTS_PATH}`.

Every event carries the same envelope:

```json
{
  "event_type": "TRACK_UPDATE",
  "event_id": "0f0b0a4e-...",
  "timestamp": "2026-08-28T07:10:12.341Z",
  "source_id": "GEOVISION-D455-01"
}
```

`event_id` is a UUID. **WASTRAQ must deduplicate on it** — the retry queue
can legitimately deliver the same event twice.

### TRACK_UPDATE

```json
{
  "event_type": "TRACK_UPDATE",
  "event_id": "...",
  "timestamp": "2026-08-28T07:10:12.341Z",
  "source_id": "GEOVISION-D455-01",
  "session_id": "9f2c1ab0c3d4",
  "track_id": 17,
  "confidence": 0.94,
  "bbox": { "x1": 220, "y1": 90, "x2": 390, "y2": 470 },
  "depth_m": 3.54,
  "camera_x_m": -0.82,
  "camera_y_m": 0.14,
  "camera_z_m": 3.44,
  "relative_x_m": -0.82,
  "relative_forward_m": 3.44,
  "depth_valid": true,
  "depth_status": "OK",
  "is_authorized_picker": true,
  "collector_id": "GC-001",
  "identity_confidence": 0.88,
  "gps": {
    "timestamp": "2026-08-28T07:10:11.900Z",
    "latitude": 12.294209,
    "longitude": 76.641702,
    "accuracy_m": 8.0,
    "source": "PHONE",
    "age_s": 0.44,
    "stale": false,
    "altitude_m": null,
    "speed_mps": null,
    "hdop": null,
    "satellites": null,
    "heading_deg": null
  }
}
```

Notes:

- Coordinates are **camera-relative metres**, RealSense convention: `x`
  right, `y` down, `z` forward along the optical axis. No world position is
  implied.
- `depth_valid: false` means the numbers are `null`, not zero.
  `depth_status` says why: `NO_DEPTH_FRAME`, `NO_INTRINSICS`,
  `NO_DEPTH_SCALE`, `NO_VALID_SAMPLES`, `DEPROJECTION_FAILED`.
- `gps` is a **separate nested object** and is omitted when there is no fix.
  It is not fused with the tracker observation; the two are different
  measurements with different error models.
- `session_id` changes on every capture start. BoT-SORT renumbers on
  restart, so `track_id` is only meaningful **within** a session.

### RFID_TAP

```json
{
  "event_type": "RFID_TAP",
  "event_id": "...",
  "timestamp": "2026-08-28T07:10:12.341Z",
  "source_id": "GEOVISION-RFID-01",
  "rfid_uid": "04A1B2C3",
  "collector_id": "PICKER-01",
  "track_id": 17,
  "binding_status": "BOUND",
  "binding_confidence": 0.91,
  "candidate_track_ids": [17],
  "session_id": "9f2c1ab0c3d4"
}
```

`binding_status` is one of `BOUND`, `AMBIGUOUS`, `NO_TRACK_IN_READER_ZONE`,
`NO_TRACK_DATA`, `UNKNOWN_RFID`. **`track_id` is `null` unless the status is
`BOUND`.** When two people were at the reader, both appear in
`candidate_track_ids` and nothing is bound — the ambiguity is sent to
WASTRAQ rather than resolved by a guess.

### WORKER_TRACK_BOUND

```json
{
  "event_type": "WORKER_TRACK_BOUND",
  "event_id": "...",
  "timestamp": "...",
  "source_id": "GEOVISION-D455-01",
  "collector_id": "PICKER-01",
  "rfid_uid": "04A1B2C3",
  "track_id": 17,
  "confidence": 0.91,
  "session_id": "9f2c1ab0c3d4",
  "rfid_event_id": "<event_id of the RFID_TAP>"
}
```

### EVIDENCE_READY

```json
{
  "event_type": "EVIDENCE_READY",
  "event_id": "...",
  "timestamp": "...",
  "source_id": "GEOVISION-D455-01",
  "track_id": 17,
  "rfid_event_id": "...",
  "clip_id": "CLIP-3f2a1b0c9d8e",
  "file_path": "C:\\...\\backend\\evidence_clips\\CLIP-3f2a1b0c9d8e.mp4",
  "start_time": "2026-08-28T07:10:02.341Z",
  "end_time": "2026-08-28T07:10:15.341Z",
  "frame_count": 131,
  "session_id": "9f2c1ab0c3d4"
}
```

A **reference**, never bytes. The clip stays on the GeoVision machine;
WASTRAQ fetches it only if a human reviews the claim.

### HEARTBEAT (optional)

```json
{
  "event_type": "HEARTBEAT",
  "event_id": "...",
  "timestamp": "...",
  "source_id": "GEOVISION-D455-01",
  "status": { "...": "the /integration/status payload" }
}
```

---

## 5. Publishing behaviour

**Rate.** Tracking runs at full camera FPS. Publishing is throttled to
`WASTRAQ_TRACK_PUBLISH_HZ` **per track id**, so two workers in frame produce
two ~5 Hz streams rather than one combined stream. Nothing is sent at 30 FPS.

**Non-blocking.** `publish()` appends to an in-memory deque and returns. All
HTTP happens on the `wastraq-sender` background thread. An unreachable
WASTRAQ costs the RealSense loop nothing.

**Retry.** A failed event is requeued with a `WASTRAQ_RETRY_BACKOFF_S` delay
and up to `WASTRAQ_MAX_ATTEMPTS` attempts, keeping its original `event_id`.

**Bounded.** The queue holds at most `WASTRAQ_QUEUE_MAX` events. When full,
the **oldest** is dropped — during an outage a fresh position is worth more
than a stale one — and the drop is logged and counted in
`/integration/queue`.

---

## 6. Startup order

1. **WASTRAQ first**, on the Mac: `uvicorn app.main:app --host 0.0.0.0 --port 8000`.
2. **GeoVision second**, on the Windows laptop (see section 12).
3. `POST /connect` then `POST /start` to open the camera and begin capture.
4. Push a location fix (open the dashboard's location pusher on a phone) if
   you want `gps` blocks on the events.
5. Tap RFID cards.

GeoVision does not require WASTRAQ to be up. If WASTRAQ starts late, the
queued events drain on their own.

---

## 7. Live diagnostics

```powershell
curl.exe http://localhost:8000/integration/status
```

```json
{
  "source_id": "GEOVISION-D455-01",
  "realsense_connected": true,
  "camera_running": true,
  "tracking_active": true,
  "depth_available": true,
  "gps_valid": true,
  "rfid_available": false,
  "rfid_mode": "API_INGEST_ONLY",
  "wastraq_enabled": true,
  "wastraq_reachable": true,
  "pending_events": 0,
  "last_track_sent_at": "2026-08-28T07:10:12.341Z",
  "last_rfid_event_at": null
}
```

`wastraq_reachable` is the outcome of the **last real delivery**, and `null`
before anything has been sent. The endpoint performs no outbound request —
a status call that itself blocks on an unreachable host is useless during an
outage. Use `POST /integration/ping` to force a round trip.

---

## 8. Same-network requirements

Both machines must be on the same L2/L3 network and able to reach each
other's port 8000. Phone hotspot, site wifi or a direct router all work; a
guest network with client isolation does not.

```powershell
# On Windows, find this machine's address:
ipconfig
```

```bash
# On the Mac, find its address (this is what goes in WASTRAQ_BASE_URL):
ipconfig getifaddr en0
```

Verify from the Windows laptop before doing anything else:

```powershell
Test-NetConnection -ComputerName 192.168.1.23 -Port 8000
```

WASTRAQ must bind `0.0.0.0`, not `127.0.0.1`, or it is unreachable from
another machine.

---

## 9. Windows firewall

The first `uvicorn` run usually raises a Windows Defender prompt. Allow it
on **Private** networks. If the prompt was dismissed, add the rule
explicitly from an **elevated** PowerShell:

```powershell
New-NetFirewallRule -DisplayName "GeoVision 8000" -Direction Inbound `
  -Protocol TCP -LocalPort 8000 -Action Allow -Profile Private
```

Outbound connections to WASTRAQ are not normally blocked. If they are:

```powershell
New-NetFirewallRule -DisplayName "GeoVision to WASTRAQ" -Direction Outbound `
  -Protocol TCP -RemotePort 8000 -Action Allow -Profile Private
```

Also confirm the network is classified Private, not Public:

```powershell
Get-NetConnectionProfile
```

---

## 10. Timestamp synchronisation

Every GeoVision event is ISO-8601 **UTC with a `Z`** and millisecond
precision. WASTRAQ correlates GeoVision tracks with its own collection
episodes by time, so **clock skew between the two machines becomes
association error**.

Keep both machines on network time:

```powershell
# Windows, elevated:
w32tm /resync
w32tm /query /status
```

```bash
# macOS:
sudo sntp -sS time.apple.com
```

A skew of more than about a second is enough to misattribute a tap near a
zone boundary. Check it before any recorded run.

---

## 11. RealSense requirements

- Intel RealSense D455 (or D4xx), **USB 3.x** cable and port. USB 2 will
  enumerate the device and then fail to deliver frames at 640×480@30.
- `pyrealsense2` installed for the running interpreter.
- Streams: colour `640×480 BGR8 @30`, depth `640×480 Z16 @30`
  (`GEOVISION_CAMERA_*` to change).
- With two cameras attached, set `GEOVISION_VISION_SERIAL` — startup
  **refuses to guess** rather than binding the wrong one.
- Startup deliberately avoids `config.can_resolve()` and any pre-`start()`
  profile enumeration; both are known to break an otherwise startable
  configuration on this hardware. Introspection happens only after
  `pipeline.start()` returns.
- No camera at all? Set `GEOVISION_CAMERA_BACKEND=mock` — the API,
  dashboard and tests all run.

Check what was actually negotiated:

```powershell
curl.exe http://localhost:8000/camera
```

---

## 12. RFID: current support level

**There is no RFID reader driver in this repository.** Nothing reads a
serial port, a USB HID device or an MQTT topic. This is stated in
`/integration/status` as `rfid_available: false`,
`rfid_mode: "API_INGEST_ONLY"`.

What exists is the ingestion path a real reader will use unchanged:

```powershell
curl.exe -X POST http://localhost:8000/rfid/events `
  -H "Content-Type: application/json" `
  -d '{\"rfid_uid\":\"04A1B2C3\",\"timestamp\":\"2026-08-28T07:10:12.341Z\"}'
```

The tag is resolved to a collector against the `rfids` table, then attributed
to a camera track by the image-space **evidence zone** over the reader. When
the reader hardware is wired in, it posts to this endpoint and nothing in the
pipeline changes.

⚠️ The default evidence zone `220,240,420,470` is a **guess**. It must be
re-surveyed against the real reader installation
(`GEOVISION_RFID_ZONE=x1,y1,x2,y2`); `GET /rfid/zone` returns the current
value so it can be drawn over the video preview while measuring.

---

## 13. Evidence buffer: current support level

Enabled by default. Recent annotated frames are kept **JPEG-encoded** in
memory at `GEOVISION_EVIDENCE_CAPTURE_HZ` (10 Hz) for
`GEOVISION_EVIDENCE_BUFFER_S` (20 s) — single-digit megabytes, versus the
~550 MB a raw 30 FPS ring would need.

A clip covering `T-10s … T+3s` is written when an RFID tap resolves to a
track, or on `POST /integration/evidence`. Writing happens on its own thread
(the trailing three seconds do not exist yet when the trigger arrives), and
an `EVIDENCE_READY` event follows once the file exists.

Output is `.mp4` via OpenCV's `mp4v` writer, falling back to a directory of
numbered JPEGs if the codec is unavailable. Clips land in
`backend/evidence_clips/` (git-ignored).

Not yet validated on the physical D455 — see "Not tested" below. To take it
out of the loop entirely: `GEOVISION_EVIDENCE_ENABLED=false`.

---

## 14. Test procedure

### Automated (no hardware)

```powershell
cd C:\path\to\GeoVision
.\.venv\Scripts\activate
$env:PYTHONPATH="backend"
python -m unittest discover -s backend\tests -t backend\tests -v
# or, with pytest installed:
pytest backend\tests -v
```

Covers: track payload schema · depth conversion · every invalid-depth path ·
event serialisation · publish rate limiting · WASTRAQ unavailable · retry
and queue bounding · RFID normalisation including ambiguity · GPS
normalisation · and that no property field can reach a WASTRAQ event.

RealSense, the RFID reader and PostgreSQL are all absent from these tests.
**A green suite is not hardware validation.**

### Manual, no camera

```powershell
$env:GEOVISION_CAMERA_BACKEND="mock"
python -m uvicorn app:app --host 0.0.0.0 --port 8000 --app-dir backend

curl.exe http://localhost:8000/health
curl.exe http://localhost:8000/integration/status
curl.exe -X POST http://localhost:8000/connect
curl.exe -X POST http://localhost:8000/start
curl.exe http://localhost:8000/tracks
curl.exe http://localhost:8000/gps
```

### Manual, with the camera and WASTRAQ

1. `WASTRAQ_INTEGRATION_ENABLED=true`, `WASTRAQ_BASE_URL=http://<mac-ip>:8000`.
2. Start WASTRAQ, then GeoVision.
3. `POST /integration/ping` → expect `{"delivered": true}`.
4. `POST /connect`, `POST /start`; walk in front of the camera.
5. `GET /tracks` → `depth_valid: true` and plausible `depth_m`.
6. Watch WASTRAQ's ingest log: roughly 5 TRACK_UPDATE per second per person.
7. Tap a card → RFID_TAP, then WORKER_TRACK_BOUND, then EVIDENCE_READY ~3 s later.
8. Stop WASTRAQ; keep walking. GeoVision must keep tracking;
   `/integration/status` shows `wastraq_reachable: false` and a rising
   `pending_events`.
9. Restart WASTRAQ. The queue drains; duplicate `event_id`s must be
   deduplicated on the WASTRAQ side.

---

## 15. Not tested

Everything below needs hardware this session could not reach, and is
**claimed as untested**, not as working:

- Per-track depth against a physical D455 (only mocked depth arrays).
- Whether JPEG encoding at 10 Hz measurably affects capture FPS on the
  demo laptop.
- The `mp4v` writer on that Windows machine (the stills fallback exists
  precisely because it may not be present).
- Any RFID reader hardware — none exists in this repository.
- End-to-end delivery into a running WASTRAQ instance.
