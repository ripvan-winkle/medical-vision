"""Interactive one-time initial admin for the isolated production database."""

import getpass
import os
import re
import uuid

from sqlalchemy import text

from .config import Settings
from .db import build_engine
from .identity import hash_password


def main():
    if (
        os.environ.get("VISION_LOCAL_HTTP") != "0"
        or os.environ.get("VISION_TRUSTED_ORIGIN") != "https://vision.winklelabs.com"
        or not os.environ.get("VISION_DATABASE_PASSWORD_FILE")
        or os.environ.get("VISION_DATABASE_URL")
    ):
        raise SystemExit("Production secret-file configuration required")
    name = input("Administrator username: ").strip()
    first = getpass.getpass("Password: ")
    second = getpass.getpass("Confirm password: ")
    if (
        not re.fullmatch(r"[A-Za-z0-9_.-]{1,80}", name)
        or not 6 <= len(first) <= 256
        or first != second
    ):
        raise SystemExit("Invalid input")
    engine = build_engine(Settings.from_env())
    try:
        with engine.begin() as conn:
            conn.execute(text("SELECT pg_advisory_xact_lock(4905101)"))
            if conn.execute(
                text("SELECT EXISTS(SELECT 1 FROM vision_users WHERE role='admin')")
            ).scalar_one():
                raise SystemExit("Admin already exists")
            conn.execute(
                text(
                    "INSERT INTO vision_users(id,username,role,password_hash) VALUES (:id,:name,'admin',:password)"
                ),
                {"id": uuid.uuid4(), "name": name, "password": hash_password(first)},
            )
        print("Administrator initialized")
    finally:
        engine.dispose()


if __name__ == "__main__":
    main()
