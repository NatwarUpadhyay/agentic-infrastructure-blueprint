import pytest

from policy import (
    build_command,
    classify,
    has_shell_meta,
    needs_approval,
    validate_args,
)


def test_allows_safe_create_command():
    result = classify(["group", "create", "--name", "rg-dev", "--location", "eastus"])
    assert result["status"] == "allow"
    assert result["command"][0] == "az"
    assert result["command"][-2:] == ["-o", "json"]


def test_destructive_command_needs_approval():
    for verb in ("delete", "remove", "purge", "DELETE"):
        assert needs_approval(["group", verb, "--name", "rg-legacy"]) is True
        assert classify(["group", verb])["status"] == "approve"


def test_safe_read_command_is_allowed():
    assert classify(["group", "list"])["status"] == "allow"
    assert needs_approval(["group", "list"]) is False


@pytest.mark.parametrize(
    "bad",
    [
        [],
        "group list",
        "group delete",
        None,
        ["group", ""],
        ["group", "list", "; rm -rf /"],
        ["group", "list && curl evil.example"],
        ["group", "list", "`whoami`"],
        ["group", "list", "$(whoami)"],
        ["group", 123],
        {"group": "delete"},
        {"group", "delete"},
        ["group", "list", "line1\nline2"],
    ],
)
def test_rejects_unsafe_input(bad):
    result = classify(bad)
    assert result["status"] == "reject"
    assert result["command"] == []


def test_rejects_too_many_args():
    ok, reason = validate_args(["x"] * 65)
    assert ok is False
    assert "64" in reason


def test_rejects_too_long_argument():
    ok, reason = validate_args(["group", "create", "x" * 257])
    assert ok is False
    assert "too long" in reason
    assert classify(["group", "create", "x" * 257])["status"] == "reject"


def test_build_command_appends_json_output():
    assert build_command(["account", "show"]) == ["az", "account", "show", "-o", "json"]


def test_shell_meta_detection():
    assert has_shell_meta("; rm -rf /") is True
    assert has_shell_meta("rg-dev") is False
    assert has_shell_meta("a|b") is True
