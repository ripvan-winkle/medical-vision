from sqlalchemy import create_engine, text
from sqlalchemy.engine import Engine
from sqlalchemy.exc import SQLAlchemyError

from .config import Settings


def build_engine(settings: Settings) -> Engine:
    return create_engine(settings.database_url, connect_args={'connect_timeout': 2, 'options': '-c statement_timeout=2000'}, pool_pre_ping=True, pool_timeout=2)

def is_ready(engine: Engine) -> bool:
    try:
        with engine.connect() as connection:
            return connection.execute(text('SELECT 1')).scalar_one() == 1
    except SQLAlchemyError:
        return False
