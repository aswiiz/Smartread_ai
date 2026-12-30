"""Run once (Windows): Smart Read AI then starts by itself whenever this user signs in."""
import os
from pathlib import Path

startup = Path(os.environ["APPDATA"]) / "Microsoft/Windows/Start Menu/Programs/Startup"
start = Path(__file__).resolve().parent / "start.bat"
(startup / "SmartReadAI.bat").write_text(f'@echo off\ncall "{start}"\n', encoding="mbcs")
print("Done. Restart the computer to test it.")
