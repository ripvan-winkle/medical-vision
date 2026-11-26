"""Verify lock rejection and two durable E3 turns against the isolated fixture."""
import hashlib
import hmac
import json
import time
from pathlib import Path
from urllib.error import HTTPError
from urllib.request import Request, urlopen
from uuid import uuid4

import pymysql

from app.services.vision_shared_e3 import QUESTIONS

ROOT = Path("/state")
DATABASE_UUID = "b58ae9b5-e8b7-11f1-9b61-7a9960e3a577"
PREFIX = "/api/v1/vision-knowledge"


def read(name):
    return json.loads((ROOT / name).read_bytes())


class Fixture:
    def __init__(self):
        self.config = read("configuration.json")
        self.credentials = read("credentials.json")
        self.keys = read("query-credentials.json")
        self.bind = self.config["shared_e3"]
        assert self.config["mode"] == "fixture"
        assert (self.config["api_port"], self.config["mysql_port"], self.config["mysql_server_uuid"]) == (
            45443, 45440, DATABASE_UUID,
        )
        assert self.credentials["qwen"] == "synthetic-qwen-s2"
        assert self.credentials["qwen_base_url"] == "http://127.0.0.1:45445/compatible-mode/v1"

    def database(self):
        return pymysql.connect(
            host="127.0.0.1", port=45440, user=self.config["mysql_user"],
            password=self.credentials["mysql"], database=self.config["mysql_database"],
            connect_timeout=3, read_timeout=4,
        )

    def send(self, method, path, payload=None):
        fields = ("actor", "record", "run", "conversation", "body-revision")
        scope = [self.bind[field.replace("-", "_")] for field in fields]
        body = json.dumps(payload, ensure_ascii=False).encode() if payload is not None else b""
        stamp = str(int(time.time()))
        message = "\n".join(("vision-knowledge-v1", method, path, *scope, stamp, hashlib.sha256(body).hexdigest()))
        signature = hmac.digest(bytes.fromhex(self.keys["actor_signing"]), message.encode(), "sha256").hex()
        request = Request(
            "http://127.0.0.1:45443" + path, data=body if payload is not None else None, method=method,
            headers={
                "Authorization": "Bearer " + self.keys["query"], "Content-Type": "application/json",
                "X-Vision-Time": stamp, "X-Vision-Signature": signature,
                **{f"X-Vision-{field}": value for field, value in zip(fields, scope, strict=True)},
            },
        )
        try:
            response = urlopen(request, timeout=12)
        except HTTPError as error:
            response = error
        with response:
            return response.status, json.load(response)

    def submit(self, operation, index, parent):
        return self.send("POST", PREFIX + "/queries", {
            "operation_id": operation, "question": QUESTIONS[index],
            "parent_operation_id": parent, "labels": ["E3"],
        })

    def count(self):
        with urlopen("http://127.0.0.1:45445/count", timeout=4) as response:
            return json.load(response)["fixture_requests"]

    def permit(self, parent):
        path = ROOT / "generation-permit.json"
        temporary = path.with_suffix(".tmp")
        fd = temporary.open("x")
        try:
            with fd as permit:
                temporary.chmod(0o600)
                json.dump({
                    "enabled": True, "expires_at": int(time.time()) + 180,
                    "endpoint_sha256": self.config["endpoint_sha256"],
                    "candidate_sha256": self.config["candidate_sha256"],
                    "parent_operation_id": parent,
                }, permit)
            temporary.replace(path)
        finally:
            temporary.unlink(missing_ok=True)

    def wait_receipt(self, operation):
        deadline = time.monotonic() + 40
        path = PREFIX + "/operations/" + operation
        while time.monotonic() < deadline:
            status, receipt = self.send("GET", path)
            assert status == 200, (status, receipt.get("detail"))
            if receipt["state"] in {"completed", "failed", "complete"}:
                return path, receipt
            time.sleep(0.2)
        raise AssertionError("receipt did not reach a terminal state")

    def verify_lock(self):
        operation = str(uuid4())
        self.permit(None)
        with self.database() as connection:
            cursor = connection.cursor()
            cursor.execute("SELECT @@server_uuid, @@GLOBAL.innodb_lock_wait_timeout")
            assert cursor.fetchone() == (DATABASE_UUID, 50)
            cursor.execute("UPDATE vision_knowledge_turns SET native_operation_id=native_operation_id WHERE 1=0")
            assert cursor.rowcount == 0
            connection.rollback()
            cursor.execute("SELECT id FROM users WHERE id=%s FOR UPDATE", (self.config["service_user_id"],))
            assert cursor.fetchone()
            start = time.monotonic()
            status, error = self.submit(operation, 0, None)
            elapsed = time.monotonic() - start
            assert status == 503 and elapsed < 10, (status, error, elapsed)
            time.sleep(max(0, 10.5 - (time.monotonic() - start)))
            connection.rollback()
            cursor.execute("SELECT count(*) FROM vision_knowledge_turns WHERE operation_id=%s", (operation,))
            assert cursor.fetchone() == (0,)
            connection.rollback()
        assert self.send("GET", PREFIX + "/operations/" + operation) == (
            404, {"detail": {"code": "OPERATION_NOT_FOUND"}},
        )
        print(json.dumps({"test":"locked_acceptance","http":status,"elapsed_ms":round(elapsed * 1000),
                          "late_receipts":0}), flush=True)

    def verify_turn(self, index, parent):
        operation = str(uuid4())
        self.permit(parent)
        started = time.monotonic()
        status, response = self.submit(operation, index, parent)
        assert status == 202 and response["operation_id"] == operation, (status, response.get("detail"))
        latency = round((time.monotonic() - started) * 1000)
        assert latency < 10_000
        path, receipt = self.wait_receipt(operation)
        assert receipt["state"] in {"complete", "completed"}, {"state":receipt["state"],"error":receipt.get("error_code")}
        assert receipt["parent_operation_id"] == parent and receipt["provider_admissions"] == 1
        assert receipt["retrieval_source"] == ("milvus" if index == 0 else "parent_recheck")
        citation, = receipt["citations"]
        code, source = self.send("GET", f"{path}/citations/{citation['citation_id']}")
        assert code == 200
        assert source["operation_id"] == operation and source["citation_id"] == citation["citation_id"]
        assert hashlib.sha256(source["excerpt"].encode()).hexdigest() == citation["excerpt_sha256"]
        print(json.dumps({"test":"turn","number":index+1,"operation":operation,"accept_ms":latency,
                          "state":receipt["state"],"provider_admissions":1,"citation_http":code}), flush=True)
        return operation


def main():
    fixture = Fixture()
    baseline = fixture.count()
    try:
        fixture.verify_lock()
        assert fixture.count() == baseline
        first = fixture.verify_turn(0, None)
        fixture.verify_turn(1, first)
        assert fixture.count() == baseline + 2
        print(json.dumps({"local_provider_calls":2,"external_provider_calls":0}), flush=True)
    finally:
        (ROOT / "generation-permit.json").unlink(missing_ok=True)


if __name__ == "__main__":
    main()
