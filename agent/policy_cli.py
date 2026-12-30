"""Command-line policy check for a proposed Azure CLI argument list.

Usage:
    python agent/policy_cli.py '["group", "list"]'

Exit codes: 0 allow, 2 approval required, 3 reject, 4 invalid input.
"""

from __future__ import annotations

import argparse
import json
import sys

from policy import classify

EXIT_BY_STATUS = {"allow": 0, "approve": 2, "reject": 3}


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Classify proposed Azure CLI arguments.")
    parser.add_argument("args_json", help='JSON array, e.g. \'["group", "list"]\'')
    parsed = parser.parse_args(argv)
    try:
        args = json.loads(parsed.args_json)
    except json.JSONDecodeError as exc:
        print(json.dumps({"status": "error", "reason": f"invalid JSON: {exc}"}), file=sys.stderr)
        return 4
    decision = classify(args)
    print(json.dumps(decision))
    return EXIT_BY_STATUS.get(decision["status"], 4)


if __name__ == "__main__":
    raise SystemExit(main())
