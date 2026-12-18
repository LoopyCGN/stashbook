FROM python:3.13-slim-bookworm

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1

WORKDIR /app

COPY requirements.txt ./
RUN python -m pip install --no-cache-dir --disable-pip-version-check -r requirements.txt \
    && groupadd --gid 10001 stashbook \
    && useradd --uid 10001 --gid 10001 --create-home --no-log-init stashbook \
    && mkdir -p /app/instance \
    && chown 10001:10001 /app/instance

COPY LICENSE *.py ./
COPY custom_components/ ./custom_components/
COPY i18n/ ./i18n/
COPY templates/ ./templates/
COPY static/ ./static/
COPY data/ ./data/

USER 10001:10001

EXPOSE 8080

HEALTHCHECK --interval=30s --timeout=5s --start-period=10s --retries=3 \
    CMD python -c "import urllib.request; urllib.request.urlopen('http://127.0.0.1:8080/', timeout=3)"

CMD ["waitress-serve", "--listen=0.0.0.0:8080", "--call", "app:create_app"]
