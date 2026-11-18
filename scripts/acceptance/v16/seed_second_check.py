"""Add an alternate Check for the first formal version in the synthetic v16 fixture."""
import json
import os
import uuid
from pathlib import Path

from sqlalchemy import create_engine, text
from sqlalchemy.engine import make_url


def seed_alternate(engine, revision):
    db = engine.url
    assert (db.host, db.port, db.database) in {
        ("127.0.0.1", 15631, "vision_app"), ("127.0.0.1", 15632, "vision_app")
    }
    with engine.begin() as conn:
        first = conn.execute(text("""
            SELECT id FROM vision_revision_checks WHERE revision_id=:revision AND attempt=1
        """), {"revision":revision}).scalar_one()
        conn.execute(text("""
            UPDATE vision_revision_checks SET status='interrupted' WHERE id=:id AND status='queued'
        """), {"id":first})
        second = conn.execute(text("""
            INSERT INTO vision_revision_checks(id,run_id,revision_id,attempt,content_digest,source_digest,rule_version,status)
            SELECT :new,run_id,revision_id,2,content_digest,source_digest,rule_version,'queued'
            FROM vision_revision_checks WHERE id=:old
            ON CONFLICT (revision_id,attempt) DO UPDATE SET rule_version=EXCLUDED.rule_version RETURNING id
        """), {"new":uuid.uuid4(),"old":first}).scalar_one()
        conn.execute(text("""
            UPDATE vision_check_heads SET attempt_id=:second WHERE revision_id=:revision
        """), {"second":second,"revision":revision})
    return [str(first),str(second)]


if __name__ == "__main__":
    db = make_url(os.environ["VISION_DATABASE_URL"])
    engine = create_engine(db)
    station = Path(__file__).resolve().parents[3]/"storage/v16-station"
    target = json.loads((station/"accounts.json").read_text())["a"]["revisions"][0]
    print(json.dumps(seed_alternate(engine,target)))
    engine.dispose()
