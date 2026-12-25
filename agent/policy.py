"""Blast-radius policy for Azure CLI commands.

Pure functions, no cloud calls. The agent runs every proposed `az` command
through ``classify`` before anything executes:

- ``reject``  - the input is not a safe argument list (shell characters, empty).
- ``approve`` - a destructive verb is present; a human must approve in the UI.
- ``allow``   - safe read or create command; the executor may run it.
"""

from __future__ import annotations

from collections.abc import Iterable
from typing import Any

DESTRUCTIVE_VERBS = {"delete", "remove", "purge", "destroy"}
SHELL_CHARS = set(";|&`$><\n\r")
MAX_ARGS = 64
MAX_ARG_LENGTH = 256


def has_shell_meta(value: str) -> bool:
    """True when a value contains characters a shell could interpret."""
    return any(ch in SHELL_CHARS for ch in value)


def validate_args(command_args: Any) -> tuple[bool, str]:
    """Check that the input is a bounded list of plain strings."""
    if not isinstance(command_args, Iterable) or isinstance(command_args, (str, bytes)):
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


def needs_approval(command_args: Iterable[str]) -> bool:
    """True when any argument is a destructive verb."""
    return any(str(arg).strip().lower() in DESTRUCTIVE_VERBS for arg in command_args)


def build_command(command_args: Iterable[str]) -> list[str]:
    """Full argv for the Azure CLI, JSON output."""
    return ["az", *[str(a) for a in command_args], "-o", "json"]


def classify(command_args: Any) -> dict[str, Any]:
    """Return the policy decision for a proposed command."""
    ok, reason = validate_args(command_args)
    if not ok:
        return {"status": "reject", "reason": reason, "command": []}
    args = [str(a) for a in command_args]
    command = build_command(args)
    if needs_approval(args):
        return {
            "status": "approve",
            "reason": "destructive operation detected; human approval required",
            "command": command,
        }
    return {"status": "allow", "reason": "no destructive verb found", "command": command}
