# Smart Read AI: integration report

Scope: the three modules named in the master brief (frontend, backend, AI engine), integrated into one
Django project. This report separates what was run from what was not.

## 1. Analysis (what was found before changes)

| Area | Finding | Resolution |
|---|---|---|
| Backend `reader/adapters.py` (`agent3` mode) | Written against an assumed contract ("please confirm"). The engine's real API returns dicts with `success`/`error`, needs `output_dir`, and is stateful per camera. | Rewritten. Engine is called through `reader/local_ai.py`. Mode renamed `agent3` → `local`. |
| Camera loop | Used a heuristic page detector; in `agent3` mode `check_blur` returned a dict, always truthy, so OCR never ran. | Loop now uses the engine's `PageTransitionDetector` in every mode. OCR runs only on a still, sharp, well-lit, new page. |
| Duplicate prevention | Text-only comparison within one run; lost on Stop/Start. | Engine `PageHistory` (text + visual + numbers), keyed by session, cleared at logout. |
| Quality events | Frontend expected `image_quality.message`; backend never sent it. | Sent now, with a plain-language hint. |
| TTS | Long text not split; Sarvam rejects >2500 chars; Indic was first in provider order. | Chunked and joined (WAV re-framed, MP3 concatenated). Edge is first. |
| Voice catalogue | Showed cloud list even in local mode. Unverified voices were blocked from selection. | Local mode shows the engine's catalogue. Unverified voices are selectable and marked "not tested yet". |
| `.env` in upload | Contained populated secret values. | Replaced with a secret-free copy. **Rotate the exposed keys.** |
| OpenCV packages | `opencv-python` (GUI) and the engine's `opencv-python-headless` both provide `cv2`. | Headless only. |
| Frontend | Uploaded `reading.html` was a standalone demo; login/register were placeholders; 7 of 10 required pages missing. | Live reading served through Django. Home, upload, text, settings, about, FAQ, login, register built. |

## 2. Architecture as built

- Django 5.2, Channels 4, Daphne. SQLite by default; PostgreSQL via `DB_*` settings (not tested here).
- `services/` is the engine, unchanged. Only `reader/local_ai.py` and `reader/adapters.py` know its API.
- `AI_MODE`: `mock` (fake text and silent audio), `cloud` (cloud OCR and TTS), `local` (engine).
  Page tracking is the engine in every mode.
- One camera owner (`camera/manager.py`), one reading job per user, WebSocket `/ws/reader/`
  with the event names from the brief.

## 3. Verified in this build (run, not claimed)

Environment: Python 3.12.3, Django 5.2.20, Channels 4.3.2, OpenCV 5.1.0 (headless), NumPy 2.5.5,
Tesseract with English data only (versions as printed by the installed binary).

| Suite | Result |
|---|---|
| Django suite (`manage.py test tests`, mock mode) | 75 tests, OK. Includes the engine's 17 and the standalone camera tests. |
| Engine suite (`python -m unittest tests.test_engine`) | OK |
| Standalone camera tests (`python -m unittest tests.test_standalone`) | OK |
| Real Tesseract OCR through the bridge, synthetic printed pages | Both pages read correctly (~0.2 s) |
| Camera loop with fake camera | Two pages read once each; repeat frames of a page do not trigger OCR; blurred page gets a quality hint |
| Engine tracker with timestamps | Still page becomes a candidate only after ~3 s; moving frames never do; same page rejected after submit and after restart |
| WebSocket (Channels communicator) | Anonymous and wrong-origin connections refused; first events sent; invalid event and unknown session return errors |
| Pages through the test client | Login-gated pages redirect; login, wrong password, registration; banner in mock mode; endpoint validation |

## 4. Not verified (not run in this build)

- Real webcam: camera open, preview, unplug/replug, stop releases the light. Only the fake camera was tested.
- Live voices: Edge, Coqui/Indic, Sarvam produce audio. Here there is no network; the real Edge call failed cleanly.
- Malayalam and Hindi: no Tesseract `mal`/`hin` data and no EasyOCR in this environment. No pronunciation or OCR accuracy was measured.
- Voice quality: no listening tests. `verified` only means audio was produced.
- Cloud OCR: the Gemini, OpenAI and Hugging Face model names in settings are **not confirmed** to exist. Check them before use.
- Cloud TTS chunking: the join logic is tested with synthetic WAV and MP3-shaped bytes; real provider output is untested.
- PostgreSQL, concurrent users, long-running stability, network failure during reading.

## 5. Known limitations (carried over and new)

- One server process only (in-memory events and jobs), as before.
- Playback end is estimated from audio length; the browser does not report it.
- Reading order is top-to-bottom; multi-column pages can interleave.
- Thresholds (blur, brightness) are untuned for any real camera. Use `calibrate_blur`.
- The live reading page has no site navigation; use the browser's back button to return to the home page.
- Settings: clearing a voice choice needs the "Automatic" option saved explicitly, which the current API does not support (it keeps the previous value).
- Login has no rate limiting.
