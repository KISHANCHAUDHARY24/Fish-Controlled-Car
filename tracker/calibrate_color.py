"""
Fish colour calibration.

1. Run:  python calibrate_color.py            (or --source 0 / 1 / demo)
2. CLICK ON YOUR FISH in the "Camera" window: the colour range is set from the clicked spot.
3. Fine-tune with the sliders until ONLY the fish is white in the "Mask" window
   (no shadow, no water, no gravel).
4. Press  r  to draw a box around the water/tank floor (removes reflections in the side glass),
   then ENTER to confirm (or c to cancel). Press  x  to remove the box.
5. Press  s  to save to config.py,  q  to quit.
"""
import argparse
import os
import re

import cv2
import numpy as np

import config
from tracker import FishTracker, open_source

WIN, MASK_WIN = "Camera (click on the fish)", "Mask (only the fish should be white)"
SLIDERS = [("H low", 179), ("S low", 255), ("V low", 255), ("H high", 179), ("S high", 255), ("V high", 255)]


def set_sliders(lo, hi):
    for (name, _), v in zip(SLIDERS, (*lo, *hi)):
        cv2.setTrackbarPos(name, MASK_WIN, int(v))


def get_sliders():
    vals = [cv2.getTrackbarPos(name, MASK_WIN) for name, _ in SLIDERS]
    return tuple(vals[:3]), tuple(vals[3:])


def save_to_config(lo, hi, roi):
    path = os.path.join(os.path.dirname(__file__), "config.py")
    with open(path, encoding="utf-8") as f:
        text = f.read()
    text = re.sub(r"^FISH_HSV_LOWER = .*$", f"FISH_HSV_LOWER = {tuple(lo)}", text, flags=re.M)
    text = re.sub(r"^FISH_HSV_UPPER = .*$", f"FISH_HSV_UPPER = {tuple(hi)}", text, flags=re.M)
    text = re.sub(r"^ROI = .*$", f"ROI = {tuple(roi) if roi else None}", text, flags=re.M)
    with open(path, "w", encoding="utf-8") as f:
        f.write(text)
    print(f"[saved] FISH_HSV_LOWER = {lo}, FISH_HSV_UPPER = {hi}, ROI = {roi} -> {path}")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--source", default=config.CAMERA_SOURCE)
    args = ap.parse_args()
    cap = open_source(args.source)

    cv2.namedWindow(WIN)
    cv2.namedWindow(MASK_WIN)
    for name, maxv in SLIDERS:
        cv2.createTrackbar(name, MASK_WIN, 0, maxv, lambda v: None)
    set_sliders(config.FISH_HSV_LOWER, config.FISH_HSV_UPPER)

    state = {"hsv": None, "roi": config.ROI}

    def on_click(event, x, y, flags, param):
        if event != cv2.EVENT_LBUTTONDOWN or state["hsv"] is None:
            return
        patch = state["hsv"][max(0, y - 4):y + 5, max(0, x - 4):x + 5].reshape(-1, 3)
        h, s, v = np.median(patch, axis=0).astype(int)
        lo = (max(0, h - 10), max(50, s - 90), max(50, v - 90))
        hi = (min(179, h + 10), 255, 255)
        print(f"[click] fish colour H={h} S={s} V={v} -> range {lo} .. {hi}")
        set_sliders(lo, hi)

    cv2.setMouseCallback(WIN, on_click)
    print(__doc__)

    while True:
        ok, frame = cap.read()
        if not ok:
            break
        h = int(frame.shape[0] * config.FRAME_WIDTH / frame.shape[1])
        frame = cv2.resize(frame, (config.FRAME_WIDTH, h))
        blur = cv2.GaussianBlur(frame, (5, 5), 0)
        state["hsv"] = cv2.cvtColor(blur, cv2.COLOR_BGR2HSV)

        config.FISH_HSV_LOWER, config.FISH_HSV_UPPER = get_sliders()
        mask = FishTracker.color_mask(blur)
        clean = frame.copy()
        if state["roi"]:
            x, y, w, hh = state["roi"]
            keep = np.zeros_like(mask)
            keep[y:y + hh, x:x + w] = 255
            mask = cv2.bitwise_and(mask, keep)
            cv2.rectangle(frame, (x, y), (x + w, y + hh), (255, 0, 0), 2)

        # show detected blobs on the camera view
        contours, _ = cv2.findContours(mask, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)
        for c in contours:
            a = cv2.contourArea(c)
            if a > config.MIN_AREA:
                x, y, w, hh = cv2.boundingRect(c)
                cv2.rectangle(frame, (x, y), (x + w, y + hh), (0, 255, 0), 2)
                cv2.putText(frame, f"{int(a)}px", (x, y - 5), cv2.FONT_HERSHEY_SIMPLEX, 0.45, (0, 255, 0), 1)
        cv2.putText(frame, "click fish | r = tank box | s = save | q = quit", (10, 20),
                    cv2.FONT_HERSHEY_SIMPLEX, 0.55, (255, 255, 255), 2)
        cv2.imshow(WIN, frame)
        cv2.imshow(MASK_WIN, mask)

        key = cv2.waitKey(1) & 0xFF
        if key == ord("r"):
            box = cv2.selectROI(WIN, clean, showCrosshair=False)
            cv2.setMouseCallback(WIN, on_click)       # selectROI replaces the click handler
            if box[2] > 10 and box[3] > 10:
                state["roi"] = tuple(int(v) for v in box)
                print(f"[roi] tank area set to {state['roi']}")
        elif key == ord("x"):
            state["roi"] = None
            print("[roi] removed")
        elif key == ord("s"):
            save_to_config(*get_sliders(), state["roi"])
        elif key == ord("q"):
            break
    cap.release()
    cv2.destroyAllWindows()


if __name__ == "__main__":
    main()
