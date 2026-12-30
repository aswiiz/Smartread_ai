# Smart Read AI — Reference-Matched Minimal UI

This frontend follows the supplied reference image's light mint/white background, deep-green panel headers, green borders, rounded two-column cards, centered title, and compact footer.

## UI contents
- One live USB camera feed panel.
- One recognized OCR text panel.
- No login, records, settings, play/stop buttons, mock image, sample OCR content, or fake status data.

## Django integration
1. Copy `templates/index.html` into the Django templates directory.
2. Copy `static/` into the Django static directory.
3. Ensure `django.contrib.staticfiles` is enabled and `STATIC_URL` is configured.
4. Render `index.html` from the home view.
5. Provide `/camera/stream/` as an MJPEG stream from the backend's shared OpenCV CameraManager.
6. Provide `/ws/reader/` and send `ocr_result` events containing `data.text` and optional `data.language`.

The frontend intentionally does not open the USB camera with browser `getUserMedia()`. The Django backend must run on the computer connected to the USB camera. Camera and OCR content will remain empty until real backend data arrives.
