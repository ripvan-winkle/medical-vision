#!/usr/bin/env bash
set -euo pipefail
ROOT="$(cd "$(dirname "$0")/../../.." && pwd)"
PYTHON="/Users/winkle/project/medical_ai/medical-vision/storage/envs/api/bin/python"
task="$(mktemp -d /private/tmp/vision-v17-test.XXXXXX)"
container=""
cleanup() {
  if [[ -n "$container" ]]; then docker rm -f "$container" >/dev/null; fi
  rm -rf "$task"
}
trap cleanup EXIT
umask 077
password="$("$PYTHON" -c 'import secrets; print(secrets.token_urlsafe(24))')"
printf 'POSTGRES_PASSWORD=%s\n' "$password" > "$task/db.env"
container="$(docker run -d --name "vision-v17-offline-$$" -p 127.0.0.1:15641:5432 --env-file "$task/db.env" -e POSTGRES_USER=vision_app -e POSTGRES_DB=vision_app postgres@sha256:87201f8f52bd05781bb86075ebb45674e96b1d08104d56402458c31289d0718d)"
for _ in {1..20}; do
  if docker exec "$container" pg_isready -U vision_app -d vision_app >/dev/null 2>&1; then break; fi
  sleep 1
done
docker exec "$container" pg_isready -U vision_app -d vision_app >/dev/null
mkdir "$task/images"
unset VISION_DATABASE_PASSWORD_FILE VISION_V03_INTEGRATION_URL VISION_REVIEW_REAL VISION_V03_TEST_FAIL_STAGE
export VISION_DATABASE_URL="postgresql+psycopg://vision_app:${password}@127.0.0.1:15641/vision_app"
export VISION_V17_FIXTURE_DIR="$task" VISION_IMAGE_ROOT="$task/images" VISION_SAMPLE_MANIFEST=""
export VISION_LOCAL_HTTP=1 VISION_TRUSTED_ORIGIN=http://127.0.0.1:15173
export PYTHONPATH="$ROOT/apps/api/src"
cd "$ROOT"
case "${1:-}" in
  v15|v16) export VISION_V17_LEGACY_FIXTURE=1 ;;
  ""|v21|v23|v24|v25|v26|v27|v30) ;;
  v28)
    mkdir "$task/migrations-021"
    for migration in "$ROOT"/apps/api/migrations/0{0,1}* "$ROOT"/apps/api/migrations/02[01]_*; do
      ln -s "$migration" "$task/migrations-021/"
    done
    export VISION_V17_FIXTURE_MIGRATIONS="$task/migrations-021"
    ;;
  v22)
    mkdir "$task/migrations-026"
    for migration in "$ROOT"/apps/api/migrations/0{0,1}* "$ROOT"/apps/api/migrations/02[0-6]_*.sql; do
      ln -s "$migration" "$task/migrations-026/"
    done
    export VISION_V17_FIXTURE_MIGRATIONS="$task/migrations-026"
    ;;
  *) exit 2 ;;
esac
"$PYTHON" scripts/acceptance/v17/seed_station.py
case "${1:-}" in
  v15|v16)
    version="${1#v}"
    sed -e "s/VISION_V${version}_FIXTURE_DIR/VISION_V17_FIXTURE_DIR/g"         -e 's/15621/15641/g' -e 's/15631/15641/g'         "apps/api/tests/test_records_${1}.py" > "$task/test_regression.py"
    "$PYTHON" -m pytest --rootdir "$task" --confcutdir "$task" "$task/test_regression.py" -q
    ;;
  v21) "$PYTHON" -m pytest apps/api/tests/test_records_v21.py -q ;;
  v22) "$PYTHON" -m pytest apps/api/tests/test_records_v22.py -q ;;
  v23) "$PYTHON" -m pytest apps/api/tests/test_records_v23.py -q ;;
  v24) "$PYTHON" -m pytest apps/api/tests/test_records_v24.py -q --tb=short ;;
  v25) "$PYTHON" -m pytest apps/api/tests/test_records_v25.py -q --tb=short ;;
  v26) "$PYTHON" -m pytest apps/api/tests/test_records_v26.py -q --tb=short ;;
  v27) "$PYTHON" -m pytest apps/api/tests/test_records_v27.py apps/api/tests/test_v27_local_batch.py apps/api/tests/test_records_v25.py -q --tb=short ;;
  v28) "$PYTHON" -m pytest apps/api/tests/test_records_v21.py apps/api/tests/test_records_v28.py apps/api/tests/test_records_v27.py apps/api/tests/test_v27_local_batch.py -q --tb=short ;;
  v30) "$PYTHON" -m pytest apps/api/tests/test_records_v30.py -q --tb=short ;;
  *) "$PYTHON" -m pytest apps/api/tests/test_records_v17.py -q ;;
esac
