# Build context: repository root.
FROM python:3.12-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1 \
    DATA_DIR=/app/builders-day-rio/mobilidade \
    PORT=8001

WORKDIR /app
COPY monitor_rt/requirements.txt /app/monitor_rt/requirements.txt
RUN pip install -r monitor_rt/requirements.txt

# Includes the checked-out data submodule and future integrated application modules.
# Secrets, local databases and host-generated caches are excluded by .dockerignore.
COPY . /app
RUN python -m infra.preparar_cache

RUN groupadd --gid 10001 app \
    && useradd --uid 10001 --gid app --no-create-home app \
    && mkdir -p /app/runtime \
    && chown -R app:app /app
USER app

EXPOSE 8001
HEALTHCHECK --interval=30s --timeout=10s --start-period=60s --retries=3 \
    CMD python /app/infra/healthcheck.py
CMD ["sh", "/app/infra/iniciar.sh"]
