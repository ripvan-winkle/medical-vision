#!/usr/bin/env bash
# Start a dedicated loopback operator; it does not send a provider request.
set -euo pipefail
ROOT="$(cd "$(dirname "$0")/../../.." && pwd)"
cd "$ROOT"
: "${VISION_V10_BAILIAN_KEY_FILE:?set absolute path to an existing owner-only API-key file}"
: "${VISION_V10_BAILIAN_BASE_URL:?set the approved Beijing workspace base URL}"
source storage/v10-bailian-trial/db.env
unset VISION_DATABASE_PASSWORD_FILE VISION_V03_TEST_IMAGE_HASHES VISION_V03_TEST_FAIL_STAGE VISION_V03_INTEGRATION_URL VISION_REVIEW_REAL
export VISION_DATABASE_URL="postgresql+psycopg://vision_app:${POSTGRES_PASSWORD}@127.0.0.1:15567/vision_app"
export VISION_LOCAL_HTTP=1 VISION_TRUSTED_ORIGIN=http://127.0.0.1:15173
export VISION_IMAGE_ROOT="$ROOT/storage/v10-bailian-trial/images" VISION_SAMPLE_MANIFEST=""
export VISION_V10_BAILIAN_OPERATOR=1 VISION_V10_BAILIAN_BASE_URL VISION_V10_BAILIAN_MODEL=qwen3.8-flash
export PYTHONPATH="$ROOT/apps/api/src"
exec /Users/winkle/project/medical_ai/medical-vision/storage/envs/api/bin/python -m uvicorn medical_vision_api.v10_bailian_operator:create_bailian_operator_app --factory --host 127.0.0.1 --port 18224
