"""One bounded-authority observation for the separately operated snapshot publisher."""

import os
from pathlib import Path

from sqlalchemy import create_engine, text

from .config import Settings
from .daily_knowledge_ack import observe_approved_scopes
from .invited_learning import PRODUCTION_CONFIG_KEY, load_invitation


def observe_once(engine, services):
    with engine.begin() as conn:
        conn.execute(text("SET TRANSACTION ISOLATION LEVEL REPEATABLE READ, READ ONLY"))
        conn.execute(text("SET LOCAL statement_timeout = '2500ms'"))
        return observe_approved_scopes(conn, services)


def main():
    services = load_invitation(Path(os.environ[PRODUCTION_CONFIG_KEY]), production=True)
    if not services.grants.ack:
        raise SystemExit("Daily grant observation profile is not configured")
    engine = create_engine(Settings.from_env().database_url)
    try:
        observe_once(engine, services)
    finally:
        engine.dispose()


if __name__ == "__main__":
    main()
