@echo off
cd /d "%~dp0"
python -m venv .venv || exit /b 1
call .venv\Scripts\activate
python -m pip install --upgrade pip
pip install -r requirements.txt || exit /b 1
python manage.py migrate || exit /b 1
echo Done. Run: python manage.py check_ai
