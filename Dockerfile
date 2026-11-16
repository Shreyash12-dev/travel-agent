# One image for the API and the worker (Backend Guide section 14).
#   docker compose up -d worker            the arq worker (retention jobs)
#   docker build -t travel-agent .         the image alone
# Settings come from the environment (docker-compose.yml); .env is never copied in.
FROM python:3.11-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1

WORKDIR /app
COPY requirements.txt .
RUN python -m pip install -r requirements.txt

COPY alembic.ini .
COPY app ./app
COPY contracts ./contracts
COPY scripts ./scripts

RUN useradd --create-home --uid 10001 travel && mkdir -p /app/voice_uploads \
    && chown travel /app/voice_uploads
USER travel

CMD ["python", "-m", "uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000"]
