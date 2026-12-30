"""Blast-radius policy for Azure CLI commands.

Pure functions, no cloud calls. The agent runs every proposed `az` command
through ``classify`` before anything executes:

- ``reject``  - the input is not a safe argument list (shell characters, empty).
- ``approve`` - a destructive verb or an approval flag is present; a human must
  approve in the UI.
- ``allow``   - safe read or create command; the executor may run it.
"""

from __future__ import annotations

from collections.abc import Iterable
from typing import Any

DESTRUCTIVE_VERBS = {"delete", "remove", "purge", "destroy"}
# Flags that skip confirmation or change safety behavior need a human look.
APPROVAL_FLAGS = {"--yes", "--force", "--no-wait"}
SHELL_CHARS = set(";|&`$><\n\r(){}")
MAX_ARGS = 64
MAX_ARG_LENGTH = 256


def has_shell_meta(value: str) -> bool:
    """True when a value contains characters a shell could interpret."""
    return any(ch in SHELL_CHARS for ch in value)


def validate_args(command_args: Any) -> tuple[bool, str]:
    """Check that the input is a bounded list of plain strings."""
    if not isinstance(command_args, (list, tuple)):
        return False, "command must be a list of arguments"
    args = list(command_args)
    if not args:
        return False, "command is empty"
    if len(args) > MAX_ARGS:
        return False, f"command has more than {MAX_ARGS} arguments"
    for arg in args:
        if not isinstance(arg, str) or not arg.strip():
            return False, "every argument must be a non-empty string"
        if len(arg) > MAX_ARG_LENGTH:
            return False, "argument is too long"
        if has_shell_meta(arg):
            return False, f"shell character in argument: {arg!r}"
    return True, ""


def _approval_triggers(command_args: Iterable[str]) -> tuple[list[str], list[str]]:
    """Return sorted destructive verbs and approval flags found in the args."""
    cleaned = [str(arg).strip().lower() for arg in command_args]
    verbs = sorted({arg for arg in cleaned if arg in DESTRUCTIVE_VERBS})
    flags = sorted({arg for arg in cleaned if arg in APPROVAL_FLAGS})
    return verbs, flags


def needs_approval(command_args: Iterable[str]) -> bool:
    """True when any argument is a destructive verb or an approval flag."""
    verbs, flags = _approval_triggers(command_args)
    return bool(verbs or flags)


def build_command(command_args: Iterable[str]) -> list[str]:
    """Full argv for the Azure CLI, JSON output."""
    return ["az", *[str(a) for a in command_args], "-o", "json"]


def classify(command_args: Any) -> dict[str, Any]:
    """Return the policy decision for a proposed command."""
    ok, reason = validate_args(command_args)
    if not ok:
        return {
            "status": "reject",
            "reason": reason,
            "command": [],
            "risk": "low",
            "reasons": [reason],
        }
    args = [str(a) for a in command_args]
    command = build_command(args)
    verbs, flags = _approval_triggers(args)
    if verbs or flags:
        reasons = []
        if verbs:
            reasons.append("destructive verb: " + ", ".join(verbs))
        if flags:
            reasons.append("approval flag: " + ", ".join(flags))
        return {
            "status": "approve",
            "reason": "human approval required; " + "; ".join(reasons),
            "command": command,
            "risk": "high",
            "reasons": reasons,
        }
    return {
        "status": "allow",
        "reason": "no destructive verb or approval flag found",
        "command": command,
        "risk": "low",
        "reasons": [],
    }


def classify_many(commands: Any) -> dict[str, Any]:
    """Classify a list of proposed commands and return per-item and total counts."""
    if not isinstance(commands, (list, tuple)):
        raise TypeError("commands must be a list of argument lists")
    items = []
    counts = {"allow": 0, "approve": 0, "reject": 0}
    for index, command in enumerate(commands):
        decision = classify(command)
        counts[decision["status"]] += 1
        items.append({"index": index, "decision": decision})
    return {"items": items, "counts": counts, "total": len(items)}
