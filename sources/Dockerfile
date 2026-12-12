FROM python:3.12-slim

WORKDIR /app

COPY src/requirements.txt .
# pip is left unpinned on purpose: always take the latest security fixes.
# hadolint ignore=DL3013
RUN pip install --no-cache-dir --upgrade pip && \
    pip install --no-cache-dir -r requirements.txt

COPY src/ src/
COPY scripts/ scripts/
COPY templates/ templates/
COPY alembic.ini entrypoint.sh ./

RUN chmod +x entrypoint.sh && \
    useradd --uid 65532 --no-create-home --shell /usr/sbin/nologin app

ENV PYTHONUNBUFFERED=1 \
    PYTHONDONTWRITEBYTECODE=1 \
    PYTHONPATH=/app/src

# config.yaml is bind-mounted 0600 and owned by this uid (see the Ansible role).
USER 65532

EXPOSE 8999

ENTRYPOINT ["./entrypoint.sh"]
