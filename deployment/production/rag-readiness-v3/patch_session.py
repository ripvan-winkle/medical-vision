"""Bind the row-lock timeout to the dedicated readiness-v3 engine."""
import hashlib
from pathlib import Path

module = Path("/srv/vision/current/app/services/vision_acceptance_readiness.py")
original = module.read_bytes()
expected = "e79073f35ceed9d60199f961b40746f960dd8df7a8f1a7cab3ac4e652f842544"
if hashlib.sha256(original).hexdigest() != expected:
    raise SystemExit("Unexpected readiness-v3 source")

anchor = "def instrument_engine(engine):\n"
source = original.decode()
if source.count(anchor) != 1:
    raise SystemExit("Expected exactly one readiness engine")
listener = '''def instrument_engine(engine):
    if engine.dialect.name != "mysql":
        raise ValueError("Vision acceptance requires MySQL")

    @event.listens_for(engine, "connect")
    def bound_row_lock_wait(dbapi_connection, _connection_record):
        # Every new connection needs the same bound, including after a reconnect.
        with dbapi_connection.cursor() as cursor:
            cursor.execute("SET SESSION innodb_lock_wait_timeout = 2")

'''
patched = source.replace(anchor, listener)
compile(patched, str(module), "exec")
module.write_text(patched)
