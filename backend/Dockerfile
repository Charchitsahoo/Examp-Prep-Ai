FROM python:3.14-slim

# OpenCV (used by the OCR engine) and ONNX Runtime need these system libraries.
RUN apt-get update \
    && apt-get install -y --no-install-recommends libgl1 libglib2.0-0 libgomp1 \
    && rm -rf /var/lib/apt/lists/*

WORKDIR /app
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

COPY alembic.ini .
COPY alembic ./alembic
COPY app ./app

# A fixed user id, so the host's data folders can be given to it.
RUN useradd --create-home --uid 1000 appuser && mkdir -p data/uploads data/models \
    && chown -R appuser data
USER appuser

EXPOSE 8000
# One worker process: the job queue and the models live inside it.
ENV MALLOC_ARENA_MAX=2
CMD ["sh", "-c", "alembic upgrade head && exec uvicorn app.main:app --host 0.0.0.0 --port ${PORT:-8000} --workers 1"]
