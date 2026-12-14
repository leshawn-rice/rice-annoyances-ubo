#!/usr/bin/env python3
"""Build the list files from Fanboy's Annoyance list, minus scroll-to-top rules.

Usage:
  build_list.py <upstream_dir> <output_dir>
  build_list.py --upstream-files   (print the upstream file names, one per line)
  build_list.py --output-files     (print the output file names, one per line)

<upstream_dir> must hold the upstream main list and every sub-list it pulls in
with !#include. Each is written to <output_dir> under our own name, and the
main list's !#include lines are rewritten to match.

Removal happens in two passes:
  1. Whole "Scroll to top" sections (header comment up to the next non-blank
     comment or empty line).
  2. Any remaining rule or comment that looks like a back-to-top button
     (e.g. ##.back-to-top, ###gotop, /scroll-top.png).
"""
import base64
import hashlib
import re
import sys
from pathlib import Path

UPSTREAM_MAIN = "fanboy-annoyance.txt"
OUTPUT_MAIN = "annoyances-list.txt"

# Upstream sub-list -> our file. uBO only follows !#include to files in the
# same folder as the list, so these sit next to annoyances-list.txt.
SUBLISTS = {
    "fanboy_annoyance_specific_uBO.txt": "annoyances-specific-ubo.txt",
    "fanboy_social_specific_uBO.txt": "social-specific-ubo.txt",
    "easylist_cookie_specific_uBO.txt": "cookie-specific-ubo.txt",
    "fanboy_newsletter_specific_uBO.txt": "newsletter-specific-ubo.txt",
}

INCLUDE = re.compile(r"^!#include +(\S+)")

# Adblock Plus list checksum: the same algorithm as Fanboy/EasyList (and ABP's
# addChecksum.py), so the value can be checked the same way.
CHECKSUM_LINE = re.compile(r"^\s*!\s*checksum[\s\-:]+([\w\+\/=]+).*(?:\n|$)", re.I | re.M)


def checksum(text: str) -> str:
    """Checksum of a list's text, ignoring any checksum line already in it."""
    data = text.replace("\r", "")
    data = re.sub(r"\n+", "\n", data)
    data = CHECKSUM_LINE.sub("", data)
    digest = hashlib.md5(data.encode("utf-8")).digest()
    return base64.b64encode(digest).decode("ascii").rstrip("=")


def stated_checksum(text: str) -> str | None:
    m = CHECKSUM_LINE.search(text)
    return m.group(1) if m else None


def add_checksum(lines: list[str]) -> list[str]:
    """Replace any checksum line with a fresh one, after the [Adblock ...] line if there is one."""
    lines = [l for l in lines if not CHECKSUM_LINE.match(l)]
    at = 1 if lines and lines[0].startswith("[Adblock") else 0
    lines.insert(at, "! Checksum: " + checksum("\n".join(lines) + "\n"))
    return lines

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

# Header lines from upstream that are replaced: Title and Homepage by ours,
# Checksum by one calculated for our file when it is written, and EasyList's
# contact lines (Please report / Email / Forums) by CONTACT alone.
DROP_HEADER = re.compile(r"^! (Checksum:|Title:|Homepage:|Please report|Email:|Forums:)")

HEADER = [
    "! Title: Rice Annoyance List",
    "! Homepage: https://github.com/leshawn-rice/rice-annoyances-ubo",
]
BASED_ON = "! Based on Fanboy's Annoyance list @ https://easylist.to/"
# Sub-lists have no header upstream; each of ours starts with this license line
# (plus the checksum), so it carries the license wherever it is served.
SUBLIST_LICENSE = "! License: http://creativecommons.org/licenses/by/3.0/"
CONTACT = "! Report problems with this list: https://github.com/leshawn-rice/rice-annoyances-ubo/issues"


def is_bare_comment(line: str) -> bool:
    return line.strip() in ("!", "!!")


def target(line: str) -> str:
    """Part of a rule to test: the selector for cosmetic rules, else the whole line."""
    m = re.search(r"#[@?$%]?#", line)
    return line[m.end():] if m else line


def includes(lines: list[str]) -> list[str]:
    """File names pulled in by !#include, in order."""
    return [m.group(1) for l in lines if (m := INCLUDE.match(l))]


def rename_line(line: str) -> str:
    """Point an upstream !#include, or a sub-list's "! <filename>" title, at our file."""
    m = INCLUDE.match(line)
    if m and m.group(1) in SUBLISTS:
        return f"!#include {SUBLISTS[m.group(1)]}"
    if line.startswith("! ") and line[2:] in SUBLISTS:
        return f"! {SUBLISTS[line[2:]]}"
    return line


def build(lines: list[str], main_list: bool = True) -> tuple[list[str], int, int]:
    """Filter one list. main_list=False is for sub-lists, which have no header."""
    out: list[str] = []
    in_section = False
    sections = 0
    removed = 0
    header_done = not main_list
    header_written = based_on_written = contact_written = False

    for line in map(rename_line, lines):
        # Rewrite the leading header block (everything before the first section marker).
        if not header_done:
            if line.startswith("!-----"):
                header_done = True
                # Upstream had no Title/License line: still add our own header.
                if not header_written:
                    out.extend(HEADER)
                if not based_on_written:
                    out.extend([BASED_ON, "!"])
                if not contact_written:
                    out.extend([CONTACT, "!"])
            else:
                if DROP_HEADER.match(line):
                    if line.startswith("! Title:") and not header_written:
                        out.extend(HEADER)
                        header_written = True
                    if line.startswith(("! Please report", "! Email:", "! Forums:")) and not contact_written:
                        out.append(CONTACT)
                        contact_written = True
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

    if not main_list:
        out.insert(0, SUBLIST_LICENSE)

    # Collapse runs of bare "!" lines left behind by removed sections.
    collapsed: list[str] = []
    for line in out:
        if is_bare_comment(line) and collapsed and is_bare_comment(collapsed[-1]):
            continue
        collapsed.append(line)
    return collapsed, sections, removed


def read_lines(path: Path) -> list[str]:
    return path.read_text(encoding="utf-8").splitlines()


def write_lines(path: Path, lines: list[str]) -> None:
    with open(path, "w", encoding="utf-8", newline="\n") as f:
        f.write("\n".join(lines) + "\n")


def looks_like_html(lines: list[str]) -> bool:
    first = next((l for l in lines if l.strip()), "")
    return first.lstrip().startswith("<")


def build_all(upstream_dir: Path) -> tuple[dict[str, list[str]], list[str]]:
    """Build every output file. Returns ({output name: lines}, errors).

    Nothing should be written if errors is non-empty.
    """
    errors: list[str] = []
    outputs: dict[str, list[str]] = {}

    main_path = upstream_dir / UPSTREAM_MAIN
    if not main_path.is_file():
        return {}, [f"missing upstream file {UPSTREAM_MAIN}"]
    lines = read_lines(main_path)
    if not lines or not lines[0].startswith("[Adblock"):
        return {}, ["Upstream file does not look like an Adblock list"]

    # Check the download against the checksum Fanboy publishes in the list.
    text = main_path.read_text(encoding="utf-8")
    stated = stated_checksum(text)
    if stated is None:
        errors.append(f"upstream {UPSTREAM_MAIN} has no checksum")
    elif stated != checksum(text):
        errors.append(f"upstream {UPSTREAM_MAIN} checksum mismatch: says {stated}, is {checksum(text)}")

    found = includes(lines)
    unknown = [n for n in found if n not in SUBLISTS]
    missing = [n for n in SUBLISTS if n not in found]
    if unknown:
        # A new sub-list upstream: needs a name in SUBLISTS before it can be served.
        errors.append(f"upstream includes unknown sub-lists: {', '.join(unknown)}")
    if missing:
        errors.append(f"upstream no longer includes: {', '.join(missing)}")

    out, sections, removed = build(lines)
    if sections == 0:
        # Upstream format changed; fail rather than publish an unfiltered list.
        errors.append("No 'Scroll to top' sections found in upstream list")
    outputs[OUTPUT_MAIN] = out
    print(f"{OUTPUT_MAIN}: removed {sections} sections, {removed} lines total")

    for name, ours in SUBLISTS.items():
        path = upstream_dir / name
        if not path.is_file():
            errors.append(f"missing upstream file {name}")
            continue
        sub = read_lines(path)
        if not any(l.strip() for l in sub) or looks_like_html(sub):
            errors.append(f"upstream file {name} is empty or not a filter list")
            continue
        out, _, removed = build(sub, main_list=False)
        outputs[ours] = out
        print(f"{ours}: removed {removed} lines")

    return outputs, errors


def main() -> int:
    if sys.argv[1:] == ["--upstream-files"]:
        print("\n".join([UPSTREAM_MAIN, *SUBLISTS]))
        return 0
    if sys.argv[1:] == ["--output-files"]:
        print("\n".join([OUTPUT_MAIN, *SUBLISTS.values()]))
        return 0
    if len(sys.argv) != 3:
        print(__doc__, file=sys.stderr)
        return 2

    upstream_dir, output_dir = Path(sys.argv[1]), Path(sys.argv[2])
    outputs, errors = build_all(upstream_dir)
    if errors:
        for e in errors:
            print(e, file=sys.stderr)
        return 1

    output_dir.mkdir(parents=True, exist_ok=True)
    for name, lines in outputs.items():
        write_lines(output_dir / name, add_checksum(lines))
    return 0


if __name__ == "__main__":
    sys.exit(main())
