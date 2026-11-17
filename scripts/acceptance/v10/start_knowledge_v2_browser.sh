#!/usr/bin/env bash
set -euo pipefail
ROOT="$(cd "$(dirname "$0")/../../.." && pwd)"
MODE="${1:-mock}"
case "$MODE" in
  mock) PORT=18244; unset VISION_V10_BROWSER_FAULT ;;
  fault) PORT=18245; export VISION_V10_BROWSER_FAULT=provider_error ;;
  *) printf '%s\n' 'Use mock or fault' >&2; exit 1 ;;
esac
TASK_DIR="$ROOT/storage/v10-knowledge-v2-browser"
export VISION_DATABASE_URL="postgresql+psycopg://vision_app:$(cut -d= -f2- "$TASK_DIR/db.env")@127.0.0.1:15571/vision_app"
unset VISION_DATABASE_PASSWORD_FILE VISION_V03_TEST_IMAGE_HASHES VISION_V03_INTEGRATION_URL VISION_V03_TEST_FAIL_STAGE VISION_REVIEW_REAL
export VISION_LOCAL_HTTP=1
export VISION_TRUSTED_ORIGIN=http://127.0.0.1:15173
export VISION_IMAGE_ROOT="$TASK_DIR/images"
export PYTHONPATH="$ROOT/apps/api/src:$ROOT"
cd "$ROOT"
exec /Users/winkle/project/medical_ai/medical-vision/storage/envs/api/bin/python -m uvicorn scripts.acceptance.v10.serve_knowledge_v2_browser:create_mock_app --factory --host 127.0.0.1 --port "$PORT"
