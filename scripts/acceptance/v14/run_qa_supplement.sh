#!/usr/bin/env bash
set -euo pipefail
ROOT="$(cd "$(dirname "$0")/../../.." && pwd)"
PYTHON="/Users/winkle/project/medical_ai/medical-vision/storage/envs/api/bin/python"
TASK_DIR="$(mktemp -d /private/tmp/vision-v14-test.XXXXXX)"
TASK_CONTAINER=""
cleanup(){ if [[ -n "$TASK_CONTAINER" ]]; then docker rm -f "$TASK_CONTAINER" >/dev/null; fi; rm -rf "$TASK_DIR"; }
trap cleanup EXIT
umask 077
TASK_PASSWORD="$($PYTHON -c 'import secrets;print(secrets.token_urlsafe(24))')"
TASK_MARKER="$($PYTHON -c 'import secrets;print(secrets.token_hex(24))')"
printf 'POSTGRES_PASSWORD=%s\n' "$TASK_PASSWORD" > "$TASK_DIR/db.env"
TASK_CONTAINER="$(docker run -d --name "vision-v14-offline-$$" -p 127.0.0.1:15611:5432 --env-file "$TASK_DIR/db.env" -e POSTGRES_USER=vision_app -e POSTGRES_DB=vision_v14_mock postgres@sha256:87201f8f52bd05781bb86075ebb45674e96b1d08104d56402458c31289d0718d)"
for _ in {1..20}; do if docker exec "$TASK_CONTAINER" pg_isready -U vision_app -d vision_v14_mock >/dev/null 2>&1; then break; fi; sleep 1; done
docker exec "$TASK_CONTAINER" pg_isready -U vision_app -d vision_v14_mock >/dev/null
docker exec "$TASK_CONTAINER" psql -U vision_app -d vision_v14_mock -v ON_ERROR_STOP=1 -c "CREATE TABLE vision_v14_mock_marker (marker text NOT NULL); INSERT INTO vision_v14_mock_marker VALUES ('$TASK_MARKER');" >/dev/null
export VISION_V14_TEST_URL="postgresql+psycopg://vision_app:${TASK_PASSWORD}@127.0.0.1:15611/vision_v14_mock"
export VISION_V14_TEST_MARKER="$TASK_MARKER"
export PYTHONPATH="$ROOT/apps/api/src"
export VISION_REPO_TEST_ROOT="$ROOT"
export VISION_V14_TEST_TEMP="$TASK_DIR"
cd "$ROOT"
"$PYTHON" -m pytest apps/api/tests/test_qa_v14_supplement.py -q
