"""
Motor check: tests each wheel, then the car's movements. No camera or keyboard needed.

    cd C:\\Fish-Controlled-Car\\car
    C:\\Fish-Controlled-Car\\venv\\Scripts\\python.exe motor_check.py            (uses COM7)
    C:\\Fish-Controlled-Car\\venv\\Scripts\\python.exe motor_check.py COM8       (other port)

Close the Arduino Serial Monitor and car_bridge.py first. Lift the car, battery ON.
"""
import sys, time, threading
import serial

PORT = sys.argv[1] if len(sys.argv) > 1 else "COM7"

try:
    ser = serial.Serial(PORT, 115200, timeout=0.1)
except Exception as e:
    print(f"Could not open {PORT}: {e}")
    print("Close the Arduino Serial Monitor / car_bridge.py, or unplug and replug the USB cable.")
    raise SystemExit(1)

running = True
last = {"D": None}

def reader():
    while running:
        line = ser.readline().decode(errors="ignore").strip()
        if not line:
            continue
        if line.startswith("D,"):
            p = line.split(",")
            last["D"] = p
        elif line.startswith(("STOP", "ERR", "READY")):
            print("   Arduino:", line)

threading.Thread(target=reader, daemon=True).start()

def show_sensors():
    p = last["D"]
    if not p:
        print("   (no sensor data yet)")
        return
    names = ["Front", "Right", "Back", "Left"]
    txt = []
    for n, v in zip(names, p[1:5]):
        v = int(float(v))
        txt.append(f"{n} {'NOT WORKING' if v < 0 else str(v) + ' cm'}")
    print("   Sensors:", " | ".join(txt))

def drive(cmd, secs):
    t = time.time()
    while time.time() - t < secs:
        ser.write((cmd + "\n").encode()); time.sleep(0.1)
    t = time.time()
    while time.time() - t < 1.5:          # smooth stop
        ser.write(b"S\n"); time.sleep(0.1)

print(f"Connected to {PORT}. Starting in 5 seconds - lift the car, battery ON.")
time.sleep(5)
show_sensors()

wheels = ["Front-Left", "Front-Right", "Back-Right", "Back-Left"]
for i, name in enumerate(wheels):
    print(f"\n[{i + 1}/7] {name} wheel turns alone for 2 s ...")
    ser.write(f"T {i}\n".encode()); time.sleep(2.6)

for n, (cmd, name) in enumerate([("V 0 0 30", "TURN LEFT (all wheels same way)"),
                                 ("V 0 100 0", "FORWARD"),
                                 ("V 100 0 0", "SLIDE RIGHT")], start=5):
    print(f"\n[{n}/7] {name} for 2 s ...")
    drive(cmd, 2)

print()
show_sensors()
print("\nDone. Watch which wheels turned. A 'STOP,obstacle' line means a sensor saw something closer than 15 cm.")
running = False
time.sleep(0.2)
ser.close()
