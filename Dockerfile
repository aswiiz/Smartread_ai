FROM python:3.11-slim
RUN apt-get update && apt-get install -y --no-install-recommends \
    tesseract-ocr tesseract-ocr-eng tesseract-ocr-mal tesseract-ocr-hin tesseract-ocr-osd libglib2.0-0 \
    && rm -rf /var/lib/apt/lists/*
WORKDIR /app
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt
COPY . .
RUN DJANGO_SECRET_KEY=build-only python manage.py collectstatic --noinput
CMD python manage.py migrate --noinput && python manage.py ensure_admin && daphne -b 0.0.0.0 -p ${PORT:-8000} project.asgi:application
