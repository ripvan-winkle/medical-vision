#!/usr/bin/env bash
# Fresh isolated five-run synthetic trial DB. Never opens a provider connection.
set -euo pipefail
ROOT="$(cd "$(dirname "$0")/../../.." && pwd)"
PYTHON="/Users/winkle/project/medical_ai/medical-vision/storage/envs/api/bin/python"
TASK_DIR="$ROOT/storage/v10-knowledge-v2-browser"
TASK_NAME="medicalvision-v10-knowledge-v2-browser-pg"
if [[ -e "$TASK_DIR" ]] || docker inspect "$TASK_NAME" >/dev/null 2>&1; then
  printf '%s\n' 'Synthetic trial state already exists; refusing to overwrite.' >&2
  exit 1
fi
mkdir -m 700 "$TASK_DIR"
mkdir -m 700 "$TASK_DIR/images"
umask 077
TASK_PASSWORD="$($PYTHON -c 'import secrets;print(secrets.token_urlsafe(24))')"
printf 'POSTGRES_PASSWORD=%s\n' "$TASK_PASSWORD" > "$TASK_DIR/db.env"
docker run -d --name "$TASK_NAME" -p 127.0.0.1:15571:5432 --env-file "$TASK_DIR/db.env" -e POSTGRES_USER=vision_app -e POSTGRES_DB=vision_app postgres@sha256:87201f8f52bd05781bb86075ebb45674e96b1d08104d56402458c31289d0718d >/dev/null
for _ in {1..20}; do
  if docker exec "$TASK_NAME" pg_isready -U vision_app -d vision_app >/dev/null 2>&1; then break; fi
  sleep 1
done
docker exec "$TASK_NAME" pg_isready -U vision_app -d vision_app >/dev/null
export VISION_DATABASE_URL="postgresql+psycopg://vision_app:${TASK_PASSWORD}@127.0.0.1:15571/vision_app"
unset VISION_DATABASE_PASSWORD_FILE VISION_V03_INTEGRATION_URL VISION_REVIEW_REAL VISION_V03_TEST_FAIL_STAGE
export VISION_V10_V2_SEED=1 VISION_V10_BROWSER_SEED=1
export PYTHONPATH="$ROOT/apps/api/src"
cd "$ROOT"
"$PYTHON" scripts/acceptance/v10/seed_synthetic_trials.py
printf '%s\n' 'Prepared isolated synthetic DB on 127.0.0.1:15571; private credentials are in storage/v10-knowledge-v2-browser/accounts.json.'
