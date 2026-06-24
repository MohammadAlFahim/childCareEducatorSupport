"""Guardrail eval harness (Phase 3 seed, built early).

Runs every golden case in evals/golden/*.json through the real parser + validator and asserts the
expected grounding outcome. Pure/offline (no DB, no model, no network) so it runs in CI on every
commit. Phase 3 extends this with live-model generation cases and a larger golden set.

Usage:  python evals/run_evals.py     (exit code 0 = all pass)
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

# Make the grounding package importable without an install.
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "libs" / "grounding"))

from grounding.schema import DraftParseError, parse_draft  # noqa: E402
from grounding.validator import validate_draft  # noqa: E402

GOLDEN_DIR = Path(__file__).resolve().parent / "golden"


def run_case(case: dict) -> list[str]:
    """Return a list of failure messages (empty = pass)."""
    failures: list[str] = []
    expect = case["expect"]
    try:
        draft = parse_draft(case["payload"])
    except DraftParseError as exc:
        return [f"payload failed to parse: {exc}"]

    result = validate_draft(draft, case["provided_labels"], case["notes"])
    codes = {i.code for i in result.issues}

    if result.ok != expect["ok"]:
        failures.append(f"expected ok={expect['ok']} but got ok={result.ok} (issues: {sorted(codes)})")
    for code in expect.get("must_include_codes", []):
        if code not in codes:
            failures.append(f"expected issue '{code}' but it was not raised")
    for code in expect.get("must_exclude_codes", []):
        if code in codes:
            failures.append(f"issue '{code}' should not have been raised")
    return failures


def main() -> int:
    files = sorted(GOLDEN_DIR.glob("*.json"))
    if not files:
        print("no golden cases found")
        return 1

    total_failures = 0
    for path in files:
        case = json.loads(path.read_text(encoding="utf-8"))
        failures = run_case(case)
        if failures:
            total_failures += len(failures)
            print(f"FAIL  {case['name']}")
            for f in failures:
                print(f"        - {f}")
        else:
            print(f"PASS  {case['name']}")

    print("-" * 60)
    if total_failures:
        print(f"{total_failures} eval failure(s)")
        return 1
    print(f"All {len(files)} golden cases passed.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
