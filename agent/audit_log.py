"""Append-only JSONL audit log for local policy decisions.

This helper only appends records. It is not tamper-proof: anyone with file
access can edit the file, so tests check shape and order, not security.
"""

from __future__ import annotations

import json
from datetime import UTC, datetime
from pathlib import Path
from typing import Any


def _now() -> str:
    return datetime.now(UTC).isoformat()


def read_events(path: str | Path) -> list[dict[str, Any]]:
    """Read events in order. A corrupt line raises ValueError."""
    log_path = Path(path)
    if not log_path.exists():
        return []
    events: list[dict[str, Any]] = []
    for number, line in enumerate(log_path.read_text(encoding="utf-8").splitlines(), start=1):
        if not line.strip():
            continue
        try:
            record = json.loads(line)
        except json.JSONDecodeError as exc:
            raise ValueError(f"audit log line {number} is not valid JSON") from exc
        if not isinstance(record, dict):
            raise TypeError(f"audit log line {number} is not a JSON object")
        events.append(record)
    return events


def append_event(path: str | Path, event: dict[str, Any]) -> dict[str, Any]:
    """Append one event with seq and ts, and return the stored record."""
    if not isinstance(event, dict):
        raise TypeError("event must be a dict")
    log_path = Path(path)
    log_path.parent.mkdir(parents=True, exist_ok=True)
    existing = read_events(log_path)
    record = {"seq": len(existing) + 1, "ts": _now(), **event}
    record["seq"] = len(existing) + 1
    record["ts"] = _now()
    with log_path.open("a", encoding="utf-8") as handle:
        handle.write(json.dumps(record, sort_keys=True) + "\n")
    return record
