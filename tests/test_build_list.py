import io
import re
import shutil
import sys
import tempfile
import unittest
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "scripts"))

import build_list as b  # noqa: E402

FIXTURE_DIR = Path(__file__).resolve().parent / "fixtures" / "upstream"
FIXTURE = FIXTURE_DIR / b.UPSTREAM_MAIN


def load_fixture() -> list[str]:
    return FIXTURE.read_text(encoding="utf-8").splitlines()


class ScrollTopPatternTest(unittest.TestCase):
    SCROLL_TOP = [
        "##.back-to-top",
        "###backtotop",
        "##.scroll-top",
        "##.scroll_to_top",
        "###scrolltotop",
        "##.scrollUP",
        "##.hc_scrollup",
        "###gotop",
        "##.go_top",
        "##.goto-top",
        "##.gototopdesk",
        "###jumptotop",
        "###UpToTopButton",
        "##.moveToTop",
        "##.footer_pagetop",
        "###js-pageTop",
        "###btn-top",
        "##.com-back2top",
        "###toTop",
        "###FJToTop",
        "##.to-top-container",
        "##.float_totop",
        "###topBtn",
        "##.custom-topbutton",
        "##.top-button",
        "##.arrowup",
        "##.ArrowGoTop",
        "##.walla-icon-arrow-up",
        "###BTT",
        '##[aria-label="Scroll to top"]',
        "/scroll-to-top.png",
        "||scrolltotop.com^$third-party",
    ]
    NOT_SCROLL_TOP = [
        "##.desktop-buttons-row",  # "desktop" contains "top"
        "##.laptop-deals",
        "##.stop-autoplay",
        "##.homepage__top-grid",  # "page" inside a word
        "##.cAnnouncementPageTop",
        "##.top-buttons",  # plural: a toolbar, not one button
        "##.toplinks",
        "##.top-banner",
        "##.sticky-top",
        "##.button",
        "##.subscribe",
    ]

    def test_matches_scroll_top_selectors(self):
        for rule in self.SCROLL_TOP:
            with self.subTest(rule=rule):
                self.assertRegex(b.target(rule), b.SCROLL_TOP)

    def test_ignores_other_selectors(self):
        for rule in self.NOT_SCROLL_TOP:
            with self.subTest(rule=rule):
                self.assertNotRegex(b.target(rule), b.SCROLL_TOP)

    def test_matches_only_the_selector_of_cosmetic_rules(self):
        # The domain contains "scrolltop", but the selector doesn't.
        self.assertFalse(b.is_scroll_top_rule("scrolltop.example##.newsletter-box"))
        self.assertTrue(b.is_scroll_top_rule("example.com##.back-to-top"))


class IsScrollTopRuleTest(unittest.TestCase):
    def test_keeps_exception_rules(self):
        for rule in [
            "@@||example.net/js/backtotop.js$script",
            "example.net#@#.back-to-top",
            "example.net#@?#.back-to-top:not(body)",
        ]:
            with self.subTest(rule=rule):
                self.assertFalse(b.is_scroll_top_rule(rule))

    def test_keeps_rules_about_other_things(self):
        for rule in [
            "example.com###share_btn_top",
            "example.com##.social-top-btn",
            "example.com##.pinterest-top-button",
            "example.com###pq-page-top-cookie",
            "example.com##.sliding-popup-top",
            "example.com##.popup-top-header",
            "reddit.com##xpromo-top-button",
        ]:
            with self.subTest(rule=rule):
                self.assertFalse(b.is_scroll_top_rule(rule))

    def test_drops_scroll_top_rules(self):
        for rule in [
            "rawstory.com##.go-top-btn",
            "example.com###back-to-top",
            "||it.hisamitsu/common/img/pageTop.jpg",
        ]:
            with self.subTest(rule=rule):
                self.assertTrue(b.is_scroll_top_rule(rule))


class TargetTest(unittest.TestCase):
    def test_cosmetic_rules(self):
        self.assertEqual(b.target("example.com##.foo"), ".foo")
        self.assertEqual(b.target("example.com###foo"), "#foo")
        self.assertEqual(b.target("example.com#@#.foo"), ".foo")
        self.assertEqual(b.target("example.com#?#.foo:has(.bar)"), ".foo:has(.bar)")
        self.assertEqual(b.target("example.com#$#.foo { display: none; }"), ".foo { display: none; }")

    def test_network_rules(self):
        self.assertEqual(b.target("||example.com/a.js$script"), "||example.com/a.js$script")


class BuildTest(unittest.TestCase):
    def setUp(self):
        self.upstream = load_fixture()
        self.out, self.sections, self.removed = b.build(self.upstream)

    def test_rewrites_header(self):
        header = self.out[: self.out.index("!--------------------------General blocking rules-----------------------------!")]
        self.assertEqual(header[0], "[Adblock Plus 2.0]")
        self.assertIn("! Title: Rice Annoyance List", header)
        self.assertIn("! Homepage: https://github.com/leshawn-rice/rice-annoyances-ubo", header)
        self.assertIn("! Based on Fanboy's Annoyance list @ https://easylist.to/", header)
        self.assertIn("! Version: 202601010000", header)
        self.assertIn("! Last modified: 2026-01-01 00:00 UTC", header)
        self.assertIn("! License: http://creativecommons.org/licenses/by/3.0/", header)
        self.assertIn("! Expires: 9 days (update frequency)", header)
        self.assertEqual(header.count(b.CONTACT), 1)
        # No email address of anyone's in the header.
        self.assertFalse([l for l in header if re.search(r"[\w.+-]+@[\w-]+\.[\w.]+", l)])
        for dropped in [
            f"! Checksum: {b.stated_checksum(FIXTURE.read_text())}",
            "! Please report any unblocked content or problems by email or in our forums",
            "! Email: easylist@protonmail.com",
            "! Forums: https://forums.lanik.us/",
            "! Title: Fanboy's Annoyance List",
            "! Homepage: https://easylist.to/",
        ]:
            with self.subTest(dropped=dropped):
                self.assertNotIn(dropped, header)

    def test_adds_header_when_upstream_has_no_title_or_license(self):
        upstream = [l for l in self.upstream if not l.startswith(("! Title:", "! License:"))]
        out, _, _ = b.build(upstream)
        header = out[: out.index("!--------------------------General blocking rules-----------------------------!")]
        for line in b.HEADER + [b.BASED_ON, b.CONTACT]:
            with self.subTest(line=line):
                self.assertEqual(header.count(line), 1)

    def test_adds_contact_when_upstream_has_no_contact_lines(self):
        upstream = [l for l in self.upstream if not l.startswith(("! Please report", "! Email:", "! Forums:"))]
        out, _, _ = b.build(upstream)
        header = out[: out.index("!--------------------------General blocking rules-----------------------------!")]
        self.assertEqual(header.count(b.CONTACT), 1)

    def test_contact_written_once_without_please_report_line(self):
        upstream = [l for l in self.upstream if not l.startswith("! Please report")]
        out, _, _ = b.build(upstream)
        self.assertEqual(out.count(b.CONTACT), 1)
        self.assertNotIn("! Email: easylist@protonmail.com", out)

    def test_counts_every_section(self):
        self.assertEqual(self.sections, 4)

    def test_removes_section_headers_and_contents(self):
        for line in [
            "! ---------- Scroll To Top Buttons ----------",
            "!! ---------- Scroll to top ----------",
            "/avada-to-top.js",
            "/sbtt.js",  # no scroll-top keyword: removed only because it is in a section
            "/hs.go-to.js",
            "###ArrowToTop",
            "##.go-to-bottom",
            "||dailypioneer.com/images/top.png",
            "bcm.edu###BTT",
            'kitguru.net##[title="Scroll To Top"]',
        ]:
            with self.subTest(line=line):
                self.assertNotIn(line, self.out)

    def test_section_ends_at_next_comment(self):
        for line in [
            "! Test filters for embeded/in-article video ads",
            "/video-ad-test.js",
            "! ziprecruiter.com widget",
            "##.zr-widget",
            "! fanboy_annoyance_thirdparty.txt",
            "||thirdparty.example/popup.js$third-party",
            "!! .spu-bg",
            "laluce.news##.spu-bg",
        ]:
            with self.subTest(line=line):
                self.assertIn(line, self.out)

    def test_removes_scroll_top_rules_outside_sections(self):
        for line in [
            "!! #btn-top",
            "olx.ua###btn-top",
            "rawstory.com##.go-top-btn",
            'docs.github.com##[aria-label="Scroll to top"]',
            "focusjunior.it###FJToTop",
            "avvenire.it##.moveToTop",
            "automobile.it##.ArrowGoTop",
        ]:
            with self.subTest(line=line):
                self.assertNotIn(line, self.out)

    def test_keeps_everything_else(self):
        for line in [
            "/snowstorm.js",
            "##.rss-footer",
            "example.com##.desktop-buttons-row",
            "example.com###share_btn_top",
            "example.com##.pinterest-top-button",
            "example.com##.homepage__top-grid",
            "example.com##.top-buttons",
            "@@||example.net/js/backtotop.js$script",
            "example.net#@#.back-to-top",
            "! jp-m.banggood.com (remove top empty space on mobile)",
            "!#include annoyances-specific-ubo.txt",
            "!#include social-specific-ubo.txt",
            "!#include cookie-specific-ubo.txt",
            "!#include newsletter-specific-ubo.txt",
            "!#if env_mobile",
            "mobile.example##.app-banner",
            "!#endif",
            "italia.it##.cookie-banner",
            "",
        ]:
            with self.subTest(line=line):
                self.assertIn(line, self.out)

    def test_keeps_order(self):
        body = [l for l in self.out if l in self.upstream]
        positions = [self.upstream.index(l) for l in body if l not in ("!", "")]
        self.assertEqual(positions, sorted(positions))

    def test_collapses_repeated_bare_comments(self):
        for a, c in zip(self.out, self.out[1:]):
            self.assertFalse(b.is_bare_comment(a) and b.is_bare_comment(c), (a, c))

    def test_counts_removed_lines(self):
        renamed = [b.rename_line(l) for l in self.upstream]
        removed = [l for l in renamed if l not in self.out and l.strip() not in ("!", "!!")]
        header_lines = [l for l in removed if b.DROP_HEADER.match(l)]
        self.assertEqual(self.removed, len(removed) - len(header_lines))

    def test_is_idempotent_on_rules(self):
        # Building from the built list removes no further rules.
        _, sections, removed = b.build(self.out)
        self.assertEqual((sections, removed), (0, 0))

    def test_no_section_header_means_no_sections(self):
        lines = [l for l in self.upstream if not b.SECTION_HEADER.match(l)]
        _, sections, _ = b.build(lines)
        self.assertEqual(sections, 0)


class ChecksumTest(unittest.TestCase):
    def test_known_value(self):
        # Same algorithm as Adblock Plus's addChecksum.py: MD5 of the text with
        # \r removed, blank lines collapsed and the checksum line dropped,
        # base64 without padding.
        import base64, hashlib
        text = "[Adblock Plus 2.0]\n! Checksum: whatever\n! Title: X\n\n\n##.ad\r\n"
        expected = base64.b64encode(hashlib.md5(b"[Adblock Plus 2.0]\n! Title: X\n##.ad\n").digest()).decode().rstrip("=")
        self.assertEqual(b.checksum(text), expected)

    def test_matches_upstream_fixture(self):
        text = FIXTURE.read_text()
        self.assertEqual(b.stated_checksum(text), b.checksum(text))

    def test_ignores_line_endings_and_blank_lines(self):
        self.assertEqual(b.checksum("a\nb\n"), b.checksum("a\r\n\r\n\nb\n"))

    def test_changes_with_content(self):
        self.assertNotEqual(b.checksum("##.a\n"), b.checksum("##.b\n"))

    def test_stated_checksum(self):
        self.assertEqual(b.stated_checksum("[Adblock]\n! Checksum: ab+/c=\n"), "ab+/c=")
        self.assertEqual(b.stated_checksum("!checksum - xyz\n"), "xyz")
        self.assertIsNone(b.stated_checksum("[Adblock]\n! Title: X\n"))

    def test_add_checksum_position_and_replacement(self):
        main = b.add_checksum(["[Adblock Plus 2.0]", "! Checksum: old", "! Title: X", "##.a"])
        self.assertEqual(main[0], "[Adblock Plus 2.0]")
        self.assertRegex(main[1], r"^! Checksum: [\w+/]+$")
        self.assertNotIn("! Checksum: old", main)
        sub = b.add_checksum(["! x.txt", "##.a"])
        self.assertTrue(sub[0].startswith("! Checksum: "))
        text = "\n".join(main) + "\n"
        self.assertEqual(b.stated_checksum(text), b.checksum(text))


class RenameTest(unittest.TestCase):
    def test_renames_known_includes(self):
        for upstream, ours in b.SUBLISTS.items():
            with self.subTest(upstream=upstream):
                self.assertEqual(b.rename_line(f"!#include {upstream}"), f"!#include {ours}")
                self.assertEqual(b.rename_line(f"! {upstream}"), f"! {ours}")

    def test_no_output_name_mentions_upstream_projects(self):
        for name in [b.OUTPUT_MAIN, *b.SUBLISTS.values()]:
            with self.subTest(name=name):
                self.assertNotRegex(name.lower(), "fanboy|easylist")

    def test_leaves_other_lines_alone(self):
        for line in [
            "!#include something_else.txt",
            "! fanboy_annoyance_general_block.txt",
            "! see fanboy_annoyance_specific_uBO.txt for details",
            "example.com##.fanboy_social_specific_uBO",
        ]:
            with self.subTest(line=line):
                self.assertEqual(b.rename_line(line), line)

    def test_includes(self):
        lines = ["!#include a.txt", "##.x", "!#include  b.txt  ", "! #include c.txt"]
        self.assertEqual(b.includes(lines), ["a.txt", "b.txt"])


class SublistBuildTest(unittest.TestCase):
    def setUp(self):
        self.upstream = (FIXTURE_DIR / "fanboy_annoyance_specific_uBO.txt").read_text().splitlines()
        self.out, self.sections, self.removed = b.build(self.upstream, main_list=False)

    def test_starts_with_license_line(self):
        self.assertEqual(self.out[0], b.SUBLIST_LICENSE)
        self.assertEqual(self.out.count(b.SUBLIST_LICENSE), 1)

    def test_renames_title_comment(self):
        self.assertEqual(self.out[1], "! annoyances-specific-ubo.txt")

    def test_adds_no_header(self):
        for line in b.HEADER + [b.BASED_ON, "[Adblock Plus 2.0]"]:
            self.assertNotIn(line, self.out)

    def test_removes_scroll_top_rules(self):
        self.assertNotIn("example.org##.back-to-top", self.out)
        self.assertEqual((self.sections, self.removed), (0, 1))

    def test_keeps_other_rules(self):
        self.assertIn("audioholics.com##.modal", self.out)
        self.assertIn("linuxbabe.com##html:style(overflow: auto !important)", self.out)

    def test_removes_scroll_top_sections(self):
        lines = ["! x.txt", "! ---------- Scroll To Top Buttons ----------", "##.go-to-bottom", "! next", "##.keep"]
        out, sections, removed = b.build(lines, main_list=False)
        self.assertEqual(out, [b.SUBLIST_LICENSE, "! x.txt", "! next", "##.keep"])
        self.assertEqual((sections, removed), (1, 2))


class MainTest(unittest.TestCase):
    def setUp(self):
        tmp = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, tmp)
        self.src, self.dst = tmp / "upstream", tmp / "out"
        shutil.copytree(FIXTURE_DIR, self.src)

    def run_main(self, *args: str) -> tuple[int, str, str]:
        out, err = io.StringIO(), io.StringIO()
        argv = sys.argv
        sys.argv = ["build_list.py", *(args or (str(self.src), str(self.dst)))]
        try:
            with redirect_stdout(out), redirect_stderr(err):
                code = b.main()
        finally:
            sys.argv = argv
        return code, out.getvalue(), err.getvalue()

    def write_main(self, text: str):
        """Replace the upstream main list, with a valid checksum."""
        lines = b.add_checksum(text.splitlines())
        (self.src / b.UPSTREAM_MAIN).write_text("\n".join(lines) + "\n")

    def assertFailsWith(self, message: str):
        code, _, err = self.run_main()
        self.assertEqual(code, 1)
        self.assertIn(message, err)
        self.assertFalse(self.dst.exists(), "nothing should be written on failure")

    def test_writes_every_file(self):
        code, out, _ = self.run_main()
        self.assertEqual(code, 0)
        self.assertIn("annoyances-list.txt: removed 4 sections", out)
        self.assertEqual(sorted(p.name for p in self.dst.iterdir()), sorted([b.OUTPUT_MAIN, *b.SUBLISTS.values()]))
        for path in self.dst.iterdir():
            with self.subTest(file=path.name):
                text = path.read_text(encoding="utf-8")
                self.assertTrue(text.endswith("\n"))
                self.assertNotIn("\r", text)
                self.assertNotRegex(text, r"(?m)^!#include .*(fanboy|easylist)")
        self.assertTrue((self.dst / b.OUTPUT_MAIN).read_text().startswith("[Adblock Plus 2.0]\n"))

    def test_main_list_includes_every_built_sublist(self):
        self.run_main()
        found = b.includes((self.dst / b.OUTPUT_MAIN).read_text().splitlines())
        self.assertEqual(sorted(found), sorted(b.SUBLISTS.values()))
        for name in found:
            self.assertTrue((self.dst / name).is_file(), name)

    def test_rejects_non_adblock_file(self):
        (self.src / b.UPSTREAM_MAIN).write_text("<html>Service unavailable</html>\n")
        self.assertFailsWith("does not look like an Adblock list")

    def test_rejects_empty_file(self):
        (self.src / b.UPSTREAM_MAIN).write_text("")
        self.assertFailsWith("does not look like an Adblock list")

    def test_rejects_missing_main_list(self):
        (self.src / b.UPSTREAM_MAIN).unlink()
        self.assertFailsWith(f"missing upstream file {b.UPSTREAM_MAIN}")

    def test_fails_when_upstream_has_no_scroll_sections(self):
        lines = [l for l in load_fixture() if not b.SECTION_HEADER.match(l)]
        self.write_main("\n".join(lines))
        self.assertFailsWith("No 'Scroll to top' sections")

    def test_rejects_missing_sublist(self):
        (self.src / "fanboy_social_specific_uBO.txt").unlink()
        self.assertFailsWith("missing upstream file fanboy_social_specific_uBO.txt")

    def test_rejects_html_sublist(self):
        (self.src / "easylist_cookie_specific_uBO.txt").write_text("\n<!DOCTYPE html>\n<html></html>\n")
        self.assertFailsWith("easylist_cookie_specific_uBO.txt is empty or not a filter list")

    def test_rejects_empty_sublist(self):
        (self.src / "easylist_cookie_specific_uBO.txt").write_text("\n")
        self.assertFailsWith("easylist_cookie_specific_uBO.txt is empty or not a filter list")

    def test_rejects_unknown_include(self):
        self.write_main(FIXTURE.read_text() + "!#include fanboy_new_thing_uBO.txt\n")
        self.assertFailsWith("upstream includes unknown sub-lists: fanboy_new_thing_uBO.txt")

    def test_rejects_dropped_include(self):
        self.write_main(FIXTURE.read_text().replace("!#include fanboy_social_specific_uBO.txt\n", ""))
        self.assertFailsWith("upstream no longer includes: fanboy_social_specific_uBO.txt")

    def test_rejects_upstream_checksum_mismatch(self):
        # One rule changed after Fanboy published the list (or in transit).
        path = self.src / b.UPSTREAM_MAIN
        path.write_text(path.read_text().replace("/snowstorm.js", "/snowstorm2.js"))
        self.assertFailsWith(f"upstream {b.UPSTREAM_MAIN} checksum mismatch")

    def test_rejects_upstream_without_checksum(self):
        path = self.src / b.UPSTREAM_MAIN
        path.write_text("\n".join(l for l in path.read_text().splitlines() if not b.CHECKSUM_LINE.match(l)) + "\n")
        self.assertFailsWith(f"upstream {b.UPSTREAM_MAIN} has no checksum")

    def test_every_output_has_a_valid_checksum(self):
        self.run_main()
        for path in self.dst.iterdir():
            with self.subTest(file=path.name):
                text = path.read_text(encoding="utf-8")
                lines = text.splitlines()
                at = 1 if path.name == b.OUTPUT_MAIN else 0
                self.assertTrue(lines[at].startswith("! Checksum: "), lines[:2])
                if path.name != b.OUTPUT_MAIN:
                    self.assertEqual(lines[1], b.SUBLIST_LICENSE)
                self.assertEqual(b.stated_checksum(text), b.checksum(text))
                self.assertEqual(sum(bool(b.CHECKSUM_LINE.match(l)) for l in lines), 1)

    def test_lists_file_names(self):
        code, out, _ = self.run_main("--upstream-files")
        self.assertEqual((code, out.split()), (0, [b.UPSTREAM_MAIN, *b.SUBLISTS]))
        code, out, _ = self.run_main("--output-files")
        self.assertEqual((code, out.split()), (0, [b.OUTPUT_MAIN, *b.SUBLISTS.values()]))

    def test_usage_error(self):
        code, _, err = self.run_main("only-one-arg")
        self.assertEqual(code, 2)
        self.assertIn("Usage:", err)


if __name__ == "__main__":
    unittest.main()
