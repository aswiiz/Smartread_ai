# WebSocket /ws/reader/
Needs a logged-in session cookie and an allowed Origin (DJANGO_ALLOWED_HOSTS).
Anonymous connections are closed. Envelope: `{"event","session_id","data"}`.
On connect the server sends camera_status and reading_status with your session_id.

## Client to server
| event | data |
|---|---|
| start_reading (session_id may be null) | {} |
| stop_reading, pause_reading, resume_reading | {} |
| set_language | {"language":"ml"} |
| set_speed | {"speed":1.25} |
| set_volume | {"volume":0.8} |

A session stays current after Stop and ends at logout.

## Server to client
| event | data |
|---|---|
| camera_status | state, connected, error, in_use |
| capture_status | status: captured, duplicate, no_text |
| image_quality | blurry, brightness_ok |
| ocr_started, tts_started | {} |
| ocr_result | text, language, confidence (may be null), provider, page_number |
| audio_ready | audio_url, language, provider, voice_id, duration |
| reading_status | state, volume |
| page_changed | page_number |
| error | code, message |
