#!/usr/bin/env bash
# Lead-only startup: does not send a request. Explicit UI action is required.
set -euo pipefail
ROOT="$(cd "$(dirname "$0")/../../.." && pwd)"
: "${VISION_V10_BAILIAN_BASE_URL:?Set the approved Beijing workspace endpoint}"
: "${VISION_V10_BAILIAN_KEY_FILE:?Set the private credential file path}"
TASK_DIR="$ROOT/storage/v10-synthetic-five"
export VISION_DATABASE_URL="postgresql+psycopg://vision_app:$(cut -d= -f2- "$TASK_DIR/db.env")@127.0.0.1:15568/vision_app"
unset VISION_DATABASE_PASSWORD_FILE VISION_V03_TEST_IMAGE_HASHES VISION_V03_TEST_FAIL_STAGE VISION_V03_INTEGRATION_URL VISION_REVIEW_REAL
export VISION_LOCAL_HTTP=1 VISION_V10_SYNTHETIC_OPERATOR=1
export VISION_TRUSTED_ORIGIN=http://127.0.0.1:15173
export VISION_IMAGE_ROOT="$TASK_DIR/images"
export PYTHONPATH="$ROOT/apps/api/src"
cd "$ROOT"
exec /Users/winkle/project/medical_ai/medical-vision/storage/envs/api/bin/python -m uvicorn medical_vision_api.v10_trial_operator:create_trial_operator_app --factory --host 127.0.0.1 --port 18236
