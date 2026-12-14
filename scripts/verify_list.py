#!/usr/bin/env python3
"""Check the built list files against their upstream sources before publishing.

Usage: verify_list.py <upstream_dir> <built_dir>

Both folders are laid out as build_list.py reads and writes them. Exits
non-zero, and lists every problem, if any built file:
  - (main list) is missing the Adblock header or its own Title/Homepage,
  - contains any line that isn't in upstream (beyond the rewritten header and
    the renamed sub-lists), or has upstream lines out of order,
  - lost any preprocessor directive (!#include, !#if, !#endif, ...),
  - removed too many rules (a sign the upstream format changed),
  - (main list) removed no rules at all,
  - still contains scroll-to-top sections or rules,
  - has a missing or wrong checksum,
or if the upstream main list's own checksum doesn't match, or if the main list includes a file that isn't one of our built sub-lists.
"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from build_list import (  # noqa: E402
    CHECKSUM_LINE,
    CONTACT,
    HEADER,
    OUTPUT_MAIN,
    SECTION_HEADER,
    SUBLIST_LICENSE,
    SUBLISTS,
    UPSTREAM_MAIN,
    checksum,
    includes,
    is_scroll_top_rule,
    read_lines,
    rename_line,
    stated_checksum,
)

# Highest share of upstream rules the build may remove. About 2% are removed
# from the main list today, and none from the sub-lists.
MAX_REMOVED_RATIO = 0.05


def is_rule(line: str) -> bool:
    return bool(line.strip()) and not line.startswith("!") and not line.startswith("[")


def body(lines: list[str]) -> list[str]:
    """Everything after the main list's header block (from the first section marker on)."""
    for i, line in enumerate(lines):
        if line.startswith("!-----"):
            return lines[i:]
    return []


def verify(
    upstream: list[str],
    built: list[str],
    max_removed_ratio: float = MAX_REMOVED_RATIO,
    main_list: bool = True,
) -> tuple[list[str], int, int]:
    """Check one built file. Returns (errors, rules kept, rules removed)."""
    errors: list[str] = []

    text = "\n".join(built) + "\n"
    stated = stated_checksum(text)
    if stated is None:
        errors.append("no checksum line")
    elif stated != checksum(text):
        errors.append(f"checksum mismatch: says {stated}, is {checksum(text)}")
    # Our checksum line isn't in upstream: leave it out of the comparison below.
    built = [l for l in built if not CHECKSUM_LINE.match(l)]

    if main_list:
        if not built or built[0] != "[Adblock Plus 2.0]":
            errors.append("first line is not '[Adblock Plus 2.0]'")
        for line in [*HEADER, CONTACT]:
            if line not in built[:20]:
                errors.append(f"header line missing: {line}")
        up_body, out_body = body(upstream), body(built)
        if not out_body:
            errors.append("built list has no rules section")
    else:
        if not built or built[0] != SUBLIST_LICENSE:
            errors.append(f"license line missing: {SUBLIST_LICENSE}")
        else:
            built = built[1:]
        up_body, out_body = upstream, built

    # Compare against upstream with its sub-list names already swapped for ours.
    up_body = [rename_line(l) for l in up_body]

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
    if main_list and up_rules == 0:
        errors.append("upstream list has no rules")
    elif up_rules and removed / up_rules > max_removed_ratio:
        errors.append(f"removed {removed} of {up_rules} rules, more than {max_removed_ratio:.0%}")
    if main_list and removed == 0:
        errors.append("no rules were removed")

    leftover = [l for l in out_body if SECTION_HEADER.match(l) or (is_rule(l) and is_scroll_top_rule(l))]
    for l in leftover[:20]:
        errors.append(f"scroll-to-top line left in: {l[:100]}")
    return errors, out_rules, removed


def verify_all(
    upstream_dir: Path, built_dir: Path, max_removed_ratio: float = MAX_REMOVED_RATIO
) -> tuple[list[str], list[str]]:
    """Check every built file. Returns (errors, summary lines)."""
    errors: list[str] = []
    summary: list[str] = []
    up_main = upstream_dir / UPSTREAM_MAIN
    if up_main.is_file():
        text = up_main.read_text(encoding="utf-8")
        if stated_checksum(text) != checksum(text):
            errors.append(f"upstream {UPSTREAM_MAIN}: checksum missing or wrong")

    pairs = [(UPSTREAM_MAIN, OUTPUT_MAIN, True)] + [(u, o, False) for u, o in SUBLISTS.items()]

    for up_name, out_name, main_list in pairs:
        up_path, out_path = upstream_dir / up_name, built_dir / out_name
        if not up_path.is_file() or not out_path.is_file():
            errors.append(f"{out_name}: missing {'upstream' if not up_path.is_file() else 'built'} file")
            continue
        errs, kept, removed = verify(read_lines(up_path), read_lines(out_path), max_removed_ratio, main_list)
        errors += [f"{out_name}: {e}" for e in errs]
        total = kept + removed
        summary.append(f"{out_name}: {kept} rules kept, {removed} removed ({removed / total if total else 0:.1%})")

        if main_list:
            # Every !#include must point at one of our sub-lists, and it must exist.
            for name in includes(read_lines(out_path)):
                if name not in SUBLISTS.values():
                    errors.append(f"{out_name}: includes unexpected file {name}")
                elif not (built_dir / name).is_file():
                    errors.append(f"{out_name}: includes {name}, which wasn't built")

    return errors, summary


def main() -> int:
    if len(sys.argv) != 3:
        print(__doc__, file=sys.stderr)
        return 2
    errors, summary = verify_all(Path(sys.argv[1]), Path(sys.argv[2]))
    if errors:
        print("Verification failed:", file=sys.stderr)
        for e in errors:
            print(f"  - {e}", file=sys.stderr)
        return 1
    print("OK:")
    for line in summary:
        print(f"  {line}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
