import re
import serial
import threading
import time


class GPSManager:

    def __init__(self):

        self.port = "COM9"
        self.baudrate = 115200

        self.running = False
        
        self.thread = None
        self.serial = None
        self.lock = threading.Lock()

        self.latest = {

            "latitude": None,
            "longitude": None,
            "speed": None,
            "altitude": None,
            "satellites": None,
            "hdop": None,
            "date": None,
            "time": None,
            "status": "Disconnected"

        }

    # ------------------------------------------------

    def parse(self, line):

        pattern = (

            r"LAT:(?P<latitude>-?\d+(?:\.\d+)?),"

            r"LON:(?P<longitude>-?\d+(?:\.\d+)?),"

            r"SPEED_KMPH:(?P<speed>-?\d+(?:\.\d+)?),"

            r"ALTITUDE_M:(?P<altitude>-?\d+(?:\.\d+)?),"

            r"SATELLITES:(?P<satellites>\d+),"

            r"HDOP:(?P<hdop>-?\d+(?:\.\d+)?),"

            r"DATE:(?P<date>[^,]+),"

            r"TIME_UTC:(?P<time>.+)"

        )

        match = re.fullmatch(pattern, line.strip())

        if match is None:
            return None

        data = match.groupdict()

        return {

            "latitude": float(data["latitude"]),

            "longitude": float(data["longitude"]),

            "speed": float(data["speed"]),

            "altitude": float(data["altitude"]),

            "satellites": int(data["satellites"]),

            "hdop": float(data["hdop"]),

            "date": data["date"],

            "time": data["time"],

            "status": "GPS FIX"

        }

    # ------------------------------------------------

    def start(self):

        if self.running:
            return

        self.running = True

        self.thread = threading.Thread(

            target=self.read_loop,

            daemon=True

        )

        self.thread.start()

    # ------------------------------------------------
    def stop(self):

        print("Stopping GPS...")

        self.running = False

        # Wait for GPS thread
        if self.thread and self.thread.is_alive():
            self.thread.join(timeout=2)

        # Close serial port
        if self.serial and self.serial.is_open:
            self.serial.close()
            print("GPS serial closed")

        self.latest["status"] = "Disconnected"

        print("GPS stopped")

    # ------------------------------------------------

    def read_loop(self):

        print("GPS thread started")

        try:

            print(f"Opening {self.port} @ {self.baudrate}")

            self.serial = serial.Serial(
                self.port,
                self.baudrate,
                timeout=1
            )

            print("✅ Serial port opened")

            time.sleep(2)

            while self.running:

                raw = self.serial.readline()

                if raw:
                    print("RAW:", raw)

                if not raw:
                    continue

                line = raw.decode("utf-8", errors="ignore").strip()

                print("LINE:", line)

                data = self.parse(line)

                print("PARSED:", data)

                if data:

                    with self.lock:
                        self.latest = data

        except Exception as e:

            print("GPS ERROR:", e)

            with self.lock:
                self.latest["status"] = str(e)

        finally:
                if self.serial and self.serial.is_open:
                 self.serial.close()
    # ------------------------------------------------

    def get(self):

        with self.lock:

            return self.latest.copy()


gps_manager = GPSManager()