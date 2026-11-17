#!/usr/bin/env bash
set -euo pipefail
ROOT="$(cd "$(dirname "$0")/../../.." && pwd)"
PYTHON="/Users/winkle/project/medical_ai/medical-vision/storage/envs/api/bin/python"
TASK_DIR="$(mktemp -d /private/tmp/vision-v10-bailian-offline.XXXXXX)"
TASK_NAME="medicalvision-v10-bailian-offline-$$"
TASK_CONTAINER=""
cleanup() {
  if [[ -n "$TASK_CONTAINER" ]]; then docker rm -f "$TASK_CONTAINER" >/dev/null; fi
  rm -rf "$TASK_DIR"
}
trap cleanup EXIT
umask 077
TASK_PASSWORD="$($PYTHON -c 'import secrets;print(secrets.token_urlsafe(24))')"
TASK_MARKER="$($PYTHON -c 'import secrets;print(secrets.token_hex(24))')"
printf 'POSTGRES_PASSWORD=%s\n' "$TASK_PASSWORD" > "$TASK_DIR/db.env"
TASK_CONTAINER="$(docker run -d --name "$TASK_NAME" -p 127.0.0.1:15566:5432 --env-file "$TASK_DIR/db.env" -e POSTGRES_USER=vision_app -e POSTGRES_DB=vision_bailian_mock postgres@sha256:87201f8f52bd05781bb86075ebb45674e96b1d08104d56402458c31289d0718d)"
for _ in {1..20}; do
  if docker exec "$TASK_CONTAINER" pg_isready -U vision_app -d vision_bailian_mock >/dev/null 2>&1; then break; fi
  sleep 1
done
docker exec "$TASK_CONTAINER" pg_isready -U vision_app -d vision_bailian_mock >/dev/null
docker exec "$TASK_CONTAINER" psql -U vision_app -d vision_bailian_mock -v ON_ERROR_STOP=1 -c "CREATE TABLE vision_bailian_mock_marker (marker text NOT NULL); INSERT INTO vision_bailian_mock_marker VALUES ('$TASK_MARKER');" >/dev/null
export VISION_V10_BAILIAN_TEST_URL="postgresql+psycopg://vision_app:${TASK_PASSWORD}@127.0.0.1:15566/vision_bailian_mock"
export VISION_V10_BAILIAN_TEST_MARKER="$TASK_MARKER"
export PYTHONPATH="$ROOT/apps/api/src"
cd "$ROOT"
"$PYTHON" -m pytest apps/api/tests/test_v10_bailian_offline.py apps/api/tests/test_v10_trial_contract.py apps/api/tests/test_v10_trial_operator.py apps/api/tests/test_v10_knowledge_v2.py -q
# Deliberately omit owner/run IDs, credentials, request bodies and model text.
TASK_LEDGER="${VISION_V10_OFFLINE_LEDGER:-/private/tmp/vision-v10-bailian-offline-ledger-$$.json}"
docker exec "$TASK_CONTAINER" psql -U vision_app -d vision_bailian_mock -Atc "SELECT coalesce(json_agg(json_build_object('status',status,'error_code',error_code,'provider_http_status',provider_http_status,'catalog_sha256',catalog_sha256,'model',model,'prompt_version',prompt_version,'response_sha256',response_sha256)),'[]'::json) FROM vision_v10_bailian_attempts" > "$TASK_LEDGER"
printf 'Offline redacted ledger: %s\n' "$TASK_LEDGER"
