#!/usr/bin/env bash
set -euo pipefail
ROOT="$(cd "$(dirname "$0")/../../.." && pwd)"
PYTHON="/Users/winkle/project/medical_ai/medical-vision/storage/envs/api/bin/python"
TASK_DIR="$ROOT/storage/v16-station"
TASK_NAME="medicalvision-v16-station-pg"
if [[ -e "$TASK_DIR" ]] || docker inspect "$TASK_NAME" >/dev/null 2>&1; then printf '%s\n' 'Station exists; refusing overwrite.' >&2; exit 1; fi
mkdir -p "$ROOT/storage"
mkdir -m 700 "$TASK_DIR"
mkdir -m 700 "$TASK_DIR/images"
umask 077
TASK_PASSWORD="$($PYTHON -c 'import secrets;print(secrets.token_urlsafe(24))')"
printf 'POSTGRES_PASSWORD=%s\n' "$TASK_PASSWORD" > "$TASK_DIR/db.env"
docker run -d --name "$TASK_NAME" -p 127.0.0.1:15632:5432 --env-file "$TASK_DIR/db.env" -e POSTGRES_USER=vision_app -e POSTGRES_DB=vision_app postgres@sha256:87201f8f52bd05781bb86075ebb45674e96b1d08104d56402458c31289d0718d >/dev/null
for _ in {1..20}; do if docker exec "$TASK_NAME" pg_isready -U vision_app -d vision_app >/dev/null 2>&1; then break; fi; sleep 1; done
docker exec "$TASK_NAME" pg_isready -U vision_app -d vision_app >/dev/null
export VISION_DATABASE_URL="postgresql+psycopg://vision_app:${TASK_PASSWORD}@127.0.0.1:15632/vision_app"
unset VISION_DATABASE_PASSWORD_FILE VISION_V03_INTEGRATION_URL VISION_REVIEW_REAL VISION_V03_TEST_FAIL_STAGE
export PYTHONPATH="$ROOT/apps/api/src"
cd "$ROOT"
"$PYTHON" scripts/acceptance/v16/seed_station.py
printf '%s\n' 'Station created; private credentials in storage/v16-station/accounts.json.'
