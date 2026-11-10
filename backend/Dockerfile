FROM python:3.11-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1

WORKDIR /app

ARG INSTALL_OCR=false

RUN apt-get update && apt-get install -y --no-install-recommends \
    libpq-dev \
    gcc \
    libgl1 \
    libglib2.0-0 \
    libgomp1 \
    && rm -rf /var/lib/apt/lists/*

COPY ml /app/ml
COPY backend /app/backend

RUN pip install --upgrade pip && \
    if [ "$INSTALL_OCR" = "true" ]; then pip install -e "/app/ml[ocr]"; else pip install -e /app/ml; fi && \
    pip install -e /app/backend

RUN useradd --create-home --shell /bin/bash drapeai && \
    chown -R drapeai:drapeai /app

USER drapeai
WORKDIR /app/backend

EXPOSE 8000
CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000"]
