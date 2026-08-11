print("===== APP.PY LOADED =====")
from fastapi import HTTPException
from database import get_db_connection
from fastapi.middleware.cors import CORSMiddleware
from stream import video_stream
from fastapi import FastAPI
from gps import gps_manager
from camera import camera_manager
import time
from fastapi.staticfiles import StaticFiles
import os
from fastapi.middleware.cors import CORSMiddleware
app = FastAPI()
BASE_DIR = os.path.dirname(os.path.abspath(__file__))

app.mount(
    "/captured_frames",
    StaticFiles(directory=os.path.join(BASE_DIR, "captured_frames")),
    name="captured_frames",
)
app.add_middleware(
    CORSMiddleware,
    allow_origins=[
        "http://localhost:5173",
        "http://127.0.0.1:5173",
    ],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.get("/")
def home():
    return {"status": "Backend Running"}


@app.post("/connect")
def connect():
    result = camera_manager.connect()
    return {
        "camera": camera_manager.camera_connected,
        "result": result
    }

@app.post("/start")
def start():

    print("API START CALLED")

    camera_manager.start()

    print("API START FINISHED")

    return {"recording": True}

@app.post("/stop")
def stop():
    print("API STOP CALLED")

    camera_manager.stop()
    gps_manager.stop()

    print("API STOP FINISHED")

    return {"recording": False}

@app.get("/stats")
def stats():
    return camera_manager.get_stats()



@app.get("/video_feed")
def video_feed():
    return video_stream.response()

@app.post("/gps/start")
def gps_start():

    gps_manager.start()

    return {

        "status":"GPS Started"

    }

@app.post("/gps/stop")
def gps_stop():

    gps_manager.stop()

    return {

        "status":"GPS Stopped"

    }
@app.get("/gps")
def gps():

    return gps_manager.get()


@app.get("/frames")
def get_frames():

    conn = get_db_connection()
    cursor = conn.cursor()

    try:

        cursor.execute("""
            SELECT
                f.frame_id,
                f.image_name,
                f.image_path,
                f.capture_time,
                f.latitude,
                f.longitude,
                f.altitude,
                f.processed,

                COALESCE(d.status, 'Segregated') AS segregation_status

            FROM camera_frames f

            LEFT JOIN LATERAL (
                SELECT
                    status,
                    confidence
                FROM detections
                WHERE frame_id = f.frame_id
                ORDER BY confidence DESC
                LIMIT 1
            ) d ON TRUE

            ORDER BY f.frame_id DESC
        """)

        rows = cursor.fetchall()

        frames = []

        for row in rows:

            frames.append({
                "frame_id": row[0],
                "image_name": row[1],
                "image_path": row[2],
                "capture_time": str(row[3]),
                "latitude": row[4],
                "longitude": row[5],
                "altitude": row[6],
                "processed": row[7],
                "segregation_status": row[8]
            })

        return frames

    except Exception as e:

        print("FRAMES ERROR:", e)

        raise HTTPException(
            status_code=500,
            detail=str(e)
        )

    finally:

        cursor.close()
        conn.close()

@app.get("/latest_detection")
def latest_detection():

    conn = get_db_connection()
    cur = conn.cursor()

    try:

        # --------------------------------------
        # Get latest saved frame
        # --------------------------------------

        cur.execute("""
            SELECT
                frame_id,
                image_name,
                image_path,
                capture_time,
                latitude,
                longitude,
                altitude
            FROM camera_frames
            WHERE latitude IS NOT NULL
              AND longitude IS NOT NULL
            ORDER BY frame_id DESC
            LIMIT 1
        """)

        frame = cur.fetchone()

        if frame is None:
            return {}

        (
            frame_id,
            image_name,
            image_path,
            capture_time,
            latitude,
            longitude,
            altitude
        ) = frame

        # --------------------------------------
        # Smooth GPS using last 5 readings
        # --------------------------------------

        cur.execute("""
            SELECT latitude, longitude
            FROM camera_frames
            WHERE latitude IS NOT NULL
            AND longitude IS NOT NULL
            ORDER BY frame_id DESC
            LIMIT 5
        """)

        gps_readings = cur.fetchall()

        if gps_readings:

            latitudes = [row[0] for row in gps_readings]
            longitudes = [row[1] for row in gps_readings]

            latitude = sorted(latitudes)[len(latitudes) // 2]
            longitude = sorted(longitudes)[len(longitudes) // 2]

            print(
                f"📍 Smoothed GPS: "
                f"{latitude}, {longitude}"
            )
        # --------------------------------------
        # Find nearby property candidates
        # --------------------------------------

        SEARCH_RADIUS = 50
        # ======================================
        # PROPERTY CONFIRMATION STATE
        # ======================================

        CONFIRMATION_REQUIRED = 5

        last_candidate_id = None
        candidate_streak = 0
        confirmed_property_id = None
        cur.execute(
            """
            WITH property_distances AS (

                SELECT
                    property_id,
                    property_name,
                    latitude,
                    longitude,

                    (
                        6371000 * acos(
                            LEAST(
                                1,
                                GREATEST(
                                    -1,
                                    cos(radians(%s))
                                    * cos(radians(latitude))
                                    * cos(
                                        radians(longitude)
                                        - radians(%s)
                                    )
                                    + sin(radians(%s))
                                    * sin(radians(latitude))
                                )
                            )
                        )
                    ) AS distance

                FROM properties

                WHERE latitude IS NOT NULL
                AND longitude IS NOT NULL
            )

            SELECT
                property_id,
                property_name,
                latitude,
                longitude,
                distance

            FROM property_distances

            WHERE distance <= %s

            ORDER BY distance
            """,
            (
                latitude,
                longitude,
                latitude,
                SEARCH_RADIUS
            )
        )

        rows = cur.fetchall()

        candidates = []


        for row in rows:

            candidates.append({
                "property_id": row[0],
                "property_name": row[1],
                "latitude": row[2],
                "longitude": row[3],
                "distance": round(row[4], 2)
            })
        # ======================================
        # PROPERTY CONFIRMATION
        # ======================================

        if len(candidates) == 1:

            current_candidate_id = candidates[0]["property_id"]

            if current_candidate_id == last_candidate_id:
                candidate_streak += 1
            else:
                last_candidate_id = current_candidate_id
                candidate_streak = 1

            print(
                f"🎯 Candidate Property: {current_candidate_id} | "
                f"Confirmation: {candidate_streak}/{CONFIRMATION_REQUIRED}"
            )

            if candidate_streak >= CONFIRMATION_REQUIRED:

                confirmed_property_id = current_candidate_id

                print("=" * 40)
                print("✅ PROPERTY CONFIRMED")
                print(f"Property ID: {confirmed_property_id}")
                print(
                    f"Property: "
                    f"{candidates[0]['property_name']}"
                )
                print("=" * 40)

        else:

            # No unique candidate → reset confirmation
            last_candidate_id = None
            candidate_streak = 0
            confirmed_property_id = None

            if len(candidates) == 0:
                print("⚠️ No nearby property candidate")

            else:
                print(
                    f"⚠️ Multiple candidates found: "
                    f"{len(candidates)}"
                )
        # --------------------------------------
        # Return latest detection + candidates
        # --------------------------------------

            return {
            "frame_id": frame_id,
            "image_name": image_name,
            "image_path": image_path,
            "capture_time": str(capture_time),

            "gps": {
                "latitude": latitude,
                "longitude": longitude,
                "altitude": altitude,
                "smoothed": True,
                "samples": len(gps_readings)
            },

            "building_detected": True,

            "search_radius": SEARCH_RADIUS,

            "candidates": candidates,
            "confirmation": {
            "confirmed": confirmed_property_id is not None,
            "property_id": confirmed_property_id,
            "streak": candidate_streak,
            "required": CONFIRMATION_REQUIRED
        }
        }

    except Exception as e:

        print("LATEST DETECTION ERROR:", e)

        raise HTTPException(
            status_code=500,
            detail=str(e)
        )

    finally:

        cur.close()
        conn.close()
@app.post("/detection/not-segregated")
def mark_not_segregated(frame_id: int, property_id: int):

    conn = get_db_connection()
    cur = conn.cursor()

    try:

        print(
            f"NOT SEGREGATED REQUEST "
            f"frame_id={frame_id}, "
            f"property_id={property_id}"
        )

        cur.execute("""
            UPDATE detections
            SET status = 'Not Segregated'
            WHERE frame_id = %s
              AND property_id = %s
            RETURNING frame_id, property_id, status
        """, (frame_id, property_id))

        updated = cur.fetchone()

        if updated is None:

            print("❌ NO DETECTION FOUND TO UPDATE")

            raise HTTPException(
                status_code=404,
                detail=f"No detection found for frame {frame_id} and property {property_id}"
            )

        conn.commit()

        print(
            f"✅ UPDATED: "
            f"frame={updated[0]}, "
            f"property={updated[1]}, "
            f"status={updated[2]}"
        )

        return {
            "success": True,
            "frame_id": updated[0],
            "property_id": updated[1],
            "status": updated[2]
        }

    except HTTPException:
        raise

    except Exception as e:

        conn.rollback()

        print("❌ STATUS UPDATE ERROR:", e)

        raise HTTPException(
            status_code=500,
            detail=str(e)
        )

    finally:

        cur.close()
        conn.close()