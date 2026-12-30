# Integration notes

The integration status, verified results and open items are in docs/INTEGRATION_REPORT.md.
HTTP routes: docs/API.md. WebSocket events: docs/WEBSOCKET.md.

Module boundaries:
- `services/`: the AI engine (page tracking, OCR, TTS), copied from the step 3 engine. Do not
  edit it from the Django side. Only `reader/local_ai.py` imports it.
- `reader/adapters.py`: chooses mock, cloud or local.
- `reader/manager.py`: owns the reading lifecycle and emits WebSocket events.
- `templates/` and `static/`: the pages. Templates here override the app-level ones.
