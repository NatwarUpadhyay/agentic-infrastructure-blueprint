"""In-memory approval queue for human-in-the-loop command execution.

Each request that needs approval gets a random token, a TTL, and a single use.
The queue does not execute commands and does not call a cloud service. It
records a small state machine: pending -> approved, rejected, or expired.
State is process-local; a restart loses pending requests.
"""

from __future__ import annotations

import time
import uuid
from collections.abc import Callable
from typing import Any

from policy import classify

DEFAULT_TTL_SECONDS = 900


class ApprovalQueue:
    """Single-use approval tokens for policy decisions that need a human."""

    def __init__(
        self,
        ttl_seconds: int = DEFAULT_TTL_SECONDS,
        clock: Callable[[], float] | None = None,
        on_event: Callable[[dict[str, Any]], None] | None = None,
    ) -> None:
        self.ttl_seconds = max(1, int(ttl_seconds))
        self._clock = clock or time.time
        self._on_event = on_event
        self._records: dict[str, dict[str, Any]] = {}

    def _emit(self, event: str, **fields: Any) -> None:
        if self._on_event is not None:
            self._on_event({"event": event, **fields})

    def _expire(self, record: dict[str, Any]) -> dict[str, Any]:
        if record["state"] == "pending" and self._clock() >= record["expires"]:
            record["state"] = "expired"
            self._emit("expired", token=record["token"])
        return record

    def request(self, command_args: Any) -> dict[str, Any]:
        """Classify a proposed command and create a token only when approval is needed."""
        decision = classify(command_args)
        if decision["status"] != "approve":
            self._emit("request_" + decision["status"])
            return {"status": decision["status"], "token": None, "decision": decision}
        token = "apr_" + uuid.uuid4().hex[:12]
        now = self._clock()
        self._records[token] = {
            "token": token,
            "decision": decision,
            "created": now,
            "expires": now + self.ttl_seconds,
            "state": "pending",
        }
        self._emit("request_pending", token=token)
        return {"status": "pending", "token": token, "decision": decision}

    def get(self, token: str) -> dict[str, Any] | None:
        """Return the current record for a token, or None."""
        record = self._records.get(token)
        if record is None:
            return None
        self._expire(record)
        return {
            "token": token,
            "status": record["state"],
            "expires": record["expires"],
            "decision": record["decision"],
        }

    def pending(self) -> list[str]:
        """Tokens that are still waiting for a human and are not expired."""
        return sorted(
            token
            for token, record in self._records.items()
            if self._expire(record)["state"] == "pending"
        )

    def _decide(self, token: str, state: str) -> dict[str, Any]:
        record = self._records.get(token)
        if record is None:
            self._emit("not_found", token=token)
            return {"status": "not_found", "token": token}
        self._expire(record)
        if record["state"] != "pending":
            previous = record["state"]
            status = "already_used" if previous in {"approved", "rejected"} else previous
            return {"status": status, "token": token, "previous": previous}
        record["state"] = state
        self._emit(state, token=token)
        return {
            "status": state,
            "token": token,
            "command": record["decision"]["command"],
        }

    def approve(self, token: str) -> dict[str, Any]:
        """Approve a pending token once and return the command arguments."""
        return self._decide(token, "approved")

    def reject(self, token: str) -> dict[str, Any]:
        """Reject a pending token once."""
        return self._decide(token, "rejected")
