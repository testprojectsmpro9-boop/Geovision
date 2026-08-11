import serial

print("Opening COM9...")

ser = serial.Serial("COM9", 115200, timeout=1)

print("Connected!")

while True:
    line = ser.readline().decode("utf-8", errors="ignore").strip()

    if line:
        print(line)