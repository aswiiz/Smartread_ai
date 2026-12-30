import tempfile, time, unittest
from pathlib import Path
from unittest import mock

import numpy as np
from app.camera.manager import CameraBusy, CameraManager


class FakeCapture:
    def __init__(self, opened=True):
        self.opened, self.failing, self.released = opened, False, False

    def isOpened(self): return self.opened
    def set(self, *a): return True
    def release(self): self.released = True

    def read(self):
        return (False, None) if self.failing else (True, np.full((4, 4, 3), 128, np.uint8))


def wait_for(check, timeout=3):
    end = time.time() + timeout
    while time.time() < end:
        if check():
            return True
        time.sleep(0.02)
    return False


class CameraTests(unittest.TestCase):
    def make(self, opened=True):
        self.caps = []
        def factory(index):
            self.caps.append(FakeCapture(opened))
            return self.caps[-1]
        tmp = tempfile.TemporaryDirectory()
        cam = CameraManager(capture_factory=factory, lock_path=Path(tmp.name) / "l", retry_delay=0.05)
        self.addCleanup(tmp.cleanup)
        self.addCleanup(cam.stop)
        return cam

    def test_single_capture_and_release(self):
        cam = self.make()
        cam.start(1)
        cam.start(1)
        self.assertTrue(wait_for(lambda: cam.status()["connected"]))
        self.assertEqual(len(self.caps), 1)
        cam.stop(1)
        self.assertTrue(self.caps[0].released)

    def test_other_user_blocked(self):
        cam = self.make()
        cam.start(1)
        self.assertRaises(CameraBusy, cam.start, 2)
        self.assertRaises(CameraBusy, cam.stop, 2)

    def test_second_manager_blocked(self):
        cam = self.make()
        cam.start(1)
        other = CameraManager(capture_factory=lambda i: FakeCapture(), lock_path=cam._lock_path)
        self.assertRaises(CameraBusy, other.start, 1)

    def test_unavailable(self):
        cam = self.make(opened=False)
        cam.start(1)
        self.assertTrue(wait_for(lambda: cam.state == "reconnecting"))
        self.assertIsNone(cam.get_frame()[0])

    def test_reconnects(self):
        cam = self.make()
        cam.start(1)
        self.assertTrue(wait_for(lambda: cam.status()["connected"]))
        self.caps[0].failing = True
        self.assertTrue(wait_for(lambda: cam.status()["state"] == "reconnecting"))
        self.assertTrue(wait_for(lambda: len(self.caps) > 1 and cam.status()["connected"]))
        self.assertTrue(self.caps[0].released)

    def test_release_allows_new_owner_and_new_manager(self):
        cam = self.make()
        cam.start(1)
        self.assertTrue(wait_for(lambda: cam.status()["connected"]))
        cam.stop(1)
        self.assertEqual(cam.status()["state"], "stopped")
        self.assertFalse(cam.status()["in_use"])
        # Same manager can be acquired by another user after release
        cam.start(2)
        self.assertTrue(wait_for(lambda: cam.status()["connected"]))
        cam.stop(2)
        # Another manager sharing the same lock_path can acquire after release
        other = CameraManager(capture_factory=lambda i: FakeCapture(), lock_path=cam._lock_path, retry_delay=0.05)
        self.addCleanup(other.stop)
        other.start(1)
        self.assertTrue(wait_for(lambda: other.status()["connected"]))
        other.stop(1)

    def test_factory_error_sets_reconnecting_and_recovers(self):
        attempts = {"n": 0}
        caps = []

        def flaky_factory(index):
            attempts["n"] += 1
            if attempts["n"] == 1:
                raise IOError("Permission denied or device busy")
            cap = FakeCapture()
            caps.append(cap)
            return cap

        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        cam = CameraManager(capture_factory=flaky_factory, lock_path=Path(tmp.name) / "l", retry_delay=0.05)
        self.addCleanup(cam.stop)
        cam.start(1)
        self.assertTrue(wait_for(lambda: cam.status()["state"] == "reconnecting"))
        self.assertFalse(cam.status()["connected"])
        self.assertIn("Permission denied", cam.status()["error"] or "")
        self.assertTrue(wait_for(lambda: cam.status()["connected"]))
        self.assertEqual(len(caps), 1)

    def test_singleton_get_camera_returns_same_instance(self):
        from app.camera import manager as cam_mgr
        self.assertIs(cam_mgr.get_camera(), cam_mgr.get_camera())

    def test_black_frames_trigger_reconnect(self):
        class BlackThenGood(FakeCapture):
            def __init__(self, black=True):
                super().__init__(opened=True)
                self.black = black

            def read(self):
                val = 0 if self.black else 128
                return True, np.full((4, 4, 3), val, np.uint8)

        caps = []
        def factory(index):
            cap = BlackThenGood(black=(len(caps) == 0))
            caps.append(cap)
            return cap

        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        cam = CameraManager(capture_factory=factory, lock_path=Path(tmp.name) / "l", retry_delay=0.05)
        self.addCleanup(cam.stop)
        cam.start(1)
        self.assertTrue(wait_for(lambda: len(caps) > 1 and cam.status()["connected"], timeout=5))
        self.assertGreater(cam.get_frame()[0].mean(), 5)

    def test_browser_push_frame_switches_mode_and_serves_frame(self):
        cam = self.make(opened=False)
        cam.start(1)
        self.assertTrue(wait_for(lambda: cam.state == "reconnecting"))
        frame = np.full((10, 10, 3), 200, np.uint8)
        cam.push_frame(1, frame)
        status = cam.status()
        self.assertTrue(status["connected"])
        self.assertEqual(status["mode"], "browser")
        got, seq = cam.get_frame()
        self.assertEqual(got.shape, (10, 10, 3))
        self.assertGreater(seq, 0)
        self.assertRaises(CameraBusy, cam.push_frame, 2, frame)
