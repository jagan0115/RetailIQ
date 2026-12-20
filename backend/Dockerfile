FROM python:3.13-slim-bookworm

ENV PYTHONPATH=/srv/backend \
    PYTHONUNBUFFERED=1 \
    PYTHONDONTWRITEBYTECODE=1 \
    PIP_DISABLE_PIP_VERSION_CHECK=1 \
    OMP_NUM_THREADS=1 \
    OPENBLAS_NUM_THREADS=1
WORKDIR /srv
RUN apt-get update \
    && apt-get install -y --no-install-recommends ca-certificates libgomp1 \
    && rm -rf /var/lib/apt/lists/* \
    && useradd --uid 10001 --create-home --shell /usr/sbin/nologin retailiq \
    && install -d -o retailiq -g retailiq /srv/models /srv/data /srv/data/raw

COPY backend/requirements.lock /tmp/requirements.lock
# Preserve the pinned version but use the CPU build on Linux to omit CUDA.
RUN sed 's/^xgboost==/xgboost-cpu==/' /tmp/requirements.lock > /tmp/linux.lock \
    && python -m pip install --only-binary=:all: --no-cache-dir -r /tmp/linux.lock \
    && python -m pip check

COPY backend/ /srv/backend/
USER retailiq
EXPOSE 8000
CMD ["python", "-m", "uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000", "--workers", "1", "--no-access-log"]
