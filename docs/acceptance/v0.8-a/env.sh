# Source only from repository root, after the dedicated A database is healthy.
if [ "$(docker inspect --format '{{.Name}}' medicalvision-v08-a-pg 2>/dev/null)" != '/medicalvision-v08-a-pg' ]; then echo 'A database missing' >&2; return 1; fi
unset VISION_DATABASE_PASSWORD_FILE VISION_V03_TEST_FAIL_STAGE VISION_V03_INTEGRATION_URL VISION_V03_CV_PYTHON VISION_V03_CV_MANIFEST VISION_V03_CV_WEIGHTS
export VISION_DATABASE_URL="postgresql+psycopg://vision_app:$(cut -d= -f2- storage/local/v08-a/database.env)@127.0.0.1:15448/vision_app"
export VISION_TRUSTED_ORIGIN=http://127.0.0.1:15173
export VISION_LOCAL_HTTP=1
export VISION_IMAGE_ROOT="$PWD/storage/local/v08-a/images"
export VISION_SAMPLE_MANIFEST=""
export VISION_V03_TEST_IMAGE_HASHES="$(shasum -a 256 storage/local/v08-a/fixtures/synthetic.png | cut -d' ' -f1)"
export PYTHONPATH="$PWD/apps/api/src"
