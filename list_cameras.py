"""Lists cameras and saves one photo from each, so you can find the USB camera.
Stop the server first, then run:  python list_cameras.py
"""
import os
import sys
import cv2
from app.camera.manager import LOCK_PATH

try:
    with open(LOCK_PATH, "a+") as f:
        if os.name == "nt":
            import msvcrt
            f.seek(0)
            msvcrt.locking(f.fileno(), msvcrt.LK_NBLCK, 1)
            msvcrt.locking(f.fileno(), msvcrt.LK_UNLCK, 1)
except OSError:
    print("Camera is currently in use by Smart Read AI server. Stop the server first.")
    sys.exit(1)

try:
    from pygrabber.dshow_graph import FilterGraph
    names = FilterGraph().get_input_devices()
except Exception:
    names = []

for i in range(max(5, len(names))):
    cap = cv2.VideoCapture(i, cv2.CAP_DSHOW) if os.name == "nt" else cv2.VideoCapture(i)
    good, frame = False, None
    try:
        if cap.isOpened():
            for _ in range(15):  # let exposure settle
                good, frame = cap.read()
    finally:
        cap.release()
    if good and frame is not None:
        cv2.imwrite(f"camera_{i}.jpg", frame)
        name = names[i] if i < len(names) else "unknown name"
        print(f"index {i}: {name} -> saved camera_{i}.jpg ({frame.shape[1]}x{frame.shape[0]})")
