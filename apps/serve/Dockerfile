ARG PYTHON_IMAGE=python@sha256:eb5be8e5b4d0a159c237946bbdd06356dda5d19c30fc4f7843e8046d3a590333
FROM ${PYTHON_IMAGE}
WORKDIR /app
COPY requirements.lock ./
RUN python -m pip install --no-cache-dir -r requirements.lock
COPY app ./app
COPY migrations ./migrations
# Local-only container: file-backed Compose secret requires access; hardening pending deployment design.
CMD ["python", "-m", "uvicorn", "app.main:create_app", "--factory", "--host", "0.0.0.0", "--port", "18181"]
