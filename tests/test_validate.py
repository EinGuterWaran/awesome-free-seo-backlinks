import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))

from readme_lib import normalize_url, parse_readme  # noqa: E402
from validate_readme import validate  # noqa: E402

HEADER = "| Name | DR | Category | Follow | Requirements | Link |\n|------|----|----------|--------|--------------|------|\n"


def make(rows90="", rows70="", n=None, dof=None, c90=None, extra=""):
    def count(r):
        return len([x for x in r.splitlines() if x.startswith("| ")])

    total = count(rows90) + count(rows70) if n is None else n
    dofollow = sum(r.count("✅ dofollow") for r in (rows90, rows70)) if dof is None else dof
    n90 = count(rows90) if c90 is None else c90
    return f"""# Awesome Free SEO Backlinks: {total} Free Directory Submission Sites & Startup Directories (2026)

A curated list of **{total} free backlink sources** to build links.

![Sources](https://img.shields.io/badge/sources-{total}-blue) ![Dofollow](https://img.shields.io/badge/dofollow-{dofollow}-brightgreen) ![DR 90+](https://img.shields.io/badge/DR%2090%2B-{n90}-orange) ![Last checked](https://img.shields.io/badge/last%20checked-2026-12-15-informational)

**Last checked: 2026-12-15.** text

## 🔥 DR 90+: Highest Authority Backlink Sites

{HEADER}{rows90}
## ⭐ DR 70–79: Strong Directory Submission Sites

{HEADER}{rows70}
## Temporarily unavailable

| Name | DR | Category | Follow | Status | Link |
|------|----|----------|--------|--------|------|
| Gone | 50 | General | ❔ unverified | paused | [Link](https://gone.example/) |

## FAQ

This list includes {n90} sources at DR 90+, the same tier.
{extra}"""


A = "| Alpha | 95 | General | ✅ dofollow | – | [Submit](https://alpha.example/submit) |\n"
B = "| Beta | 93 | General | ➖ nofollow | Badge link required | [Submit](https://beta.example/submit) |\n"
C = "| Gamma | 75 | AI | ❔ unverified | – | [Submit](https://gamma.example/add) |\n"


def messages(text, base=None):
    errors, _ = validate(text, base)
    return [m for _, m in errors]


class ValidateReadme(unittest.TestCase):
    def test_valid_readme_passes(self):
        self.assertEqual(messages(make(A + B, C)), [])

    def test_real_readme_passes(self):
        text = (ROOT / "README.md").read_text(encoding="utf-8")
        self.assertEqual(messages(text), [])

    def test_duplicate_name(self):
        dup = "| alpha | 76 | AI | ➖ nofollow | – | [Submit](https://other.example/x) |\n"
        self.assertTrue(any("duplicate name" in m for m in messages(make(A, C + dup))))

    def test_duplicate_normalized_url(self):
        dup = "| Delta | 76 | AI | ➖ nofollow | – | [Submit](https://www.GAMMA.example/add/?utm_source=x) |\n"
        self.assertTrue(any("duplicate URL" in m for m in messages(make(A, C + dup))))

    def test_duplicate_against_unavailable_section(self):
        dup = "| Other | 76 | AI | ➖ nofollow | – | [Submit](https://gone.example) |\n"
        self.assertTrue(any("duplicate URL" in m for m in messages(make(A, C + dup))))

    def test_dr_out_of_range(self):
        bad = "| Eps | 85 | AI | ➖ nofollow | – | [Submit](https://eps.example/) |\n"
        self.assertTrue(any("does not belong" in m for m in messages(make(A, C + bad))))

    def test_sorting(self):
        hi = "| Zeta | 78 | AI | ➖ nofollow | – | [Submit](https://zeta.example/) |\n"
        self.assertTrue(any("out of order" in m for m in messages(make(A, C + hi))))

    def test_invalid_follow_value(self):
        bad = A.replace("✅ dofollow", "yes")
        self.assertTrue(any("Follow must be" in m for m in messages(make(bad, C))))

    def test_empty_requirements_and_category(self):
        bad = "| Eta | 76 |  | ➖ nofollow |  | [Submit](https://eta.example/) |\n"
        msgs = messages(make(A, C.replace("\n", "\n") + bad, n=3))
        self.assertTrue(any("category is empty" in m for m in msgs))
        self.assertTrue(any("Requirements is empty" in m for m in msgs))

    def test_bad_url(self):
        bad = "| Theta | 76 | AI | ➖ nofollow | – | [Submit](ftp://theta.example) |\n"
        self.assertTrue(any("not a valid http(s) URL" in m for m in messages(make(A, C + bad))))

    def test_wrong_column_count(self):
        bad = "| Iota | 76 | AI | ➖ nofollow | [Submit](https://iota.example/) |\n"
        self.assertTrue(any("expected 6 columns" in m for m in messages(make(A, C + bad))))

    def test_counter_mismatch(self):
        msgs = messages(make(A + B, C, n=99))
        self.assertTrue(any("title says 99" in m for m in msgs))
        self.assertTrue(any("sources badge" in m for m in msgs))

    def test_dofollow_and_dr90_badges(self):
        msgs = messages(make(A + B, C, dof=7, c90=5))
        self.assertTrue(any("dofollow badge" in m for m in msgs))
        self.assertTrue(any("DR 90+ badge" in m for m in msgs))

    def test_new_referral_parameter_needs_approval(self):
        base = make(A, C)
        new = "| Kappa | 76 | AI | ➖ nofollow | – | [Submit](https://kappa.example/submit?ref=me) |\n"
        head = make(A, C + new)
        self.assertTrue(any("referral parameter" in m for m in messages(head, base)))

    def test_existing_referral_parameter_is_allowed(self):
        ref = "| Lambda | 74 | AI | ➖ nofollow | – | [Submit](https://lambda.example/submit?ref=owner) |\n"
        text = make(A, C + ref)
        self.assertEqual(messages(text, text), [])


class Normalize(unittest.TestCase):
    def test_normalize(self):
        self.assertEqual(normalize_url("https://www.Example.com/Submit/?utm_source=a&ref=b"), "example.com/Submit")
        self.assertEqual(normalize_url("http://example.com"), normalize_url("https://www.example.com/"))

    def test_parse_marks_paused(self):
        entries, errs = parse_readme(make(A, C))
        self.assertFalse(errs)
        self.assertEqual([e.paused for e in entries], [False, False, True])


if __name__ == "__main__":
    unittest.main()
