import json
import logging
from pathlib import Path
from types import SimpleNamespace

import pytest

from hello.handler import handler

EVENTS = Path(__file__).parents[4] / "fixtures" / "events" / "00-hello"
CONTEXT = SimpleNamespace(aws_request_id="req-123", function_version="7")


def load(name: str) -> dict:
    return json.loads((EVENTS / f"{name}.json").read_text(encoding="utf-8"))


@pytest.mark.parametrize(
    ("event", "message"),
    [
        ("valid", "Hello, Ada!"),
        ("padded", "Hello, Ada!"),
        ("unicode", "Hello, Zoë!"),
    ],
)
def test_returns_greeting_with_version_and_request_id(event, message):
    assert handler(load(event), CONTEXT) == {
        "message": message,
        "function_version": "7",
        "request_id": "req-123",
    }


@pytest.mark.parametrize("event", ["missing", "blank", "wrong-type"])
def test_invalid_name_raises_value_error(event):
    with pytest.raises(ValueError, match="name"):
        handler(load(event), CONTEXT)


def test_logs_one_greeted_record_without_the_name(caplog):
    with caplog.at_level(logging.INFO):
        handler(load("valid"), CONTEXT)

    assert [r.getMessage() for r in caplog.records] == ["greeted"]
    assert "Ada" not in str(vars(caplog.records[0]))
