"""Background keep-alive loop to prevent free-tier web hosts (e.g. Render) from sleeping."""
import logging
import sys
import threading
import time
import urllib.request
from django.conf import settings

log = logging.getLogger(__name__)
_lock = threading.Lock()
_started = False

_SKIP_COMMANDS = {
    "check",
    "collectstatic",
    "createsuperuser",
    "makemigrations",
    "migrate",
    "shell",
    "test",
}


def _should_skip() -> bool:
    if len(sys.argv) > 1 and sys.argv[1] in _SKIP_COMMANDS:
        return True
    return False


def _ping_loop(url: str, interval: int) -> None:
    # Wait briefly so the ASGI server finishes binding $PORT before the first ping.
    time.sleep(15)
    log.info("Keep-alive loop started: pinging %s every %ds", url, interval)
    while True:
        try:
            req = urllib.request.Request(
                url,
                headers={"User-Agent": "SmartReadAI-KeepAlive/1.0"},
                method="GET",
            )
            with urllib.request.urlopen(req, timeout=15) as resp:
                log.debug("Keep-alive ping %s -> %s", url, resp.status)
        except Exception as exc:
            log.warning("Keep-alive ping failed for %s: %s", url, exc)
        time.sleep(interval)


def start_keep_alive() -> None:
    """Start the daemon keep-alive thread once when enabled and a target URL is configured."""
    global _started
    if _should_skip() or not getattr(settings, "KEEP_ALIVE_ENABLED", False):
        return
    url = getattr(settings, "KEEP_ALIVE_URL", "").strip()
    if not url:
        return
    interval = int(getattr(settings, "KEEP_ALIVE_INTERVAL", 600))
    with _lock:
        if _started:
            return
        _started = True
        thread = threading.Thread(
            target=_ping_loop,
            args=(url, interval),
            name="keep-alive-loop",
            daemon=True,
        )
        thread.start()
