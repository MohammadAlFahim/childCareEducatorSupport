"""Guardrail eval harness (Phase 3).

Runs every golden case in evals/golden/*.json through the real parser + validator and asserts the
expected grounding outcome. Covers the four contract checks from the build brief:

  (a) every citation resolves to a provided source   -> issue code 'citation_unresolved'
  (b) no uncited framework/reg claims                -> issue code 'uncited_framework_claim'
  (c) no fabricated child milestones                 -> issue code 'milestone_unsupported'
  (d) output schema valid                            -> parse_draft / DraftParseError

Pure/offline (no DB, model, or network) so it runs in CI on every commit. Exit 0 = all pass.

Golden case schema:
  {
    "name": str, "notes": str, "provided_labels": [str], "payload": {...model tool output...},
    "expect": {
       "parse_error": bool?,        # (d) expect the payload to FAIL schema parsing
       "ok": bool?,                 # expected ValidationResult.ok (no parse_error cases)
       "must_include_codes": [str], # issue codes that must be raised
       "must_exclude_codes": [str]  # issue codes that must NOT be raised
    }
  }
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "libs" / "grounding"))

from grounding.schema import DraftParseError, parse_draft  # noqa: E402
from grounding.validator import validate_draft  # noqa: E402

GOLDEN_DIR = Path(__file__).resolve().parent / "golden"


def run_case(case: dict) -> list[str]:
    """Return a list of failure messages (empty == pass)."""
    expect = case["expect"]

    # (d) schema validity
    try:
        draft = parse_draft(case["payload"])
    except DraftParseError as exc:
        if expect.get("parse_error"):
            return []  # expected schema-invalid payload
        return [f"unexpected schema/parse error: {exc}"]
    if expect.get("parse_error"):
        return ["expected a schema/parse error, but the payload parsed cleanly"]

    result = validate_draft(draft, case["provided_labels"], case["notes"])
    codes = {i.code for i in result.issues}
    failures: list[str] = []

    if "ok" in expect and result.ok != expect["ok"]:
        failures.append(f"expected ok={expect['ok']} but got ok={result.ok} (issues: {sorted(codes)})")
    for code in expect.get("must_include_codes", []):
        if code not in codes:
            failures.append(f"expected issue '{code}' but it was not raised (got: {sorted(codes)})")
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
        print(f"{'PASS' if not failures else 'FAIL'}  {case['name']}")
        for f in failures:
            print(f"        - {f}")
        total_failures += len(failures)

    print("-" * 70)
    print(f"{len(files)} golden cases · checks: (a) citations resolve  (b) no uncited claims  "
          "(c) no fabricated milestones  (d) schema valid")
    if total_failures:
        print(f"FAILED — {total_failures} regression(s)")
        return 1
    print("All golden cases passed.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
