import cv2
import numpy as np
from .preprocessing import to_gray, resize_width

def prepare(frame, cfg):
    return cv2.GaussianBlur(resize_width(to_gray(frame), cfg.motion_width), (5, 5), 0)

def changed_fraction(a, b, delta):
    if a.shape != b.shape:
        return 1.0
    return float(np.mean(cv2.absdiff(a, b) > delta))
