FROM python:3.12-slim

ARG VCS_REF=unknown

LABEL org.opencontainers.image.title="FinStream AI-SRE" \
      org.opencontainers.image.description="Guarded FinStream AI-SRE investigation service" \
      org.opencontainers.image.revision="${VCS_REF}" \
      org.opencontainers.image.source="https://github.com/10Goel/finstream"

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PYTHONPATH=/app \
    HOME=/home/finstream

RUN groupadd --gid 10001 finstream \
    && useradd \
       --uid 10001 \
       --gid 10001 \
       --create-home \
       --shell /usr/sbin/nologin \
       finstream

WORKDIR /app

COPY docker/ai-sre/requirements.lock /app/requirements.lock

RUN python -m pip install \
    --no-cache-dir \
    -r /app/requirements.lock

COPY --chown=10001:10001 services /app/services
COPY --chown=10001:10001 docs/runbooks /app/docs/runbooks

RUN mkdir -p /data \
    && chown 10001:10001 /data

USER 10001:10001

ENV FINSTREAM_REPOSITORY_ROOT=/app \
    FINSTREAM_AI_SRE_MEMORY_DB=/data/history.sqlite3 \
    FINSTREAM_KUBERNETES_NAMESPACE=finstream

EXPOSE 8010

CMD ["python", "-m", "uvicorn", \
     "services.ai_sre_agent.production:create_production_app", \
     "--factory", \
     "--host", "0.0.0.0", \
     "--port", "8010"]
