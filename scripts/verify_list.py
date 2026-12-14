#!/usr/bin/env python3
"""Check a built list against its upstream source before it is published.

Usage: verify_list.py <upstream.txt> <built.txt>

Exits non-zero, and lists every problem, if the built list:
  - is missing the Adblock header or its own Title/Homepage,
  - contains any line that isn't in upstream (beyond the rewritten header),
    or has upstream lines out of order,
  - lost any preprocessor directive (!#include, !#if, !#endif, ...),
  - removed too many rules (a sign the upstream format changed),
  - still contains scroll-to-top sections or rules.
"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from build_list import HEADER, SECTION_HEADER, is_scroll_top_rule  # noqa: E402

# Highest share of upstream rules the build may remove. About 2% are removed today.
MAX_REMOVED_RATIO = 0.05


def is_rule(line: str) -> bool:
    return bool(line.strip()) and not line.startswith("!") and not line.startswith("[")


def body(lines: list[str]) -> list[str]:
    """Everything after the header block (from the first section marker on)."""
    for i, line in enumerate(lines):
        if line.startswith("!-----"):
            return lines[i:]
    return []


def verify(
    upstream: list[str], built: list[str], max_removed_ratio: float = MAX_REMOVED_RATIO
) -> tuple[list[str], int, int]:
    """Return (errors, rules kept, rules removed)."""
    errors: list[str] = []

    if not built or built[0] != "[Adblock Plus 2.0]":
        errors.append("first line is not '[Adblock Plus 2.0]'")
    for line in HEADER:
        if line not in built[:20]:
            errors.append(f"header line missing: {line}")

    up_body, out_body = body(upstream), body(built)
    if not out_body:
        errors.append("built list has no rules section")

    # The built body must be upstream's body with lines removed, nothing added or reordered.
    j = 0
    for n, line in enumerate(out_body):
        while j < len(up_body) and up_body[j] != line:
            j += 1
        if j == len(up_body):
            errors.append(f"line {n} is not in upstream or is out of order: {line[:100]}")
            break
        j += 1

    directives = [l for l in up_body if l.startswith("!#")]
    kept = [l for l in out_body if l.startswith("!#")]
    if directives != kept:
        errors.append(f"preprocessor directives changed ({len(directives)} upstream, {len(kept)} built)")

    up_rules = sum(map(is_rule, up_body))
    out_rules = sum(map(is_rule, out_body))
    removed = up_rules - out_rules
    if up_rules == 0 or removed / up_rules > max_removed_ratio:
        errors.append(f"removed {removed} of {up_rules} rules, more than {max_removed_ratio:.0%}")
    if removed == 0:
        errors.append("no rules were removed")

    leftover = [l for l in out_body if SECTION_HEADER.match(l) or (is_rule(l) and is_scroll_top_rule(l))]
    for l in leftover[:20]:
        errors.append(f"scroll-to-top line left in: {l[:100]}")
    return errors, out_rules, removed


def main() -> int:
    upstream = Path(sys.argv[1]).read_text(encoding="utf-8").splitlines()
    built = Path(sys.argv[2]).read_text(encoding="utf-8").splitlines()
    errors, out_rules, removed = verify(upstream, built)
    if errors:
        print("Verification failed:", file=sys.stderr)
        for e in errors:
            print(f"  - {e}", file=sys.stderr)
        return 1
    print(f"OK: {out_rules} rules kept, {removed} removed ({removed / (out_rules + removed):.1%})")
    return 0


if __name__ == "__main__":
    sys.exit(main())
