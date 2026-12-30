# HTTP API
Session-cookie auth. POSTs need header `X-CSRFToken` (value of the `csrftoken` cookie).
Success: `{"ok": true, "data": {...}}`. Failure: `{"ok": false, "error": {"code", "message"}}`.
Common: 401 not_authenticated, 403 csrf_failed, 405 method_not_allowed.

SESSION = `{"session_id","state","page_number","language","speed","volume"}`
CAMERA = `{"state","connected","error","in_use"}`

| Method, route | Request | Success | Errors |
|---|---|---|---|
| GET / | - | HTML dashboard | 302 to login |
| GET/POST /accounts/login/ | form username, password | HTML / 302 | 200 with form errors |
| GET/POST /accounts/register/ | form username, password1, password2 | HTML / 302 | 200 with form errors |
| POST /accounts/logout/ | - | 302 | |
| GET /api/camera/status/ | - | 200 CAMERA | |
| POST /api/camera/start/ | - | 202 CAMERA | 409 camera_busy |
| POST /api/camera/stop/ | - | 200 CAMERA (also stops reading) | 409 camera_busy |
| GET /camera/stream/ | - | multipart/x-mixed-replace; boundary=frame | 409, 429 |
| POST /api/reader/start/ | - | 202 SESSION | 409 camera_busy, busy |
| POST /api/reader/stop/ | - | 200 {session: SESSION or null}; deletes session audio | |
| POST /api/reader/pause/ , /resume/ | - | 200 SESSION | 409 not_reading |
| POST /api/reader/upload/ | multipart `image` (JPEG/PNG/WEBP, 8 MB) | 202 SESSION | 400, 409, 413, 415 |
| POST /api/reader/text/ | JSON {"text"} up to 5000 chars | 202 SESSION | 400, 409 |
| GET /api/sessions/current/ | - | 200 {session} | |
| GET/POST /api/preferences/ | JSON any of language(en,ml,hi), speed 0.5-2, volume 0-1, voices{lang:id} | 200 preferences | 400 |
| GET /api/voices/ | - | 200 {voices:[voice_id, language, locale, provider, display_name, requires_internet, offline_available, verified]} | |
| GET /api/audio/<token>/ | - | audio/mpeg or audio/wav | 404 |

The preview works in a logged-in browser through `<img src="/camera/stream/">`.
