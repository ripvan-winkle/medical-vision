import json
import uuid
from pathlib import Path

import httpx

state = Path(__file__).resolve().parents[3] / "storage/v13-station"
a = json.loads((state / "accounts.json").read_text())["b"]
client = httpx.Client(
    base_url="http://127.0.0.1:18274",
    headers={"Origin": "http://127.0.0.1:15173"},
    timeout=30,
)


def checked(r):
    r.raise_for_status()
    return r.json()


checked(
    client.post(
        "/api/auth/login", json={"username": a["username"], "password": a["password"]}
    )
)
root = "/api/research-runs/" + a["runs"][0]
assert checked(client.get(root + "/revision-head"))["latest"] is None
items = []
for i in range(8):
    q = (
        "E2 的分数及心影增大的概念是什么？"
        if i % 2 == 0
        else "E4 的分数及气胸的概念是什么？"
    )
    created = checked(
        client.post(
            root + "/followups",
            json={"base": "machine", "question": q},
            headers={"Idempotency-Key": str(uuid.uuid4())},
        )
    )
    turn = next(
        x
        for x in checked(client.get(root + "/followups"))["items"]
        if x["id"] == created["id"]
    )
    assert turn["status"] == "succeeded"
    answer = checked(
        client.post(
            root + "/summary-sources",
            json={"kind": "answer", "base": "machine", "turn_id": turn["id"]},
        )
    )["source"]
    k = "K2" if i % 2 == 0 else "K4"
    knowledge = checked(
        client.post(
            root + "/summary-sources",
            json={
                "kind": "knowledge",
                "base": "machine",
                "turn_id": turn["id"],
                "reference": k,
            },
        )
    )["source"]
    items.extend([answer, knowledge])
head = checked(client.get(root + "/revision-head"))
base = {
    "base_revision_id": None,
    "source_digest": head["source_digest"],
    "items": {
        f"E{i}": {"text": None, "opinion": "未复核", "reason": ""} for i in range(1, 6)
    },
    "note": "合成测试用长中文报告。" * 25,
    "summary": items,
}
one = checked(
    client.post(
        root + "/revisions", json=base, headers={"Idempotency-Key": str(uuid.uuid4())}
    )
)
v1 = one["revision"]["id"]
base["base_revision_id"] = v1
base["note"] += "版本二。"
base["summary"] = items[:-2]
two = checked(
    client.post(
        root + "/revisions", json=base, headers={"Idempotency-Key": str(uuid.uuid4())}
    )
)
v2 = two["revision"]["id"]
result = {"run": a["runs"][0], "v1": v1, "v2": v2}
(state / "artifact-ids.json").write_text(json.dumps(result))
print(json.dumps(result))
