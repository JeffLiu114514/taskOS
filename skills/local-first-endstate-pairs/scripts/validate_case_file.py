from __future__ import annotations

import json
import sys
from pathlib import Path


REQUIRED_TOP_LEVEL = {"suite_id", "version", "generated_at", "cases"}
REQUIRED_CASE_FIELDS = {"id", "kind", "actions", "expected"}


def main() -> int:
    if len(sys.argv) != 2:
        print("usage: validate_case_file.py <path-to-case-file>", file=sys.stderr)
        return 2

    case_path = Path(sys.argv[1]).resolve()
    data = json.loads(case_path.read_text(encoding="utf-8"))

    missing = REQUIRED_TOP_LEVEL - set(data)
    if missing:
        print(f"missing top-level keys: {sorted(missing)}", file=sys.stderr)
        return 1

    if not isinstance(data["cases"], list) or not data["cases"]:
        print("cases must be a non-empty list", file=sys.stderr)
        return 1

    for index, case in enumerate(data["cases"]):
        missing_case_fields = REQUIRED_CASE_FIELDS - set(case)
        if missing_case_fields:
            print(
                f"case {index} ({case.get('id', '<unknown>')}) missing keys: {sorted(missing_case_fields)}",
                file=sys.stderr,
            )
            return 1
        if not isinstance(case["actions"], list) or not case["actions"]:
            print(f"case {case['id']} must contain at least one action", file=sys.stderr)
            return 1
        for action in case["actions"]:
            if "type" not in action:
                print(f"case {case['id']} has an action without type", file=sys.stderr)
                return 1

    print(f"validated {case_path}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
