import os
import psycopg2
from datetime import datetime

# ============================================================
# DATABASE CONNECTION
# ============================================================

conn = psycopg2.connect(
    host="localhost",
    database="geovision",
    user="geovision_user",
    password="GeoVisionDB@123",
    port=5432
)

conn.autocommit = True
cursor = conn.cursor()

print("✅ Connected to PostgreSQL")


# ============================================================
# INSERT FRAME
# ============================================================

def insert_frame(image_path, gps, confidence):

    try:

        # --------------------------------------
        # Validate GPS
        # --------------------------------------

        if gps["latitude"] is None or gps["longitude"] is None:
            print("❌ No valid GPS coordinates.")
            return

        image_name = os.path.basename(image_path)

        # --------------------------------------
        # Insert frame
        # --------------------------------------

        cursor.execute(
            """
            INSERT INTO camera_frames
            (
                image_name,
                image_path,
                capture_time,
                latitude,
                longitude,
                altitude
            )
            VALUES
            (%s,%s,%s,%s,%s,%s)
            RETURNING frame_id
            """,
            (
                image_name,
                image_path,
                datetime.now(),
                gps["latitude"],
                gps["longitude"],
                gps["altitude"]
            )
        )

        frame_id = cursor.fetchone()[0]

        print(f"Frame ID : {frame_id}")

        # --------------------------------------
        # Find nearby property candidates
        # --------------------------------------

        SEARCH_RADIUS = 50  # metres

                # --------------------------------------
        # Find nearby property candidates
        # --------------------------------------

        SEARCH_RADIUS = 50  # metres

        cursor.execute(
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
                gps["latitude"],
                gps["longitude"],
                gps["latitude"],
                SEARCH_RADIUS
            )
        )

        candidates = cursor.fetchall()

        # --------------------------------------
        # Display candidates
        # --------------------------------------

        print("--------------------------------")
        print(
            f"Properties within {SEARCH_RADIUS} metres:"
        )

        if not candidates:

            print("❌ No nearby properties found.")

        else:

            for candidate in candidates:

                (
                    property_id,
                    property_name,
                    property_lat,
                    property_lon,
                    distance
                ) = candidate

                print(
                    f"Property ID: {property_id} | "
                    f"{property_name} | "
                    f"{round(distance, 2)} m"
                )

        print("--------------------------------")

        print(
            f"✅ Frame {frame_id} saved."
        )

        print(
            f"📍 GPS: "
            f"{gps['latitude']}, "
            f"{gps['longitude']}"
        )

        # --------------------------------------
        # IMPORTANT:
        # Do NOT insert into detections yet.
        #
        # We first need to determine which
        # candidate property is actually being
        # observed by the camera.
        # --------------------------------------

    except Exception as e:

        print("Database Error:", e)

# ============================================================
# CLOSE DATABASE
# ============================================================

def close_database():

    try:

        cursor.close()
        conn.close()

        print("Database Closed")

    except Exception as e:

        print(e)


# ============================================================
# GET CONNECTION
# ============================================================

def get_db_connection():

    return psycopg2.connect(
        host="localhost",
        database="geovision",
        user="geovision_user",
        password="GeoVisionDB@123",
        port=5432
    )