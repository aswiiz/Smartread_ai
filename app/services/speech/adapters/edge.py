import asyncio, time
from concurrent.futures import ThreadPoolExecutor
from importlib.util import find_spec
from ..base import TTSAdapter

def _run(coro_fn):
    # A separate thread keeps this safe when the caller already runs an event loop.
    with ThreadPoolExecutor(1) as ex:
        return ex.submit(lambda: asyncio.run(coro_fn())).result()

class EdgeTTSAdapter(TTSAdapter):
    """Unofficial client for Microsoft's online speech service. Sends text off-device."""
    name = "edge-tts"
    def __init__(self, timeout=30, refresh_seconds=86400):
        self.timeout, self.refresh = timeout, refresh_seconds
        self._cache, self._at = None, 0.0

    def is_available(self):
        return find_spec("edge_tts") is not None

    def list_voices(self):
        if not self.is_available():
            return []
        if self._cache is None or time.monotonic() - self._at > self.refresh:
            import edge_tts
            raw = _run(lambda: asyncio.wait_for(edge_tts.list_voices(), self.timeout))
            self._cache = [{"voice_id": v["ShortName"], "language": v["Locale"].split("-")[0],
                            "locale": v["Locale"],
                            "display_name": f'{v["ShortName"]} ({v.get("Gender", "unspecified")})'}
                           for v in raw if v["Locale"] in ("en-IN", "ml-IN", "hi-IN")]
            self._at = time.monotonic()
        return self._cache

    def generate(self, text, language, voice_id, speed, output_path):
        import edge_tts
        rate = f"{round((speed - 1) * 100):+d}%"
        _run(lambda: asyncio.wait_for(
            edge_tts.Communicate(text, voice_id, rate=rate).save(str(output_path)), self.timeout))
