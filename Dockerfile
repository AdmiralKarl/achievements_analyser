# One image for web app, worker, beat and migrations; each service sets its own command.

FROM node:22-slim AS frontend
WORKDIR /frontend
COPY frontend/package.json frontend/package-lock.json ./
RUN npm ci
COPY frontend/ ./
RUN npm run build

# Only the wheel leaves this stage: no source tree and no build tools in the final image
FROM python:3.15-slim AS wheel
WORKDIR /build
COPY pyproject.toml ./
COPY achievements_analyser/ achievements_analyser/
RUN pip wheel --no-cache-dir --no-deps --wheel-dir /wheels .

FROM python:3.15-slim
ENV PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1 \
    PIP_DISABLE_PIP_VERSION_CHECK=1 \
    PIP_ROOT_USER_ACTION=ignore
# The dependencies first, so a code change does not reinstall them
COPY requirements.txt /tmp/
RUN pip install --require-hashes --no-deps -r /tmp/requirements.txt && rm /tmp/requirements.txt
COPY --from=wheel /wheels/ /tmp/wheels/
RUN pip install --no-deps /tmp/wheels/*.whl && rm -r /tmp/wheels

WORKDIR /app
# Alembic reads script_location from pyproject.toml and its logging from alembic.ini
COPY alembic.ini pyproject.toml ./
COPY migrations/ migrations/
COPY --from=frontend /frontend/dist/ frontend/
# Otherwise the flask command also loads a .env from the current folder
ENV FRONTEND_DIST=/app/frontend \
    FLASK_APP=achievements_analyser.web.app \
    FLASK_SKIP_DOTENV=1

# Fixed UID, so a mounted config folder can be made writable for it
RUN useradd --uid 1000 --no-create-home --shell /usr/sbin/nologin app
USER app

# Port 8000 also appears in deploy/compose.yaml (ports, healthcheck of web)
EXPOSE 8000
# No access log: it would write every request with its query string.
# Heartbeat files in /dev/shm: on the container's overlay file system they can block the workers.
# No control socket: nothing uses gunicornc, and the user has no home folder for it.
CMD ["sh", "-c", "exec gunicorn --bind 0.0.0.0:8000 --workers 3 --worker-tmp-dir /dev/shm --no-control-socket --log-level \"$LOG_LEVEL\" 'achievements_analyser.web.app:create_app()'"]
