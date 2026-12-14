import io
import sys
import tempfile
import unittest
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "scripts"))

import build_list as b  # noqa: E402
import verify_list as v  # noqa: E402

FIXTURE = Path(__file__).resolve().parent / "fixtures" / "upstream_sample.txt"

# The fixture is tiny, so most of its rules are scroll-to-top ones. Tests that
# aren't about the removal cap lift it.
NO_CAP = 1.0


def built_from(upstream: list[str]) -> list[str]:
    return b.build(upstream)[0]


class VerifyTest(unittest.TestCase):
    def setUp(self):
        self.upstream = FIXTURE.read_text(encoding="utf-8").splitlines()
        self.built = built_from(self.upstream)

    def errors(self, built, upstream=None, cap=NO_CAP):
        return v.verify(upstream if upstream is not None else self.upstream, built, cap)[0]

    def assertFailsWith(self, built, message, upstream=None, cap=NO_CAP):
        errors = self.errors(built, upstream, cap)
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

    def test_missing_adblock_line(self):
        self.assertFailsWith(self.built[1:], "first line is not")

    def test_empty_build(self):
        errors = self.errors([])
        self.assertTrue(any("first line is not" in e for e in errors))
        self.assertTrue(any("no rules section" in e for e in errors))

    def test_missing_own_header(self):
        built = [l for l in self.built if not l.startswith("! Title:")]
        self.assertFailsWith(built, "header line missing: ! Title: Rice Annoyance List")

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

    def test_too_many_rules_removed(self):
        self.assertFailsWith(self.built, "more than 5%", cap=0.05)

    def test_truncated_build(self):
        built = self.built[: self.built.index("##.rss-footer")]
        self.assertFailsWith(built, "rules, more than", cap=0.5)

    def test_nothing_removed(self):
        built = b.HEADER + v.body(self.upstream)
        built.insert(0, "[Adblock Plus 2.0]")
        self.assertFailsWith(built, "no rules were removed")

    def test_leftover_scroll_top_rule(self):
        # A scroll-to-top rule that is in upstream but survived the build.
        built = self.insert_after("! Used with generichide", "rawstory.com##.go-top-btn")
        errors = self.errors(built)
        self.assertEqual(errors, ["scroll-to-top line left in: rawstory.com##.go-top-btn"])

    def test_leftover_section_header(self):
        header = "! ---------- Scroll To Top Buttons ----------"
        built = self.insert_after("! sounds", header)
        built.remove("! sounds")
        built.insert(built.index(header), "! sounds")
        self.assertFailsWith(built, f"scroll-to-top line left in: {header}")

    def test_default_cap_passes_on_realistic_ratio(self):
        # 1 scroll-to-top rule among 100 others is well under the 5% cap.
        filler = [f"example{i}.com##.ad" for i in range(100)]
        upstream = (
            ["[Adblock Plus 2.0]", "!-----General-----!"]
            + filler
            + ["! ---------- Scroll To Top Buttons ----------", "##.back-to-top"]
        )
        built = built_from(upstream)
        self.assertEqual(v.verify(upstream, built)[0], [])


class MainTest(unittest.TestCase):
    def run_main(self, upstream: str, built: str) -> tuple[int, str, str]:
        tmp = Path(tempfile.mkdtemp())
        up, out_file = tmp / "up.txt", tmp / "built.txt"
        up.write_text(upstream, encoding="utf-8")
        out_file.write_text(built, encoding="utf-8")
        out, err = io.StringIO(), io.StringIO()
        argv = sys.argv
        sys.argv = ["verify_list.py", str(up), str(out_file)]
        try:
            with redirect_stdout(out), redirect_stderr(err):
                code = v.main()
        finally:
            sys.argv = argv
        return code, out.getvalue(), err.getvalue()

    def make_lists(self) -> tuple[str, str]:
        filler = [f"example{i}.com##.ad" for i in range(100)]
        upstream = (
            ["[Adblock Plus 2.0]", "!-----General-----!"]
            + filler
            + ["! ---------- Scroll To Top Buttons ----------", "##.back-to-top"]
        )
        return "\n".join(upstream) + "\n", "\n".join(built_from(upstream)) + "\n"

    def test_ok(self):
        code, out, _ = self.run_main(*self.make_lists())
        self.assertEqual(code, 0)
        self.assertIn("OK: 100 rules kept, 1 removed (1.0%)", out)

    def test_failure_lists_errors(self):
        upstream, built = self.make_lists()
        code, _, err = self.run_main(upstream, built + "example.com##.injected\n")
        self.assertEqual(code, 1)
        self.assertIn("Verification failed:", err)
        self.assertIn("example.com##.injected", err)


if __name__ == "__main__":
    unittest.main()
