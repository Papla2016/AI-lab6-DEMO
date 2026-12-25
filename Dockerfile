FROM python:3.12-slim@sha256:df5f432ededef71dda688441d1e57f631b2427541ac6cce5cf65da41745d3f76
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1
WORKDIR /app
COPY requirements.txt .
RUN --mount=type=secret,id=ca_bundle \
    if [ -f /run/secrets/ca_bundle ]; then export PIP_CERT=/run/secrets/ca_bundle; fi && \
    pip install --no-cache-dir --disable-pip-version-check -r requirements.txt && pip check
RUN mkdir /data && chown 10001:10001 /data
COPY --chown=10001:10001 . .
USER 10001:10001
CMD ["python", "-m", "checks.start_demo"]
