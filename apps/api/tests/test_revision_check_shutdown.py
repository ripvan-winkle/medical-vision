"""Lifespan shutdown waits for real worker and heartbeat threads."""

import threading
from concurrent.futures import ThreadPoolExecutor
from concurrent.futures import TimeoutError as FutureTimeout

import pytest
from fastapi.testclient import TestClient

import medical_vision_api.main as main_module
from medical_vision_api.config import Settings
from medical_vision_api.main import create_app


def test_shutdown_waits_for_inflight_check_and_heartbeat(monkeypatch):
    class Engine:
        disposed = False

        def dispose(self):
            self.disposed = True

    engine = Engine()
    check_started, renew_started, allow_exit = (threading.Event() for _ in range(3))
    release_check, release_renew, completed = (threading.Event() for _ in range(3))
    calls = iter([{"id": "synthetic"}, None])

    def check_work(_engine, _work):
        check_started.set()
        assert release_check.wait(5)
        return []

    def renew(_engine, _work):
        renew_started.set()
        assert release_renew.wait(5)
        return True

    def complete(_engine, _work, **_kwargs):
        completed.set()
        return True

    monkeypatch.setattr(main_module, "build_engine", lambda _settings: engine)
    monkeypatch.setattr(main_module, "recover_orphans", lambda _engine: None)
    monkeypatch.setattr(main_module, "recover_expired", lambda _engine: None)
    monkeypatch.setattr(main_module, "cleanup_review_drafts", lambda _engine: None)
    monkeypatch.setattr(main_module, "claim", lambda _engine: next(calls, None))
    monkeypatch.setattr(main_module, "check_work", check_work)
    monkeypatch.setattr(main_module, "renew", renew)
    monkeypatch.setattr(main_module, "complete", complete)
    monkeypatch.setattr(main_module, "HEARTBEAT_SECONDS", 0.01)
    monkeypatch.delenv("VISION_IMAGE_ROOT", raising=False)
    app = create_app(Settings("synthetic"))

    def lifecycle():
        with TestClient(app):
            assert allow_exit.wait(5)

    with ThreadPoolExecutor(max_workers=1) as pool:
        future = pool.submit(lifecycle)
        try:
            assert check_started.wait(3) and renew_started.wait(3)
            allow_exit.set()
            release_check.set()
            assert completed.wait(3)
            with pytest.raises(FutureTimeout):
                future.result(timeout=0.2)
            assert not engine.disposed
            release_renew.set()
            future.result(timeout=3)
            assert engine.disposed
        finally:
            allow_exit.set()
            release_check.set()
            release_renew.set()


def test_shutdown_waits_for_checker_thread_after_timeout(monkeypatch):
    class Engine:
        disposed = False

        def dispose(self):
            self.disposed = True

    engine = Engine()
    check_started, release_check, timed_out, allow_exit = (
        threading.Event() for _ in range(4)
    )
    calls = iter([{"id": "synthetic"}, None])

    def check_work(_engine, _work):
        check_started.set()
        assert release_check.wait(5)
        return []

    def complete(_engine, _work, **kwargs):
        if kwargs.get("error") == "check_failed":
            timed_out.set()
        return False

    monkeypatch.setattr(main_module, "build_engine", lambda _settings: engine)
    monkeypatch.setattr(main_module, "recover_orphans", lambda _engine: None)
    monkeypatch.setattr(main_module, "recover_expired", lambda _engine: None)
    monkeypatch.setattr(main_module, "cleanup_review_drafts", lambda _engine: None)
    monkeypatch.setattr(main_module, "claim", lambda _engine: next(calls, None))
    monkeypatch.setattr(main_module, "check_work", check_work)
    monkeypatch.setattr(main_module, "renew", lambda *_: True)
    monkeypatch.setattr(main_module, "complete", complete)
    monkeypatch.setattr(main_module, "HARD_SECONDS", 0.05)
    monkeypatch.delenv("VISION_IMAGE_ROOT", raising=False)
    app = create_app(Settings("synthetic"))

    def lifecycle():
        with TestClient(app):
            assert allow_exit.wait(5)

    with ThreadPoolExecutor(max_workers=1) as pool:
        future = pool.submit(lifecycle)
        try:
            assert check_started.wait(3) and timed_out.wait(3)
            allow_exit.set()
            with pytest.raises(FutureTimeout):
                future.result(timeout=0.2)
            assert not engine.disposed
            release_check.set()
            future.result(timeout=3)
            assert engine.disposed
        finally:
            allow_exit.set()
            release_check.set()
