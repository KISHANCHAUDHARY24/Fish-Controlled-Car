"""
Car bridge: connects the fish tracker to the omni wheel car (Arduino Mega over USB).

    python car_bridge.py                 fish controls the car (run tracker.py at the same time)
    python car_bridge.py --manual        drive with the keyboard (W A S D, Q E turn, SPACE stop)
    python car_bridge.py --test          test each motor's direction (do this first, wheels in the air!)
    python car_bridge.py --list-ports    show serial ports
    python car_bridge.py --dry-run       no Arduino: just print the commands

Press Ctrl+C to stop (the car stops smoothly).
"""
import argparse
import json
import math
import socket
import sys
import threading
import time

import bridge_config as cfg

# image direction -> unit vector in IMAGE coordinates (x right, y down)
DIR_VEC = {
    "Right": (1, 0), "Up-Right": (0.7071, -0.7071), "Up": (0, -1), "Up-Left": (-0.7071, -0.7071),
    "Left": (-1, 0), "Down-Left": (-0.7071, 0.7071), "Down": (0, 1), "Down-Right": (0.7071, 0.7071),
}
KNOWN_USB_IDS = {0x2341: "Arduino", 0x2A03: "Arduino", 0x1A86: "CH340 (Arduino clone)",
                 0x10C4: "CP210x", 0x0403: "FTDI"}


# ----------------------------------------------------------------------------- serial
def list_ports():
    from serial.tools import list_ports as lp
    return list(lp.comports())


def find_arduino():
    for p in list_ports():
        if p.vid in KNOWN_USB_IDS:
            return p.device
    return None


class Car:
    """Talks to the Arduino. In dry-run mode it only prints."""

    def __init__(self, port, dry_run=False):
        self.dry = dry_run
        self.status = {}
        self.ser = None
        self.lines = []
        if dry_run:
            print("[car] DRY RUN: no Arduino, commands are printed")
            return
        import serial
        port = port or cfg.SERIAL_PORT or find_arduino()
        if not port:
            print("[car] Arduino not found. Plug in the USB cable, or run with --list-ports and use --port COMx")
            sys.exit(1)
        print(f"[car] Opening {port} ...")
        self.ser = serial.Serial(port, cfg.SERIAL_BAUD, timeout=0.1)
        # opening the port resets the Mega: wait for READY
        t = time.time()
        while time.time() - t < 4:
            line = self.ser.readline().decode(errors="ignore").strip()
            if line:
                print(f"[arduino] {line}")
            if line == "READY":
                break
        threading.Thread(target=self._reader, daemon=True).start()

    def _reader(self):
        while self.ser:
            try:
                line = self.ser.readline().decode(errors="ignore").strip()
            except Exception:
                break
            if not line:
                continue
            if line.startswith("D,"):
                p = line.split(",")
                if len(p) == 9:
                    f = int(p[8])
                    self.status = {"front": p[1], "right": p[2], "back": p[3], "left": p[4],
                                   "vx": p[5], "vy": p[6], "w": p[7],
                                   "blocked": "".join(n for n, b in zip("FRBL", (1, 2, 4, 8)) if f & b),
                                   "motors_on": bool(f & 16), "switch_on": bool(f & 32), "timeout": bool(f & 64)}
            else:
                print(f"\n[arduino] {line}")

    def send(self, text):
        if self.dry:
            return
        self.ser.write((text + "\n").encode())

    def drive(self, vx, vy, w=0.0):
        self.send(f"V {vx:.0f} {vy:.0f} {w:.0f}")

    def stop(self):
        self.send("S")

    def close(self):
        if self.ser:
            self.stop()
            time.sleep(0.3)
            s, self.ser = self.ser, None
            s.close()

    def status_text(self):
        s = self.status
        if self.dry or not s:
            return ""
        dist = lambda v: {"-1": "NO-PING", "-2": "ECHO-LOOSE"}.get(v, f"{v}cm")
        txt = (f"arduino speed vx {s['vx']} vy {s['vy']} w {s['w']} | "
               f"F {dist(s['front'])} R {dist(s['right'])} B {dist(s['back'])} L {dist(s['left'])}")
        if s["blocked"]:
            txt += f" BLOCKED:{s['blocked']}"
        if not s["switch_on"]:
            txt += " SWITCH-OFF"
        return txt


# ----------------------------------------------------------------------------- fish -> car
def image_to_car(ix, iy):
    """Image vector (x right, y down) -> car vector (x right, y forward), with camera rotation/mirror."""
    x, y = ix, -iy
    if cfg.CAMERA_MIRROR:
        x = -x
    a = math.radians(cfg.CAMERA_ROTATION_DEG)
    return x * math.cos(a) - y * math.sin(a), x * math.sin(a) + y * math.cos(a)


def fish_to_command(fish):
    """Return the wanted car (vx, vy) in mm/s for one fish."""
    if fish["speed"] < cfg.MIN_FISH_SPEED or fish["direction"] == "Stationary":
        return 0.0, 0.0
    if cfg.FISH_MODE == "direction":
        ux, uy = image_to_car(*DIR_VEC[fish["direction"]])
        return ux * cfg.CAR_SPEED, uy * cfg.CAR_SPEED
    vx, vy = image_to_car(fish["vx"] * cfg.FOLLOW_GAIN, fish["vy"] * cfg.FOLLOW_GAIN)
    mag = math.hypot(vx, vy)
    if mag > cfg.CAR_SPEED:
        vx, vy = vx * cfg.CAR_SPEED / mag, vy * cfg.CAR_SPEED / mag
    return vx, vy


def run_fish(car, max_seconds=0):
    end = time.time() + max_seconds if max_seconds else None
    sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    sock.bind(("127.0.0.1", cfg.UDP_PORT))
    sock.settimeout(cfg.SEND_INTERVAL)
    print(f"[bridge] Waiting for fish data on udp port {cfg.UDP_PORT}. Start tracker.py now.")
    print(f"[bridge] Mode: {cfg.FISH_MODE}, max speed {cfg.CAR_SPEED} mm/s. Ctrl+C to stop.")
    want = (0.0, 0.0)
    cmd = [0.0, 0.0]
    last_fish = 0.0
    last_send = 0.0
    fish_txt = "waiting for tracker"
    while end is None or time.time() < end:
        try:
            data, _ = sock.recvfrom(65535)
            msg = json.loads(data)
            fish = msg.get("fish", [])
            if fish:
                f = max(fish, key=lambda f: f["speed"]) if len(fish) > 1 else fish[0]
                want = fish_to_command(f)
                last_fish = time.time()
                fish_txt = f"fish #{f['id']} {f['direction']:<10} {f['speed']:5.0f}px/s"
            else:
                fish_txt = "no fish"
        except socket.timeout:
            pass
        except (ValueError, KeyError):
            continue
        if time.time() - last_fish > cfg.FISH_LOST_STOP_S:
            want = (0.0, 0.0)
            if fish_txt.startswith("fish"):
                fish_txt = "fish lost"
        now = time.time()
        if now - last_send >= cfg.SEND_INTERVAL:
            # gentle smoothing on top of the Arduino's S-curve ramps
            cmd[0] += (want[0] - cmd[0]) * cfg.SMOOTHING
            cmd[1] += (want[1] - cmd[1]) * cfg.SMOOTHING
            if abs(cmd[0]) < 2 and want[0] == 0: cmd[0] = 0.0
            if abs(cmd[1]) < 2 and want[1] == 0: cmd[1] = 0.0
            car.drive(cmd[0], cmd[1], 0)
            last_send = now
            print(f"\r{fish_txt:<36} -> car vx {cmd[0]:+5.0f} vy {cmd[1]:+5.0f} mm/s  {car.status_text():<45}",
                  end="", flush=True)


# ----------------------------------------------------------------------------- manual & test
def get_key():
    """Non-blocking key read (Windows)."""
    import msvcrt
    if msvcrt.kbhit():
        k = msvcrt.getwch()
        if k in ("\x00", "\xe0"):   # arrow keys
            return {"H": "w", "P": "s", "K": "a", "M": "d"}.get(msvcrt.getwch(), "")
        return k.lower()
    return ""


def run_manual(car):
    print("Keyboard driving:  W/S forward/back   A/D left/right (sideways)   Q/E turn   SPACE stop   X quit")
    print("Keep pressing (or hold) a key; the car stops ~0.4 s after you let go.")
    print("CLICK INSIDE THIS WINDOW first, so it receives your key presses.")
    vx = vy = w = 0.0
    last_key = 0.0
    shown_key = "none yet"
    while True:
        k = get_key()
        if k:
            last_key = time.time()
            shown_key = {" ": "SPACE"}.get(k, k.upper())
            vx = vy = w = 0.0
            if k == "w": vy = cfg.MANUAL_SPEED
            elif k == "s": vy = -cfg.MANUAL_SPEED
            elif k == "a": vx = -cfg.MANUAL_SPEED
            elif k == "d": vx = cfg.MANUAL_SPEED
            elif k == "q": w = cfg.MANUAL_TURN
            elif k == "e": w = -cfg.MANUAL_TURN
            elif k == "x": return
        if time.time() - last_key > 0.4:
            vx = vy = w = 0.0
        car.drive(vx, vy, w)
        print(f"\rkey {shown_key:<8} sent vx {vx:+4.0f} vy {vy:+4.0f} w {w:+3.0f}   {car.status_text():<60}",
              end="", flush=True)
        time.sleep(cfg.SEND_INTERVAL)


def run_test(car):
    names = ["Front-Left", "Front-Right", "Back-Right", "Back-Left"]
    print("MOTOR TEST - lift the car so the wheels do not touch the ground!")
    print("Each wheel turns for 2 seconds. It must turn so it would push the car COUNTER-CLOCKWISE")
    print("(turning LEFT, seen from above). If a wheel turns the other way, set INVERT for it to true in config.h.")
    for i, n in enumerate(names):
        input(f"\nPress ENTER to test motor {i} ({n}) ...")
        car.send(f"T {i}")
        time.sleep(2.5)
    print("\nNow the whole car: it should turn LEFT (counter-clockwise) slowly for 2 seconds.")
    input("Press ENTER ...")
    t = time.time()
    while time.time() - t < 2:
        car.drive(0, 0, 30)
        time.sleep(0.1)
    car.stop()
    print("Done. If every wheel was correct, the car is ready.")


# ----------------------------------------------------------------------------- main
def main():
    ap = argparse.ArgumentParser(description="Fish tracker -> omni car bridge")
    ap.add_argument("--port", help="serial port, e.g. COM7 (default: auto)")
    ap.add_argument("--manual", action="store_true", help="drive with the keyboard")
    ap.add_argument("--test", action="store_true", help="motor direction test")
    ap.add_argument("--mode", choices=["direction", "follow"], help="override FISH_MODE")
    ap.add_argument("--speed", type=float, help="override CAR_SPEED (mm/s)")
    ap.add_argument("--list-ports", action="store_true", help="show serial ports and exit")
    ap.add_argument("--dry-run", action="store_true", help="no Arduino, print only")
    ap.add_argument("--max-seconds", type=float, default=0, help="fish mode: stop after N seconds (0 = forever)")
    args = ap.parse_args()

    if args.list_ports:
        for p in list_ports():
            tag = KNOWN_USB_IDS.get(p.vid, "")
            print(f"{p.device}: {p.description} {'<- ' + tag if tag else ''}")
        return
    if args.mode: cfg.FISH_MODE = args.mode
    if args.speed: cfg.CAR_SPEED = args.speed

    car = Car(args.port, args.dry_run)
    try:
        if args.test:
            run_test(car)
        elif args.manual:
            run_manual(car)
        else:
            run_fish(car, args.max_seconds)
    except KeyboardInterrupt:
        pass
    finally:
        print("\n[car] Stopping")
        car.close()


if __name__ == "__main__":
    main()
