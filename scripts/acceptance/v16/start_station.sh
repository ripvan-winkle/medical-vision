#!/usr/bin/env bash
set -euo pipefail
ROOT="$(cd "$(dirname "$0")/../../.." && pwd)"
TASK_DIR="$ROOT/storage/v16-station"
export VISION_DATABASE_URL="postgresql+psycopg://vision_app:$(cut -d= -f2- "$TASK_DIR/db.env")@127.0.0.1:15632/vision_app"
unset VISION_DATABASE_PASSWORD_FILE VISION_V03_TEST_IMAGE_HASHES VISION_V03_INTEGRATION_URL VISION_V03_TEST_FAIL_STAGE VISION_REVIEW_REAL
export VISION_LOCAL_HTTP=1 VISION_TRUSTED_ORIGIN=http://127.0.0.1:15173
export VISION_IMAGE_ROOT="$TASK_DIR/images" VISION_SAMPLE_MANIFEST=""
export VISION_V03_TEST_IMAGE_HASHES="$(cat "$TASK_DIR/image-hashes")"
export PYTHONPATH="$ROOT/apps/api/src:$ROOT"
cd "$ROOT"
exec /Users/winkle/project/medical_ai/medical-vision/storage/envs/api/bin/python -m uvicorn scripts.acceptance.v16.serve_station:create_station --factory --host 127.0.0.1 --port 18304 --no-access-log
