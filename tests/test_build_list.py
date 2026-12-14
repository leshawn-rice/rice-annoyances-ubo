import io
import sys
import tempfile
import unittest
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "scripts"))

import build_list as b  # noqa: E402

FIXTURE = Path(__file__).resolve().parent / "fixtures" / "upstream_sample.txt"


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
        for dropped in [
            "! Checksum: abc123",
            "! Title: Fanboy's Annoyance List",
            "! Homepage: https://easylist.to/",
            "! Please report any unblocked content or problems by email or in our forums",
            "! Email: easylist@protonmail.com",
            "! Forums: https://forums.lanik.us/",
        ]:
            with self.subTest(dropped=dropped):
                self.assertNotIn(dropped, header)

    def test_adds_header_when_upstream_has_no_title_or_license(self):
        upstream = [l for l in self.upstream if not l.startswith(("! Title:", "! License:"))]
        out, _, _ = b.build(upstream)
        header = out[: out.index("!--------------------------General blocking rules-----------------------------!")]
        for line in b.HEADER + [b.BASED_ON]:
            with self.subTest(line=line):
                self.assertEqual(header.count(line), 1)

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
            "!#include fanboy_annoyance_specific_uBO.txt",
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
        removed = [l for l in self.upstream if l not in self.out and l.strip() not in ("!", "!!")]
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


class MainTest(unittest.TestCase):
    def run_main(self, content: str) -> tuple[int, str, str, Path]:
        tmp = Path(tempfile.mkdtemp())
        src, dst = tmp / "in.txt", tmp / "out.txt"
        src.write_text(content, encoding="utf-8")
        out, err = io.StringIO(), io.StringIO()
        argv = sys.argv
        sys.argv = ["build_list.py", str(src), str(dst)]
        try:
            with redirect_stdout(out), redirect_stderr(err):
                code = b.main()
        finally:
            sys.argv = argv
        return code, out.getvalue(), err.getvalue(), dst

    def test_writes_output(self):
        code, out, _, dst = self.run_main(FIXTURE.read_text(encoding="utf-8"))
        self.assertEqual(code, 0)
        self.assertIn("Removed 4 sections", out)
        text = dst.read_text(encoding="utf-8")
        self.assertTrue(text.startswith("[Adblock Plus 2.0]\n"))
        self.assertTrue(text.endswith("\n"))
        self.assertNotIn("\r", text)

    def test_rejects_non_adblock_file(self):
        code, _, err, dst = self.run_main("<html>Service unavailable</html>\n")
        self.assertEqual(code, 1)
        self.assertIn("does not look like an Adblock list", err)
        self.assertFalse(dst.exists())

    def test_rejects_empty_file(self):
        code, _, _, dst = self.run_main("")
        self.assertEqual(code, 1)
        self.assertFalse(dst.exists())

    def test_fails_when_upstream_has_no_scroll_sections(self):
        text = "\n".join(l for l in load_fixture() if not b.SECTION_HEADER.match(l))
        code, _, err, dst = self.run_main(text)
        self.assertEqual(code, 1)
        self.assertIn("No 'Scroll to top' sections", err)
        self.assertFalse(dst.exists())


if __name__ == "__main__":
    unittest.main()
