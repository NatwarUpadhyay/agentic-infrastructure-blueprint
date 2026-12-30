"""Tests for risk labels, batch policy, approvals, audit log, plan parser, CLI, and card."""

import json
import subprocess
import sys
from pathlib import Path

import pytest
from approvals import ApprovalQueue
from audit_log import append_event, read_events
from plan import parse_command_args, plan_command
from policy import classify, classify_many
from report import approval_card

AGENT_DIR = Path(__file__).parent
CLI = AGENT_DIR / "policy_cli.py"


def run_cli(payload: str) -> subprocess.CompletedProcess:
    return subprocess.run(
        [sys.executable, str(CLI), payload],
        capture_output=True,
        text=True,
        cwd=str(AGENT_DIR),
        check=False,
    )


def test_classify_adds_risk_and_reasons():
    allowed = classify(["group", "list"])
    assert allowed["risk"] == "low"
    assert allowed["reasons"] == []

    destructive = classify(["group", "delete", "--name", "rg-legacy"])
    assert destructive["status"] == "approve"
    assert destructive["risk"] == "high"
    assert destructive["reasons"] == ["destructive verb: delete"]
    assert "human approval required" in destructive["reason"]

    flagged = classify(["deployment", "group", "create", "--yes"])
    assert flagged["status"] == "approve"
    assert flagged["reasons"] == ["approval flag: --yes"]
    assert classify(["group", "create", "--FORCE"])["status"] == "approve"
    assert classify(["group", "create", "--no-wait"])["status"] == "approve"

    rejected = classify(["group", "list", "$(whoami)"])
    assert rejected["status"] == "reject"
    assert rejected["risk"] == "low"
    assert rejected["command"] == []
    assert rejected["reasons"] == [rejected["reason"]]


def test_rejects_subshell_and_brace_characters():
    for arg in ("(whoami)", "echo $HOME", "{a,b}", "a}b", "a(b"):
        assert classify(["group", "list", arg])["status"] == "reject"
    assert classify(["group", "create", "--name", "rg-dev"])["status"] == "allow"


def test_classify_many_counts_and_rejects_non_list():
    result = classify_many(
        [
            ["group", "list"],
            ["group", "delete", "--name", "rg-legacy"],
            ["group", "list", "; rm -rf /"],
            ["group", "create", "--force"],
        ]
    )
    assert result["total"] == 4
    assert result["counts"] == {"allow": 1, "approve": 2, "reject": 1}
    assert [item["index"] for item in result["items"]] == [0, 1, 2, 3]
    assert [item["decision"]["status"] for item in result["items"]] == [
        "allow", "approve", "reject", "approve"
    ]
    assert classify_many([])["counts"] == {"allow": 0, "approve": 0, "reject": 0}
    with pytest.raises(TypeError, match="list"):
        classify_many("group list")


def test_approval_queue_allow_and_reject_need_no_token():
    queue = ApprovalQueue(clock=lambda: 100.0)
    allowed = queue.request(["group", "list"])
    assert allowed["status"] == "allow"
    assert allowed["token"] is None
    rejected = queue.request(["group", "list", "; rm -rf /"])
    assert rejected["status"] == "reject"
    assert rejected["token"] is None
    assert queue.pending() == []


def test_approval_queue_single_use_approve_reject_and_expiry():
    now = [1000.0]
    events: list[dict] = []
    queue = ApprovalQueue(ttl_seconds=60, clock=lambda: now[0], on_event=events.append)

    request = queue.request(["group", "delete", "--name", "rg-legacy"])
    token = request["token"]
    assert request["status"] == "pending"
    assert token.startswith("apr_")
    assert queue.pending() == [token]
    assert queue.get(token)["status"] == "pending"

    approved = queue.approve(token)
    assert approved["status"] == "approved"
    assert approved["command"][:3] == ["az", "group", "delete"]
    assert queue.approve(token)["status"] == "already_used"
    assert queue.reject(token)["status"] == "already_used"
    assert queue.pending() == []
    assert queue.approve("apr_missing")["status"] == "not_found"

    second = queue.request(["group", "remove", "--name", "rg-old"])
    assert queue.reject(second["token"])["status"] == "rejected"
    assert queue.reject(second["token"])["status"] == "already_used"

    third = queue.request(["group", "purge", "--name", "rg-old"])
    now[0] += 61
    assert queue.get(third["token"])["status"] == "expired"
    assert queue.approve(third["token"])["status"] == "expired"
    assert queue.pending() == []

    names = [event["event"] for event in events]
    assert names.count("request_pending") == 3
    for marker in ("approved", "rejected", "expired", "not_found"):
        assert marker in names


def test_audit_log_appends_sequence_and_reports_corrupt_lines(tmp_path):
    path = tmp_path / "audit" / "events.jsonl"
    assert read_events(path) == []
    first = append_event(path, {"event": "approved", "token": "apr_1"})
    second = append_event(path, {"event": "rejected", "ts": "custom-ts", "seq": 99})
    assert first["seq"] == 1
    assert second["seq"] == 2
    assert second["ts"] != "custom-ts"
    assert first["ts"] != ""

    events = read_events(path)
    assert [event["seq"] for event in events] == [1, 2]
    assert events[0]["event"] == "approved"
    assert len(path.read_text(encoding="utf-8").splitlines()) == 2

    with pytest.raises(TypeError, match="event must be a dict"):
        append_event(path, "not a dict")

    path.write_text(path.read_text(encoding="utf-8") + "not json\n", encoding="utf-8")
    with pytest.raises(ValueError, match="line 3"):
        read_events(path)


def test_plan_parser_and_command_classification():
    assert parse_command_args('<think>draft</think>\n```json\n["group", "list"]\n```') == [
        "group", "list"
    ]
    assert parse_command_args('Use: ["group", "create", "--name", "rg-dev"] now') == [
        "group", "create", "--name", "rg-dev"
    ]
    with pytest.raises(ValueError, match="could not parse"):
        parse_command_args("group list")
    with pytest.raises(ValueError, match="JSON array of strings"):
        parse_command_args('{"group": "delete"}')
    with pytest.raises(ValueError, match="JSON array of strings"):
        parse_command_args("[1, 2]")

    plan = plan_command('["group", "delete", "--name", "rg-legacy"]')
    assert plan["args"] == ["group", "delete", "--name", "rg-legacy"]
    assert plan["decision"]["status"] == "approve"
    assert plan["decision"]["risk"] == "high"


def test_policy_cli_exit_codes():
    allowed = run_cli('["group", "list"]')
    assert allowed.returncode == 0
    assert json.loads(allowed.stdout)["status"] == "allow"

    approval = run_cli('["group", "delete", "--name", "rg-legacy"]')
    assert approval.returncode == 2
    assert json.loads(approval.stdout)["risk"] == "high"

    rejected = run_cli('["group", "list", "; rm -rf /"]')
    assert rejected.returncode == 3
    assert json.loads(rejected.stdout)["status"] == "reject"

    bad = run_cli("not json")
    assert bad.returncode == 4
    assert "invalid JSON" in json.loads(bad.stderr)["reason"]


def test_approval_card_markdown():
    approve_card = approval_card(
        classify(["group", "delete", "--name", "rg-legacy"]), note="Review carefully."
    )
    assert approve_card.startswith("## Human approval required")
    assert "- Risk: high" in approve_card
    assert "az group delete --name rg-legacy -o json" in approve_card
    assert "```bash" in approve_card
    assert "Review carefully." in approve_card

    allow_card = approval_card(classify(["group", "list"]))
    assert allow_card.startswith("## Allowed (no approval needed)")
    assert "```bash" in allow_card

    reject_card = approval_card(classify("group list"))
    assert reject_card.startswith("## Rejected by policy")
    assert "```bash" not in reject_card


def test_policy_queue_audit_flow(tmp_path):
    log = tmp_path / "audit.jsonl"
    queue = ApprovalQueue(
        on_event=lambda event: append_event(log, {"kind": "approval", **event})
    )
    plan = plan_command('["group", "delete", "--name", "rg-legacy"]')
    request = queue.request(plan["args"])
    assert request["token"]
    decision = queue.approve(request["token"])
    assert decision["status"] == "approved"

    events = read_events(log)
    assert [event["event"] for event in events] == ["request_pending", "approved"]
    assert [event["seq"] for event in events] == [1, 2]
    assert all(event["kind"] == "approval" for event in events)
    assert "Human approval required" in approval_card(plan["decision"])
