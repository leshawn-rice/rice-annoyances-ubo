#!/usr/bin/env python3
"""Build annoyances-list.txt from Fanboy's Annoyance list, minus scroll-to-top rules.

Usage: build_list.py <upstream.txt> <output.txt>

Removal happens in two passes:
  1. Whole "Scroll to top" sections (header comment up to the next non-blank
     comment or empty line).
  2. Any remaining rule or comment that looks like a back-to-top button
     (e.g. ##.back-to-top, ###gotop, /scroll-top.png).
"""
import re
import sys

SECTION_HEADER = re.compile(r"^!+\s*-+\s*scroll\s*to\s*top", re.I)

# Patterns that identify a scroll/back-to-top button. NOLOWER is a
# case-sensitive "not preceded by a lowercase letter" check: it keeps words like
# "desktop", "remove top" and "homepage__top" out, but still allows camelCase
# starts like "FJToTop".
NOLOWER = r"(?<!(?-i:[a-z]))"
SCROLL_TOP = re.compile(
    rf"""
      scroll[\s_-]*(?:to[\s_-]*)?top
    | scroll[\s_-]*up
    | {NOLOWER}(?:back|goto|go|jump|up|move|page|btn)[\s_-]*(?:2|to)?[\s_-]*top
    | {NOLOWER}to[\s_-]*top
    | {NOLOWER}top[\s_-]*(?:btn|button)(?!s)
    | arrow[\s_-]*(?:go[\s_-]*)?(?:up|top)
    | {NOLOWER}btt(?![a-z])
    """,
    re.I | re.X,
)

# Rules matching SCROLL_TOP that are about something else (share bars, promo
# banners, cookie notices, ...) are kept.
NOT_SCROLL_TOP = re.compile(
    r"share|shr|social|facebook|twitter|pinterest|cookie|popup|newsletter|promo|announcement|grid|header",
    re.I,
)


def is_scroll_top_rule(line: str) -> bool:
    # Never drop exception rules: they only un-hide or un-block things.
    if line.startswith("@@") or re.search(r"#@[#?$%]?#", line):
        return False
    t = target(line)
    return bool(SCROLL_TOP.search(t)) and not NOT_SCROLL_TOP.search(t)

# Header lines from upstream that are replaced or dropped.
DROP_HEADER = re.compile(r"^! (Checksum:|Title:|Homepage:|Please report|Email:|Forums:)")

HEADER = [
    "! Title: Rice Annoyance List",
    "! Homepage: https://github.com/leshawn-rice/rice-annoyances-ubo",
]
BASED_ON = "! Based on Fanboy's Annoyance list @ https://easylist.to/"


def is_bare_comment(line: str) -> bool:
    return line.strip() in ("!", "!!")


def target(line: str) -> str:
    """Part of a rule to test: the selector for cosmetic rules, else the whole line."""
    m = re.search(r"#[@?$%]?#", line)
    return line[m.end():] if m else line


def build(lines: list[str]) -> tuple[list[str], int, int]:
    out: list[str] = []
    in_section = False
    sections = 0
    removed = 0
    header_done = False
    header_written = based_on_written = False

    for line in lines:
        # Rewrite the leading header block (everything before the first section marker).
        if not header_done:
            if line.startswith("!-----"):
                header_done = True
                # Upstream had no Title/License line: still add our own header.
                if not header_written:
                    out.extend(HEADER)
                if not based_on_written:
                    out.extend([BASED_ON, "!"])
            else:
                if DROP_HEADER.match(line):
                    if line.startswith("! Title:") and not header_written:
                        out.extend(HEADER)
                        header_written = True
                    continue
                if line.startswith("! License:"):
                    out.extend([line, "!", BASED_ON])
                    based_on_written = True
                    continue
                out.append(line)
                continue

        if SECTION_HEADER.match(line):
            in_section = True
            sections += 1
            removed += 1
            continue

        if in_section:
            ends = line.strip() == "" or (line.startswith("!") and not is_bare_comment(line))
            if not ends:
                if not is_bare_comment(line):
                    removed += 1
                continue
            in_section = False

        if line.strip() and not is_bare_comment(line) and not line.startswith("!#"):
            if is_scroll_top_rule(line):
                removed += 1
                continue

        out.append(line)

    # Collapse runs of bare "!" lines left behind by removed sections.
    collapsed: list[str] = []
    for line in out:
        if is_bare_comment(line) and collapsed and is_bare_comment(collapsed[-1]):
            continue
        collapsed.append(line)
    return collapsed, sections, removed


def main() -> int:
    src, dst = sys.argv[1], sys.argv[2]
    with open(src, encoding="utf-8") as f:
        lines = f.read().splitlines()

    if not lines or not lines[0].startswith("[Adblock"):
        print("Upstream file does not look like an Adblock list", file=sys.stderr)
        return 1

    out, sections, removed = build(lines)
    if sections == 0:
        # Upstream format changed; fail rather than publish an unfiltered list.
        print("No 'Scroll to top' sections found in upstream list", file=sys.stderr)
        return 1

    with open(dst, "w", encoding="utf-8", newline="\n") as f:
        f.write("\n".join(out) + "\n")
    print(f"Removed {sections} sections, {removed} lines total")
    return 0


if __name__ == "__main__":
    sys.exit(main())
