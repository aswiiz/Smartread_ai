from dataclasses import dataclass

@dataclass
class VisionConfig:
    blur_threshold: float = 100.0   # calibrate per camera
    analysis_width: int = 1000      # blur is measured at this width
    dark_mean: float = 50.0
    bright_mean: float = 235.0
    min_contrast: float = 30.0      # std-dev; high contrast overrides mean rules
    motion_width: int = 320
    pixel_delta: int = 25
    motion_fraction: float = 0.01
    stable_seconds: float = 3.0
    max_gap_seconds: float = 1.5    # longer sampling gap restarts the timer

@dataclass
class DedupConfig:
    strong_text: float = 0.92
    weak_text: float = 0.80
    visual_near: int = 10           # pHash Hamming bits (of 64)
    visual_only: int = 6
    unchanged_fraction: float = 0.02
    history_size: int = 20
