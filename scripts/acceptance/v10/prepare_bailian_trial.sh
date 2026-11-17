#!/usr/bin/env bash
# One new persistent trial database; does not configure or invoke a provider.
set -euo pipefail
ROOT="$(cd "$(dirname "$0")/../../.." && pwd)"
PYTHON="/Users/winkle/project/medical_ai/medical-vision/storage/envs/api/bin/python"
TASK_DIR="$ROOT/storage/v10-bailian-trial"
TASK_CONTAINER=""
mkdir -m 700 "$TASK_DIR"
cleanup() {
  if [[ -n "$TASK_CONTAINER" ]]; then docker rm -f "$TASK_CONTAINER" >/dev/null; fi
  rm -rf "$TASK_DIR"
}
trap cleanup EXIT
mkdir -m 700 "$TASK_DIR/images"
umask 077
TASK_PASSWORD="$($PYTHON -c 'import secrets;print(secrets.token_urlsafe(24))')"
printf 'POSTGRES_PASSWORD=%s\n' "$TASK_PASSWORD" > "$TASK_DIR/db.env"
TASK_CONTAINER="$(docker run -d --name medicalvision-v10-bailian-trial-pg -p 127.0.0.1:15567:5432 --env-file "$TASK_DIR/db.env" -e POSTGRES_USER=vision_app -e POSTGRES_DB=vision_app postgres@sha256:87201f8f52bd05781bb86075ebb45674e96b1d08104d56402458c31289d0718d)"
for _ in {1..20}; do
  if docker exec "$TASK_CONTAINER" pg_isready -U vision_app -d vision_app >/dev/null 2>&1; then break; fi
  sleep 1
done
docker exec "$TASK_CONTAINER" pg_isready -U vision_app -d vision_app >/dev/null
export VISION_DATABASE_URL="postgresql+psycopg://vision_app:${TASK_PASSWORD}@127.0.0.1:15567/vision_app"
unset VISION_DATABASE_PASSWORD_FILE VISION_V03_INTEGRATION_URL VISION_REVIEW_REAL
export PYTHONPATH="$ROOT/apps/api/src"
cd "$ROOT"
"$PYTHON" scripts/acceptance/v10/seed_bailian_trial.py
trap - EXIT
printf '%s\n' 'Prepared isolated trial DB on 127.0.0.1:15567. Private credentials: storage/v10-bailian-trial/accounts.json'
