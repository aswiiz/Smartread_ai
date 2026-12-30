"""Starts Smart Read AI with no key presses: server first, then the browser with sound allowed."""
import os
import subprocess
import sys
import time
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parent
URL = "http://127.0.0.1:8000/"


def server_up():
    try:
        urllib.request.urlopen(URL, timeout=2)
        return True
    except OSError:
        return False


def find_browser():
    for base in ("PROGRAMFILES(X86)", "PROGRAMFILES", "LOCALAPPDATA"):
        for tail in ("Microsoft/Edge/Application/msedge.exe", "Google/Chrome/Application/chrome.exe"):
            path = Path(os.environ.get(base, "missing")) / tail
            if path.is_file():
                return str(path)
    return None


def main():
    server = None
    if not server_up():
        subprocess.run([sys.executable, "manage.py", "migrate", "--noinput"], cwd=ROOT, check=True)
    while True:
        if not server_up() and (server is None or server.poll() is not None):
            server = subprocess.Popen(
                [sys.executable, "manage.py", "runserver", "127.0.0.1:8000", "--noreload"], cwd=ROOT)
            for _ in range(60):
                if server_up():
                    break
                time.sleep(1)
            if "--no-browser" not in sys.argv and not getattr(main, "opened", False) and server_up():
                browser = find_browser()
                if browser:
                    # A separate profile makes sure the sound setting applies.
                    subprocess.Popen([browser, "--autoplay-policy=no-user-gesture-required",
                                      f"--user-data-dir={ROOT / 'browser_profile'}",
                                      "--no-first-run", "--start-maximized", f"--app={URL}"])
                    main.opened = True
                else:
                    print("Install Microsoft Edge or Google Chrome.")
        time.sleep(5)  # restart the server if it ever stops


if __name__ == "__main__":
    main()
