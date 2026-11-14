import pytest

from medical_vision_api import manage


@pytest.mark.parametrize(
    "size,expected", [(257, "Invalid input"), (256, "reached database")]
)
def test_bootstrap_password_matches_login_maximum(monkeypatch, size, expected):
    class Engine:
        def begin(self):
            raise RuntimeError("reached database")

        def dispose(self):
            pass

    monkeypatch.setattr(manage, "build_engine", lambda _: Engine())
    monkeypatch.setattr(manage.Settings, "from_env", lambda: None)
    monkeypatch.setattr("sys.argv", ["manage", "bootstrap-admin"])
    monkeypatch.setenv("VISION_LOCAL_HTTP", "1")
    monkeypatch.setenv("VISION_TRUSTED_ORIGIN", "http://127.0.0.1:15173")
    monkeypatch.setattr("builtins.input", lambda _: "admin")
    monkeypatch.setattr(manage.getpass, "getpass", lambda _: "x" * size)
    with pytest.raises((SystemExit, RuntimeError), match=expected):
        manage.main()
