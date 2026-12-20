import json
import logging

from starlette.requests import Request

from app.core.exceptions.handlers import general_exception_handler


async def test_general_exception_handler_logs_method_path_and_traceback_without_secrets(
    caplog,
):
    caplog.set_level(logging.ERROR, logger="app.core.exceptions.handlers")
    request = Request(
        {
            "type": "http",
            "method": "POST",
            "path": "/webhook",
            "raw_path": b"/webhook",
            "query_string": b"token=query-secret",
            "headers": [(b"x-secret", b"header-secret")],
            "scheme": "http",
            "server": ("test", 80),
            "client": ("127.0.0.1", 1234),
        }
    )
    try:
        raise RuntimeError("boom")
    except RuntimeError as exc:
        raised = exc

    response = await general_exception_handler(request, raised)

    assert response.status_code == 500
    assert json.loads(response.body) == {
        "detail": "Internal server error.",
        "code": "internal_server_error",
    }
    records = [
        record
        for record in caplog.records
        if record.name == "app.core.exceptions.handlers"
    ]
    assert len(records) == 1
    record = records[0]
    formatted = logging.Formatter().format(record)
    assert "POST /webhook" in record.getMessage()
    assert "RuntimeError: boom" in formatted
    assert "Traceback (most recent call last)" in formatted
    assert "query-secret" not in formatted
    assert "header-secret" not in formatted
