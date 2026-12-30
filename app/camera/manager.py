"""The single owner of the USB camera. No Django imports, so it is testable alone."""
import atexit
import logging
import os
import threading
import time
from pathlib import Path

import cv2

log = logging.getLogger(__name__)
LOCK_PATH = Path(__file__).resolve().parents[1] / ".camera.lock"


class CameraBusy(Exception):
    pass


def find_camera(name):
    """Windows only: DirectShow index of the first camera whose name contains `name`."""
    try:
        import comtypes
        from pygrabber.dshow_graph import FilterGraph
    except ImportError:
        raise IOError("CAMERA_NAME needs pygrabber: pip install pygrabber")
    comtypes.CoInitialize()  # the capture runs in its own thread
    try:
        names = FilterGraph().get_input_devices()
    finally:
        comtypes.CoUninitialize()
    for i, found in enumerate(names):
        if name.lower() in found.lower():
            return i
    raise IOError(f"Camera '{name}' not found. Connected: {', '.join(names) or 'none'}")


class _Ready:
    """A capture that is already configured, so later set() calls must not change it."""
    def __init__(self, cap):
        self.isOpened, self.read, self.release = cap.isOpened, cap.read, cap.release

    def set(self, *_):
        return False


def open_camera(index, width, height, only_dshow=False, stop_event=None):
    """Tries each way of opening a camera until one delivers a real picture.

    Some USB cameras open but give no frames with one Windows driver or at a high
    resolution, although the Windows Camera app works. Returns (capture, description).
    """
    def _stopped():
        return stop_event is not None and stop_event.is_set()

    def _wait(seconds):
        if stop_event is not None:
            stop_event.wait(seconds)
        else:
            time.sleep(seconds)

    if os.name == "nt":
        backends = [("DirectShow", cv2.CAP_DSHOW)]
        if not only_dshow:  # other drivers may number the cameras differently
            backends += [("Media Foundation", cv2.CAP_MSMF)]
    else:
        backends = [("default", cv2.CAP_ANY)]
    opened_any = False
    for name, backend in backends:
        if _stopped():
            return None, ""
        # A camera that was just closed may refuse high resolution for a moment,
        # so ask for it twice before settling for less.
        for size in ((width, height), (width, height), (1280, 720), None):
            if _stopped():
                return None, ""
            cap = cv2.VideoCapture(index, backend)
            try:
                if cap.isOpened():
                    opened_any = True
                    if size:
                        cap.set(cv2.CAP_PROP_FOURCC, cv2.VideoWriter_fourcc(*"MJPG"))
                        cap.set(cv2.CAP_PROP_FRAME_WIDTH, size[0])
                        cap.set(cv2.CAP_PROP_FRAME_HEIGHT, size[1])
                    cap.set(cv2.CAP_PROP_AUTOFOCUS, 1)  # ignored by fixed-focus cameras
                    deadline = time.monotonic() + 4  # USB cameras can take seconds to start
                    while time.monotonic() < deadline and not _stopped():
                        good, frame = cap.read()
                        if good and frame is not None and frame.mean() > 5:  # not black
                            if size and frame.shape[1] < min(size[0], 1280):
                                break  # the camera ignored the size: try again
                            return cap, f"{name}, {frame.shape[1]}x{frame.shape[0]}"
                        _wait(0.05)
            except Exception:
                cap.release()
                raise
            cap.release()
            if _stopped():
                return None, ""
            _wait(1)
    return None, ("opened_no_frames" if opened_any else "not_found_or_busy")


def _default_capture(index, stop_event=None):
    name = os.environ.get("CAMERA_NAME", "").strip()
    if name and os.name == "nt":
        index = find_camera(name)  # never silently fall back to the laptop webcam
    cap, how = open_camera(index, int(os.environ.get("CAMERA_WIDTH") or 1280),
                           int(os.environ.get("CAMERA_HEIGHT") or 720),
                           only_dshow=bool(name), stop_event=stop_event)
    if cap is None:
        if how == "opened_no_frames":
            raise IOError(f"Camera {index} opened but delivered no frames. Close other camera apps.")
        raise IOError(f"Camera {index} not found or busy.")
    log.info("Opened camera index %s (%s)", index, how)
    return _Ready(cap)


class CameraManager:
    def __init__(self, index=0, width=1280, height=720, capture_factory=_default_capture,
                 lock_path=LOCK_PATH, retry_delay=2.0):
        self.index, self.width, self.height = index, width, height
        self._factory, self._lock_path, self._retry = capture_factory, lock_path, retry_delay
        self._lock = threading.RLock()
        self._thread = self._stop = self._lockfile = None
        self._frame, self._seq = None, 0
        self._mode = "usb"
        self.state, self.error, self.owner = "stopped", None, None
        self.frame_failures = 0
        self.busy_errors = 0
        self.reconnect_count = 0
        self.last_frame_at = None

    def _acquire_process_lock(self):
        """Stops a second server process from opening the same camera."""
        f = open(self._lock_path, "a+")
        try:
            if os.name == "nt":
                import msvcrt
                f.seek(0)
                msvcrt.locking(f.fileno(), msvcrt.LK_NBLCK, 1)
            else:
                import fcntl
                fcntl.flock(f, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except OSError:
            f.close()
            raise CameraBusy("Another process is using the camera.")
        return f

    def start(self, owner):
        with self._lock:
            if self.owner not in (None, owner):
                self.busy_errors += 1
                raise CameraBusy("The camera is in use by another user.")
            if self._mode == "browser" and self.owner == owner:
                return
            if self._thread and self._thread.is_alive():
                if self._stop.is_set():
                    self.busy_errors += 1
                    raise CameraBusy("The camera is still closing; try again shortly.")
                return
            self._mode = "usb"
            try:
                self._lockfile = self._acquire_process_lock()
            except CameraBusy:
                self.busy_errors += 1
                raise
            self.owner, self.state, self.error = owner, "starting", None
            self._stop = threading.Event()
            self._thread = threading.Thread(target=self._run, args=(self._stop, self._lockfile), daemon=True)
            self._thread.start()

    def push_frame(self, owner, frame):
        """Accept a frame pushed from the browser's getUserMedia() webcam."""
        thread = None
        with self._lock:
            if self.owner not in (None, owner):
                raise CameraBusy("The camera is in use by another user.")
            if self._mode != "browser":
                if self._stop:
                    self._stop.set()
                thread = self._thread
                self._mode = "browser"
            self.owner, self.state, self.error = owner, "connected", None
            self._frame, self._seq = frame, self._seq + 1
            self.last_frame_at = time.time()
        if thread and thread.is_alive():
            thread.join(2.0)
            with self._lock:
                if not thread.is_alive():
                    self._thread = None
                    self._stop = None
                    self._lockfile = None

    def stop(self, owner=None, timeout=3.0):
        """owner=None is for process shutdown only."""
        with self._lock:
            if owner is not None and self.owner not in (None, owner):
                raise CameraBusy("The camera is in use by another user.")
            thread = self._thread
            if self._stop:
                self._stop.set()
            self._mode = "usb"
            self.owner, self.state, self._frame = None, "stopped", None
        if thread:
            thread.join(timeout)
            with self._lock:
                if not thread.is_alive():
                    self._thread = None
                    self._stop = None
                    self._lockfile = None

    def _set(self, stop, state, error=None):
        with self._lock:
            if not stop.is_set():
                self.state, self.error = state, error
                if state != "connected":
                    self._frame = None

    def _run(self, stop, lockfile):
        cap, failures = None, 0
        try:
            while not stop.is_set():
                try:
                    if cap is None:
                        cap = (self._factory(self.index, stop_event=stop)
                               if self._factory is _default_capture else self._factory(self.index))
                        if stop.is_set():
                            break
                        if not cap.isOpened():
                            raise IOError("Could not open the camera.")
                        # MJPG lets most USB cameras deliver their full resolution
                        cap.set(cv2.CAP_PROP_FOURCC, cv2.VideoWriter_fourcc(*"MJPG"))
                        cap.set(cv2.CAP_PROP_FRAME_WIDTH, self.width)
                        cap.set(cv2.CAP_PROP_FRAME_HEIGHT, self.height)
                    good, frame = cap.read()
                    if good and frame is not None:
                        # Skip pure-black warmup/stalled frames; reconnect if camera stays black.
                        if frame.mean() <= 5:
                            failures += 1
                            if failures < 30:
                                stop.wait(0.05)
                                continue
                            raise IOError("Camera is delivering black frames.")
                        failures = 0
                        with self._lock:
                            if not stop.is_set():
                                self._frame, self._seq = frame, self._seq + 1
                                self.state, self.error = "connected", None
                                self.last_frame_at = time.time()
                        stop.wait(0.01)
                        continue
                    failures += 1
                    if failures < 10:
                        stop.wait(0.05)
                        continue
                    raise IOError("Camera disconnected.")
                except Exception as exc:
                    log.warning("Camera problem: %s", exc)
                    if cap is not None:
                        cap.release()
                        cap = None
                    failures = 0
                    with self._lock:
                        self.frame_failures += 1
                        self.reconnect_count += 1
                    self._set(stop, "reconnecting", str(exc))
                    stop.wait(self._retry)
        finally:
            if cap is not None:
                cap.release()
            try:
                if os.name == "nt":
                    import msvcrt
                    lockfile.seek(0)
                    msvcrt.locking(lockfile.fileno(), msvcrt.LK_UNLCK, 1)
                else:
                    import fcntl
                    fcntl.flock(lockfile, fcntl.LOCK_UN)
            except OSError:
                pass
            lockfile.close()

    def get_frame(self):
        with self._lock:
            return (None, self._seq) if self._frame is None else (self._frame.copy(), self._seq)

    def status(self):
        with self._lock:
            return {
                "state": self.state,
                "connected": self.state == "connected",
                "error": self.error,
                "in_use": self.owner is not None,
                "mode": self._mode,
                "index": self.index,
                "resolution": f"{self.width}x{self.height}",
                "frame_failures": self.frame_failures,
                "busy_errors": self.busy_errors,
                "reconnect_count": self.reconnect_count,
                "last_frame_at": self.last_frame_at,
            }


_instance = None
_instance_lock = threading.Lock()


def get_camera():
    global _instance
    with _instance_lock:
        if _instance is None:
            from django.conf import settings
            _instance = CameraManager(settings.CAMERA_INDEX, settings.CAMERA_WIDTH, settings.CAMERA_HEIGHT)
            atexit.register(_instance.stop)
        return _instance
