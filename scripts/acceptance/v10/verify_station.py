"""Read-only station checks against isolated synthetic V10-03 data."""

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


def counts():
    with engine.connect() as conn:
        return {
            name: conn.execute(text(query)).scalar_one()
            for name, query in {
                "runs": "SELECT count(*) FROM vision_research_runs",
                "cv_attempts": "SELECT count(*) FROM vision_research_attempts WHERE stage_name='cv'",
                "revisions": "SELECT count(*) FROM vision_revisions",
            }.items()
        }


before = counts()
run = accounts["runs"][0]
path = f"/api/research-runs/{run}"
with (
    httpx.Client(
        base_url="http://127.0.0.1:18204",
        headers={"Origin": "http://127.0.0.1:15173"},
        trust_env=False,
        timeout=8,
    ) as a,
    httpx.Client(
        base_url="http://127.0.0.1:18204",
        headers={"Origin": "http://127.0.0.1:15173"},
        trust_env=False,
        timeout=8,
    ) as b,
):
    assert a.post("/api/auth/login", json=accounts["a"]).status_code == 200
    assert b.post("/api/auth/login", json=accounts["b"]).status_code == 200
    result = a.get(path + "/v10-local-explanation")
    result.raise_for_status()
    body = result.json()
    assert (
        body["run_id"] == run
        and body["source"] == "v10_local_stub"
        and len(body["items"]) == 5
    )
    assert b.get(path + "/v10-local-explanation").status_code == 404
    for item in body["items"]:
        k = item["knowledge_refs"][0]
        source = path + "/v10-local-knowledge/" + item["focus"]
        assert (
            a.get(source, params={"catalog_sha256": k["catalog_sha256"]}).status_code
            == 200
        )
        assert a.get(source, params={"catalog_sha256": "0" * 64}).status_code == 409
        assert (
            b.get(source, params={"catalog_sha256": k["catalog_sha256"]}).status_code
            == 404
        )
    assert a.get(path + "/v10-local-explanation").status_code == 200
after = counts()
assert before == after
output = {
    "database": "synthetic isolated PG 15556",
    "owner_explanation": 200,
    "other_user": 404,
    "knowledge_version_bound": True,
    "bad_version": 409,
    "repeated_reads_do_not_create_runs_cv_or_revisions": True,
    "before": before,
    "after": after,
}
(ROOT / "docs/acceptance/v0.10/station-api-check.json").write_text(
    json.dumps(output, indent=2) + "\n"
)
print(json.dumps(output))
engine.dispose()
