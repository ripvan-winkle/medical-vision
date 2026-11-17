"""Exercise test-only station fault modes without executing CV."""

import json
from pathlib import Path
from urllib.parse import quote

import httpx
from sqlalchemy import create_engine, text

ROOT = Path(__file__).resolve().parents[3]
accounts = json.loads((ROOT / "storage/v10/accounts.json").read_text())
secret = (ROOT / "storage/v10/db.env").read_text().strip().split("=", 1)[1]
engine = create_engine(
    f"postgresql+psycopg://vision_app:{quote(secret, safe='')}@127.0.0.1:15556/vision_app"
)
control = ROOT / "storage/v10/fault.json"


def counts():
    with engine.connect() as conn:
        return [
            conn.execute(text(q)).scalar_one()
            for q in (
                "select count(*) from vision_research_runs",
                "select count(*) from vision_research_attempts where stage_name='cv'",
                "select count(*) from vision_revisions",
            )
        ]


def mode(value):
    control.write_text(json.dumps({"mode": value}))


before = counts()
out = {}
run = accounts["runs"][0]
path = f"/api/research-runs/{run}"
try:
    with httpx.Client(
        base_url="http://127.0.0.1:18204",
        headers={"Origin": "http://127.0.0.1:15173"},
        trust_env=False,
        timeout=10,
    ) as client:
        assert client.post("/api/auth/login", json=accounts["a"]).status_code == 200
        for case in ("no_match", "read_failed"):
            mode(case)
            r = client.get(path + "/v10-local-explanation")
            r.raise_for_status()
            item = r.json()["items"][1]
            assert item["knowledge_status"] == case and item["knowledge_refs"] == []
            assert client.get(path).json()["evidence"]
            out[case] = item["knowledge_status"]
        mode("explanation_failure")
        assert client.get(path + "/v10-local-explanation").status_code == 503
        assert client.get(path).json()["evidence"]
        out["explanation_failure"] = 503
        mode("normal")
        r = client.get(path + "/v10-local-explanation")
        r.raise_for_status()
        assert r.json()["items"][1]["knowledge_status"] == "matched"
        out["retry"] = "matched"
finally:
    mode("normal")
after = counts()
assert before == after
out.update(before=before, after=after)
(ROOT / "docs/acceptance/v0.10/station-fault-check.json").write_text(
    json.dumps(out, indent=2) + "\n"
)
print(json.dumps(out))
engine.dispose()
