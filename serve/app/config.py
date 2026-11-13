import os
from dataclasses import dataclass
from pathlib import Path

from sqlalchemy.engine import URL, make_url


@dataclass(frozen=True)
class Settings:
    database_url: str

    @classmethod
    def from_env(cls) -> 'Settings':
        value = os.environ.get('VISION_DATABASE_URL', '')
        secret_path = os.environ.get('VISION_DATABASE_PASSWORD_FILE', '')
        if value and secret_path:
            raise ValueError('Choose one database configuration')
        if secret_path:
            try:
                password = Path(secret_path).read_text().strip()
            except OSError as exc:
                raise ValueError('Database password file unavailable') from exc
            if not password:
                raise ValueError('Database password file is empty')
            value = URL.create('postgresql+psycopg', username='vision_app', password=password, host='db', port=5432, database='vision_app').render_as_string(hide_password=False)
        if not value:
            raise ValueError('VISION_DATABASE_URL is required')
        try:
            url = make_url(value)
        except Exception as exc:
            raise ValueError('Invalid database configuration') from exc
        if url.drivername != 'postgresql+psycopg' or url.database != 'vision_app' or url.host not in ('db', '127.0.0.1') or not url.username or bool(url.query):
            raise ValueError('Invalid database configuration')
        return cls(url.render_as_string(hide_password=False))
