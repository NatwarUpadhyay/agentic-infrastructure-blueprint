"""Markdown approval card for a policy decision."""

from __future__ import annotations

import shlex
from typing import Any

TITLES = {
    "allow": "Allowed (no approval needed)",
    "approve": "Human approval required",
    "reject": "Rejected by policy",
}


def approval_card(decision: dict[str, Any], note: str = "") -> str:
    """Render a short Markdown card. It shows the command; it never runs it."""
    status = str(decision.get("status", "unknown"))
    lines = [
        f"## {TITLES.get(status, 'Policy decision')}",
        "",
        f"- Status: `{status}`",
        f"- Risk: {decision.get('risk', 'unknown')}",
        f"- Reason: {decision.get('reason', '')}",
    ]
    reasons = decision.get("reasons") or []
    if reasons:
        lines.append("- Details: " + "; ".join(str(reason) for reason in reasons))
    command = decision.get("command") or []
    if command:
        lines += ["", "```bash", shlex.join([str(part) for part in command]), "```"]
    if note:
        lines += ["", note]
    return "\n".join(lines) + "\n"
