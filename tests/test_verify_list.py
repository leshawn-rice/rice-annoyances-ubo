import io
import shutil
import sys
import tempfile
import unittest
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "scripts"))

import build_list as b  # noqa: E402
import verify_list as v  # noqa: E402

FIXTURE_DIR = Path(__file__).resolve().parent / "fixtures" / "upstream"
FIXTURE = FIXTURE_DIR / b.UPSTREAM_MAIN

# The fixture is tiny, so most of its rules are scroll-to-top ones. Tests that
# aren't about the removal cap lift it.
NO_CAP = 1.0


def built_from(upstream: list[str], main_list: bool = True) -> list[str]:
    return b.add_checksum(b.build(upstream, main_list)[0])


def realistic_upstream() -> list[str]:
    """1 scroll-to-top rule among 100 others: well under the 5% cap."""
    filler = [f"example{i}.com##.ad" for i in range(100)]
    return (
        ["[Adblock Plus 2.0]", "!-----General-----!"]
        + filler
        + ["! ---------- Scroll To Top Buttons ----------", "##.back-to-top"]
    )


class VerifyTest(unittest.TestCase):
    def setUp(self):
        self.upstream = FIXTURE.read_text(encoding="utf-8").splitlines()
        self.built = built_from(self.upstream)

    def errors(self, built, upstream=None, cap=NO_CAP, rechecksum=True):
        # Most tests change the built list on purpose: give it a valid checksum
        # again so each test sees only the problem it is about.
        if rechecksum:
            built = b.add_checksum(built)
        return v.verify(upstream if upstream is not None else self.upstream, built, cap)[0]

    def assertFailsWith(self, built, message, upstream=None, cap=NO_CAP, rechecksum=True):
        errors = self.errors(built, upstream, cap, rechecksum)
        self.assertTrue(any(message in e for e in errors), errors)

    def insert_after(self, anchor: str, line: str) -> list[str]:
        out = list(self.built)
        out.insert(out.index(anchor) + 1, line)
        return out

    def test_valid_build_passes(self):
        errors, kept, removed = v.verify(self.upstream, self.built, NO_CAP)
        self.assertEqual(errors, [])
        self.assertGreater(kept, 0)
        self.assertGreater(removed, 0)

    def test_counts_rules(self):
        _, kept, removed = v.verify(self.upstream, self.built, NO_CAP)
        up_rules = sum(map(v.is_rule, v.body(self.upstream)))
        self.assertEqual(kept + removed, up_rules)
        self.assertEqual(kept, sum(map(v.is_rule, v.body(self.built))))

    def test_missing_checksum(self):
        built = [l for l in self.built if not b.CHECKSUM_LINE.match(l)]
        self.assertFailsWith(built, "no checksum line", rechecksum=False)

    def test_wrong_checksum(self):
        # A rule changed after the checksum was calculated.
        built = [("/snowstorm2.js" if l == "/snowstorm.js" else l) for l in self.built]
        self.assertFailsWith(built, "checksum mismatch", rechecksum=False)

    def test_missing_adblock_line(self):
        self.assertFailsWith(self.built[1:], "first line is not")

    def test_empty_build(self):
        errors = self.errors([], rechecksum=False)
        self.assertTrue(any("no checksum line" in e for e in errors))
        self.assertTrue(any("first line is not" in e for e in errors))
        self.assertTrue(any("no rules section" in e for e in errors))

    def test_missing_own_header(self):
        built = [l for l in self.built if not l.startswith("! Title:")]
        self.assertFailsWith(built, "header line missing: ! Title: Rice Annoyance List")

    def test_missing_contact_line(self):
        built = [l for l in self.built if l != b.CONTACT]
        self.assertFailsWith(built, f"header line missing: {b.CONTACT}")

    def test_added_rule(self):
        built = self.insert_after("/snowstorm.js", "example.com##.injected")
        self.assertFailsWith(built, "not in upstream or is out of order: example.com##.injected")

    def test_modified_rule(self):
        built = [("##.rss-footer-x" if l == "##.rss-footer" else l) for l in self.built]
        self.assertFailsWith(built, "not in upstream or is out of order: ##.rss-footer-x")

    def test_reordered_rules(self):
        built = list(self.built)
        i, j = built.index("/snowstorm.js"), built.index("##.rss-footer")
        built[i], built[j] = built[j], built[i]
        self.assertFailsWith(built, "out of order")

    def test_dropped_directive(self):
        built = [l for l in self.built if l != "!#endif"]
        self.assertFailsWith(built, "preprocessor directives changed")

    def test_include_pointing_back_at_upstream_name(self):
        built = [
            ("!#include fanboy_social_specific_uBO.txt" if l == "!#include social-specific-ubo.txt" else l)
            for l in self.built
        ]
        self.assertFailsWith(built, "not in upstream or is out of order: !#include fanboy_social_specific_uBO.txt")

    def test_too_many_rules_removed(self):
        self.assertFailsWith(self.built, "more than 5%", cap=0.05)

    def test_truncated_build(self):
        built = self.built[: self.built.index("##.rss-footer")]
        self.assertFailsWith(built, "rules, more than", cap=0.5)

    def test_nothing_removed(self):
        built = ["[Adblock Plus 2.0]", *b.HEADER, *v.body(self.upstream)]
        built = [b.rename_line(l) for l in built]
        self.assertFailsWith(built, "no rules were removed")

    def test_leftover_scroll_top_rule(self):
        # A scroll-to-top rule that is in upstream but survived the build.
        built = self.insert_after("! Used with generichide", "rawstory.com##.go-top-btn")
        self.assertEqual(self.errors(built), ["scroll-to-top line left in: rawstory.com##.go-top-btn"])

    def test_leftover_section_header(self):
        header = "! ---------- Scroll To Top Buttons ----------"
        built = self.insert_after("! sounds", header)
        built.remove("! sounds")
        built.insert(built.index(header), "! sounds")
        self.assertFailsWith(built, f"scroll-to-top line left in: {header}")

    def test_default_cap_passes_on_realistic_ratio(self):
        upstream = realistic_upstream()
        self.assertEqual(v.verify(upstream, built_from(upstream))[0], [])


class VerifySublistTest(unittest.TestCase):
    def setUp(self):
        self.upstream = (FIXTURE_DIR / "fanboy_annoyance_specific_uBO.txt").read_text().splitlines()
        self.built = built_from(self.upstream, main_list=False)

    def errors(self, built, cap=NO_CAP):
        return v.verify(self.upstream, b.add_checksum(built), cap, main_list=False)[0]

    def test_valid_build_passes(self):
        errors, kept, removed = v.verify(self.upstream, self.built, NO_CAP, main_list=False)
        self.assertEqual((errors, kept, removed), ([], 2, 1))

    def test_needs_no_header_and_may_remove_nothing(self):
        upstream = (FIXTURE_DIR / "fanboy_social_specific_uBO.txt").read_text().splitlines()
        built = built_from(upstream, main_list=False)
        self.assertEqual(v.verify(upstream, built, main_list=False)[0], [])

    def test_missing_license_line(self):
        built = [l for l in self.built if l != b.SUBLIST_LICENSE]
        self.assertIn(f"license line missing: {b.SUBLIST_LICENSE}", self.errors(built))

    def test_license_line_moved(self):
        built = [l for l in self.built if l != b.SUBLIST_LICENSE] + [b.SUBLIST_LICENSE]
        errors = self.errors(built)
        self.assertIn(f"license line missing: {b.SUBLIST_LICENSE}", errors)

    def test_added_rule(self):
        errors = self.errors(self.built + ["example.com##.injected"])
        self.assertTrue(any("example.com##.injected" in e for e in errors), errors)

    def test_leftover_scroll_top_rule(self):
        built = self.built + ["example.org##.back-to-top"]
        self.assertIn("scroll-to-top line left in: example.org##.back-to-top", self.errors(built))

    def test_everything_removed(self):
        built = [l for l in self.built if not v.is_rule(l)]
        self.assertTrue(any("more than" in e for e in self.errors(built, cap=0.05)))

    def test_wrong_checksum(self):
        built = self.built + ["##.extra"]
        errors = v.verify(self.upstream, built, NO_CAP, main_list=False)[0]
        self.assertTrue(any("checksum mismatch" in e for e in errors), errors)


class VerifyAllTest(unittest.TestCase):
    def setUp(self):
        tmp = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, tmp)
        self.up, self.out = tmp / "upstream", tmp / "out"
        shutil.copytree(FIXTURE_DIR, self.up)
        with redirect_stdout(io.StringIO()):
            outputs, errors = b.build_all(self.up)
        self.assertEqual(errors, [])
        self.out.mkdir()
        for name, lines in outputs.items():
            b.write_lines(self.out / name, b.add_checksum(lines))

    def errors(self):
        with redirect_stdout(io.StringIO()):
            return v.verify_all(self.up, self.out, NO_CAP)[0]

    def test_valid_build_passes(self):
        errors, summary = v.verify_all(self.up, self.out, NO_CAP)
        self.assertEqual(errors, [])
        self.assertEqual(len(summary), 1 + len(b.SUBLISTS))

    def test_missing_built_sublist(self):
        (self.out / "cookie-specific-ubo.txt").unlink()
        self.assertIn("cookie-specific-ubo.txt: missing built file", self.errors())
        self.assertIn("annoyances-list.txt: includes cookie-specific-ubo.txt, which wasn't built", self.errors())

    def test_missing_upstream_sublist(self):
        (self.up / "fanboy_social_specific_uBO.txt").unlink()
        self.assertIn("social-specific-ubo.txt: missing upstream file", self.errors())

    def test_changed_sublist(self):
        path = self.out / "newsletter-specific-ubo.txt"
        lines = path.read_text().splitlines() + ["example.com##.injected"]
        b.write_lines(path, b.add_checksum(lines))
        self.assertTrue(any(e.startswith("newsletter-specific-ubo.txt: ") and "injected" in e for e in self.errors()))

    def test_tampered_sublist_without_new_checksum(self):
        path = self.out / "newsletter-specific-ubo.txt"
        path.write_text(path.read_text() + "example.com##.injected\n")
        self.assertTrue(any("newsletter-specific-ubo.txt: checksum mismatch" in e for e in self.errors()))

    def test_unexpected_include(self):
        path = self.out / b.OUTPUT_MAIN
        lines = path.read_text().splitlines() + ["!#include extra.txt"]
        b.write_lines(path, b.add_checksum(lines))
        self.assertIn("annoyances-list.txt: includes unexpected file extra.txt", self.errors())

    def test_upstream_checksum_wrong(self):
        path = self.up / b.UPSTREAM_MAIN
        path.write_text(path.read_text().replace("/snowstorm.js", "/snowstorm2.js"))
        self.assertIn(f"upstream {b.UPSTREAM_MAIN}: checksum missing or wrong", self.errors())


class MainTest(unittest.TestCase):
    def setUp(self):
        tmp = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, tmp)
        self.up, self.out = tmp / "upstream", tmp / "out"
        self.up.mkdir()
        self.out.mkdir()
        # The real cap applies here, so use a main list with a realistic ratio.
        main = b.add_checksum(realistic_upstream() + [f"!#include {n}" for n in b.SUBLISTS])
        b.write_lines(self.up / b.UPSTREAM_MAIN, main)
        for name in b.SUBLISTS:
            # Leave out the sample's scroll-to-top rule: 1 of 3 is over the cap.
            lines = (FIXTURE_DIR / name).read_text().splitlines()
            b.write_lines(self.up / name, [l for l in lines if not b.is_scroll_top_rule(l)])
        with redirect_stdout(io.StringIO()):
            outputs, errors = b.build_all(self.up)
        self.assertEqual(errors, [])
        for name, lines in outputs.items():
            b.write_lines(self.out / name, b.add_checksum(lines))

    def run_main(self, *args: str) -> tuple[int, str, str]:
        out, err = io.StringIO(), io.StringIO()
        argv = sys.argv
        sys.argv = ["verify_list.py", *(args or (str(self.up), str(self.out)))]
        try:
            with redirect_stdout(out), redirect_stderr(err):
                code = v.main()
        finally:
            sys.argv = argv
        return code, out.getvalue(), err.getvalue()

    def test_ok(self):
        code, out, err = self.run_main()
        self.assertEqual(code, 0, err)
        self.assertIn("annoyances-list.txt: 100 rules kept, 1 removed (1.0%)", out)
        self.assertIn("annoyances-specific-ubo.txt: 2 rules kept, 0 removed (0.0%)", out)

    def test_failure_lists_errors(self):
        path = self.out / b.OUTPUT_MAIN
        path.write_text(path.read_text() + "example.com##.injected\n")
        code, _, err = self.run_main()
        self.assertEqual(code, 1)
        self.assertIn("Verification failed:", err)
        self.assertIn("example.com##.injected", err)
        self.assertIn("checksum mismatch", err)

    def test_usage_error(self):
        code, _, err = self.run_main("only-one-arg")
        self.assertEqual(code, 2)
        self.assertIn("Usage:", err)


if __name__ == "__main__":
    unittest.main()
