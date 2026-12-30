"""Safe parsing and classification of LLM-proposed Azure CLI arguments.

No LLM call and no command execution happen here. The plan only parses the
argument array and runs the local policy on it.
"""

from __future__ import annotations

import json
import re
from typing import Any

from policy import classify


def parse_command_args(text: str) -> list[str]:
    """Parse a JSON array of strings from LLM text, stripping think blocks and fences."""
    raw = re.sub(r"<think>.*?</think>", "", text or "", flags=re.DOTALL).strip()
    if raw.startswith("```"):
        raw = "\n".join(
            line for line in raw.splitlines() if not line.strip().startswith("```")
        ).strip()
    candidates = [raw]
    match = re.search(r"\[[\s\S]*\]", raw)
    if match and match.group(0) != raw:
        candidates.append(match.group(0))
    for candidate in candidates:
        try:
            data = json.loads(candidate)
        except json.JSONDecodeError:
            continue
        if isinstance(data, list) and all(isinstance(item, str) for item in data):
            return list(data)
        raise ValueError("command arguments must be a JSON array of strings")
    raise ValueError("could not parse a JSON array of command arguments")


def plan_command(text: str) -> dict[str, Any]:
    """Parse proposed arguments and classify them; never executes anything."""
    args = parse_command_args(text)
    return {"args": args, "decision": classify(args)}
