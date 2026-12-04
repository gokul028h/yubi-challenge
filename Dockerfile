# Multi-platform official image index, resolved and verified from Docker Hub.
FROM python:3.12.12-slim-bookworm@sha256:593bd06efe90efa80dc4eee3948be7c0fde4134606dd40d8dd8dbcade98e669c
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 PYTHONPATH=/app
WORKDIR /app
ARG SOURCE_REVISION=development
LABEL org.opencontainers.image.source="https://github.com/gokul028h/yubi-challenge" \
      org.opencontainers.image.revision="${SOURCE_REVISION}" \
      org.opencontainers.image.description="Deterministic voice-agent safety audit demo"
COPY src/ src/
COPY tests/ tests/
COPY examples/ examples/
COPY policies/ policies/
COPY data/ data/
COPY policy.json run.py bench.py pyproject.toml ./
# Fail the build if invariant or CLI regression tests fail.
RUN python -m unittest discover -s tests -v \
    && mkdir /data && chown 10001:10001 /data
USER 10001:10001
WORKDIR /data
ENTRYPOINT ["python", "/app/run.py"]
CMD ["--demo"]
