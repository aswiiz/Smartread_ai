# Smart Read AI for a blind reader

## Setup (done once by a sighted helper)
1. Install Tesseract OCR in `C:\Program Files\Tesseract-OCR`.
2. Double-click `install.bat`.
3. Run `.venv\Scripts\python diagnose.py`, then set `CAMERA_INDEX` in `.env` to the USB camera.
4. Double-click `start.bat` and test a page.
5. Run `.venv\Scripts\python autostart.py`.
6. Turn on automatic Windows sign-in and stop the PC from sleeping.

## Daily use
Switch on the computer, wait for the voice, place the book, hold still, listen, turn the page.

## Notes
- No browser or localhost is needed. The old web page is still available with `start_web.bat`.
- Without internet, the computer's own voice is used. Malayalam and Hindi need an installed Windows voice.
- Errors are written to `reader.log`.
