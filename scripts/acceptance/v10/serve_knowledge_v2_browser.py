"""Browser-only mock server on a separate DB; no external provider or CV."""

import json
import os
from pathlib import Path

import httpx
from sqlalchemy.engine import make_url

from medical_vision_api import research
from medical_vision_api.main import create_app
from medical_vision_api.v10_knowledge_operator_v2 import router

ROOT = Path(__file__).resolve().parents[3]
STATE = ROOT / "storage/v10-knowledge-v2-browser"


def create_mock_app():
    db = make_url(os.environ["VISION_DATABASE_URL"])
    if (db.host, db.port, db.database, db.username) != (
        "127.0.0.1",
        15571,
        "vision_app",
        "vision_app",
    ):
        raise ValueError("mock browser requires isolated 15571 database")
    key = STATE / "mock-key"
    try:
        fd = os.open(key, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
        with os.fdopen(fd, "w") as out:
            out.write("synthetic-only")
    except FileExistsError:
        pass
    os.environ["VISION_V10_BAILIAN_BASE_URL"] = (
        "https://dashscope.aliyuncs.com/compatible-mode/v1"
    )
    os.environ["VISION_V10_BAILIAN_KEY_FILE"] = str(key)
    original_send = httpx.Client.send

    def only_mock(self, request, **kwargs):
        if not isinstance(self._transport, httpx.MockTransport):
            raise TypeError("mock browser forbids external HTTP")
        return original_send(self, request, **kwargs)

    httpx.Client.send = only_mock
    original_stage = research.run_stage

    def no_cv(name, row, prior, **kwargs):
        if name == "cv":
            raise RuntimeError("mock browser forbids CV")
        return original_stage(name, row, prior, **kwargs)

    research.run_stage = no_cv

    def response(request):
        if os.environ.get("VISION_V10_BROWSER_FAULT") == "provider_error":
            return httpx.Response(429)
        data = json.loads(json.loads(request.content)["messages"][1]["content"])
        refs = [data["knowledge"][0]["reference"]]
        output = {"knowledge_text": "肿块可为良性或恶性。", "references": refs}
        return httpx.Response(
            200,
            json={
                "choices": [
                    {
                        "finish_reason": "stop",
                        "message": {"content": json.dumps(output, ensure_ascii=False)},
                    }
                ]
            },
        )

    app = create_app()
    app.include_router(router)
    app.state.v10_knowledge_operator_v2 = True
    app.state.v10_knowledge_case = "V10-A13"
    app.state.v10_trial_transport = httpx.MockTransport(response)
    return app
