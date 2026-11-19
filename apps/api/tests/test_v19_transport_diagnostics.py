import socket

import httpx
import pytest

from medical_vision_api.v19_grounded_service import log_request_id, transport_diagnostic


@pytest.mark.parametrize(
    "error,phase",
    [
        (httpx.ConnectError, "connect"),
        (httpx.ReadTimeout, "read"),
        (httpx.WriteError, "write"),
        (httpx.PoolTimeout, "pool"),
    ],
)
def test_sanitized_error_labels(error, phase):
    value = transport_diagnostic(error("secret-key body must never appear"))
    assert value == phase + ":" + error.__name__


def test_dns_cause_and_request_id(caplog):
    e = httpx.ConnectError("secret")
    e.__cause__ = socket.gaierror(8, "secret")
    assert transport_diagnostic(e) == "dns:gaierror"
    log_request_id({"x-request-id": "valid-123"})
    log_request_id({"x-request-id": "secret\nbody"})
    assert "valid-123" not in caplog.text
    assert "provider_request_id_sha256=" in caplog.text
    assert "secret" not in caplog.text
