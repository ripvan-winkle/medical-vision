#!/usr/bin/env bash
set -euo pipefail
ROOT="$(cd "$(dirname "$0")/../../.." && pwd)"
PYTHON="/Users/winkle/project/medical_ai/medical-vision/storage/envs/api/bin/python"
task="$(mktemp -d /private/tmp/vision-v16-test.XXXXXX)"
container=""
cleanup() {
  if [[ -n "$container" ]]; then docker rm -f "$container" >/dev/null; fi
  rm -rf "$task"
}
trap cleanup EXIT
umask 077
password="$("$PYTHON" -c 'import secrets; print(secrets.token_urlsafe(24))')"
printf 'POSTGRES_PASSWORD=%s\n' "$password" > "$task/db.env"
container="$(docker run -d --name "vision-v16-offline-$$" -p 127.0.0.1:15631:5432 --env-file "$task/db.env" -e POSTGRES_USER=vision_app -e POSTGRES_DB=vision_app postgres@sha256:87201f8f52bd05781bb86075ebb45674e96b1d08104d56402458c31289d0718d)"
for _ in {1..20}; do
  if docker exec "$container" pg_isready -U vision_app -d vision_app >/dev/null 2>&1; then break; fi
  sleep 1
done
docker exec "$container" pg_isready -U vision_app -d vision_app >/dev/null
mkdir "$task/images"
unset VISION_DATABASE_PASSWORD_FILE VISION_V03_INTEGRATION_URL VISION_REVIEW_REAL VISION_V03_TEST_FAIL_STAGE
export VISION_DATABASE_URL="postgresql+psycopg://vision_app:${password}@127.0.0.1:15631/vision_app"
export VISION_V16_FIXTURE_DIR="$task" VISION_IMAGE_ROOT="$task/images" VISION_SAMPLE_MANIFEST=""
export VISION_LOCAL_HTTP=1 VISION_TRUSTED_ORIGIN=http://127.0.0.1:15173
export PYTHONPATH="$ROOT/apps/api/src"
cd "$ROOT"
"$PYTHON" scripts/acceptance/v16/seed_station.py
if [[ "${1:-}" == "v15" ]]; then
  sed -e 's/VISION_V15_FIXTURE_DIR/VISION_V16_FIXTURE_DIR/g' -e 's/15621/15631/g'     apps/api/tests/test_records_v15.py > "$task/test_records_v15.py"
  "$PYTHON" -m pytest --rootdir "$task" --confcutdir "$task" "$task/test_records_v15.py" -q
else
  "$PYTHON" -m pytest apps/api/tests/test_records_v16.py -q
fi
