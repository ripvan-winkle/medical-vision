from contextlib import nullcontext
from types import SimpleNamespace

from medical_vision_api.research import recover_run


def test_recovery_does_not_interrupt_queued_work(monkeypatch):
    calls = []

    class Conn:
        def execute(self, sql, params=None):
            calls.append(str(sql))
            if str(sql).startswith("SELECT status"):
                return SimpleNamespace(scalar_one_or_none=lambda: "queued")
            return SimpleNamespace()

    monkeypatch.setattr(
        "medical_vision_api.research.execution_lock",
        lambda engine, run_id: nullcontext(True),
    )
    engine = SimpleNamespace(begin=lambda: nullcontext(Conn()))
    recover_run(engine, "run", include_queued=False)
    assert not any("UPDATE vision_research_" in s for s in calls)


def test_running_work_is_not_interrupted_while_worker_holds_lock(monkeypatch):
    def locked(engine, run_id):
        return nullcontext(False)

    monkeypatch.setattr("medical_vision_api.research.execution_lock", locked)

    class Engine:
        def begin(self):
            raise AssertionError("must not alter active worker")

    recover_run(Engine(), "run")
