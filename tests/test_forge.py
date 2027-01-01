"""Tests for the deploy tooling. No AWS calls are made."""

import importlib.util
import json
import sys
from pathlib import Path

import pytest

spec = importlib.util.spec_from_file_location(
    "forge", Path(__file__).parents[1] / "scripts" / "forge.py"
)
forge = importlib.util.module_from_spec(spec)
# dataclasses looks its module up in sys.modules while the class is created.
sys.modules["forge"] = forge
spec.loader.exec_module(forge)

SANDBOX = "111111111111"


@pytest.fixture(autouse=True)
def no_real_commands(monkeypatch):
    def fail(*cmd):
        raise AssertionError(f"Unexpected command: {cmd}")

    monkeypatch.setattr(forge, "run", fail)
    monkeypatch.setattr(forge, "capture", fail)
    monkeypatch.setattr(forge, "require", lambda tool: None)
    monkeypatch.setenv("FORGE_ACCOUNT_ID", SANDBOX)
    monkeypatch.setenv("AWS_REGION", "us-east-1")


def sign_in_to(monkeypatch, account):
    monkeypatch.setattr(forge, "capture", lambda *cmd: json.dumps({"Account": account}))


@pytest.mark.parametrize(
    "argv",
    [
        ["plan", "00"],
        ["deploy", "00"],
        ["destroy", "foundation"],
        ["invoke", "00", "python", "valid"],
        ["logs", "00", "python", "10m"],
        ["rollback", "00", "python", "previous"],
    ],
)
def test_aws_commands_refuse_another_account(monkeypatch, argv):
    sign_in_to(monkeypatch, "222222222222")
    args = forge.parse(argv)
    with pytest.raises(SystemExit, match="Refusing to run"):
        args.action(args)


@pytest.mark.parametrize("value", ["", "000000000000", "not-an-id"])
def test_guard_needs_a_configured_account(monkeypatch, value):
    monkeypatch.setenv("FORGE_ACCOUNT_ID", value)
    with pytest.raises(SystemExit, match="FORGE_ACCOUNT_ID"):
        forge.require_sandbox()


def test_guard_accepts_the_sandbox(monkeypatch):
    sign_in_to(monkeypatch, SANDBOX)
    assert forge.require_sandbox() == SANDBOX


class FakeAlias:
    """Stands in for the AWS CLI's get-alias and update-alias."""

    def __init__(self, version):
        self.state = {"FunctionVersion": version, "Description": ""}

    def __call__(self, *cmd):
        if "get-caller-identity" in cmd:
            return json.dumps({"Account": SANDBOX})
        if "update-alias" in cmd:
            self.state = {
                "FunctionVersion": cmd[cmd.index("--function-version") + 1],
                "Description": cmd[cmd.index("--description") + 1],
            }
        return json.dumps(self.state)


def test_rollback_returns_to_the_version_that_was_live(monkeypatch):
    alias = FakeAlias("2")
    monkeypatch.setattr(forge, "capture", alias)
    rollback = forge.parse(["rollback", "00", "rust", "previous"])

    forge.move_alias("f", "3")
    rollback.action(rollback)
    assert alias.state["FunctionVersion"] == "2"

    # Version 3 was bad, so rolling back from 4 must skip it.
    forge.move_alias("f", "4")
    rollback.action(rollback)
    assert alias.state["FunctionVersion"] == "2"


def test_rollback_without_history_asks_for_a_version(monkeypatch):
    monkeypatch.setattr(forge, "capture", FakeAlias("1"))
    args = forge.parse(["rollback", "00", "rust", "previous"])
    with pytest.raises(SystemExit, match="Pass one explicitly"):
        args.action(args)


def test_python_zip_is_reproducible(tmp_path):
    src = forge.ROOT / "lambdas" / "00-hello" / "python" / "src"
    forge.zip_python(src, tmp_path / "a.zip")
    forge.zip_python(src, tmp_path / "b.zip")
    assert (tmp_path / "a.zip").read_bytes() == (tmp_path / "b.zip").read_bytes()
