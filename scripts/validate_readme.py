#!/usr/bin/env python3
"""Validate the README directory tables.

Checks table structure, required fields, URL formatting, duplicate names and
normalized URLs, DR ranges and sorting, README counters and referral
parameters. Pure standard library; it only reads files and never runs any code
taken from a pull request.

Usage:
    python scripts/validate_readme.py [--readme README.md] [--base-readme base.md]
"""
from __future__ import annotations

import argparse
import re
import sys
from pathlib import Path
from urllib.parse import urlsplit

sys.path.insert(0, str(Path(__file__).resolve().parent))
from readme_lib import (  # noqa: E402
    FOLLOW_VALUES,
    README,
    parse_readme,
    normalize_name,
    normalize_url,
    referral_params,
    section_bounds,
)

DATE_RE = re.compile(r"^\d{4}-\d{2}-\d{2}$")


def validate(text: str, base_text: str | None = None):
    """Return (errors, warnings) as lists of (line, message)."""
    entries, struct = parse_readme(text)
    errors: list[tuple[int, str]] = []
    warnings: list[tuple[int, str]] = []
    for msg in struct:
        m = re.match(r"line (\d+): (.*)", msg)
        errors.append((int(m.group(1)), m.group(2)) if m else (0, msg))

    active = [e for e in entries if not e.paused]
    seen_names: dict[str, int] = {}
    seen_urls: dict[str, int] = {}
    by_section: dict[str, list] = {}

    for e in entries:
        where = e.line
        # required fields
        if not e.name.strip():
            errors.append((where, "empty name"))
        if e.dr is None:
            errors.append((where, f"{e.name}: DR must be a number, found {e.dr_text!r}"))
        elif not 0 <= e.dr <= 100:
            errors.append((where, f"{e.name}: DR {e.dr} outside 0-100"))
        if not e.category.strip():
            errors.append((where, f"{e.name}: category is empty (use '–' if none applies)"))
        if e.follow_raw.strip() not in FOLLOW_VALUES:
            errors.append((where, f"{e.name}: Follow must be one of {', '.join(FOLLOW_VALUES)}; found {e.follow_raw!r}"))
        if not e.paused and not e.requirements.strip():
            errors.append((where, f"{e.name}: Requirements is empty (write the conditions or '–')"))
        # URL format
        parts = urlsplit(e.url)
        if parts.scheme not in ("http", "https") or not parts.netloc or " " in e.url:
            errors.append((where, f"{e.name}: submission URL is not a valid http(s) URL: {e.url}"))
        elif parts.scheme == "http":
            warnings.append((where, f"{e.name}: uses http://, prefer https:// if the site supports it"))
        # duplicates
        nname, nurl = normalize_name(e.name), normalize_url(e.url)
        if nname in seen_names:
            errors.append((where, f"duplicate name '{e.name}' (also on line {seen_names[nname]})"))
        else:
            seen_names[nname] = where
        if nurl in seen_urls:
            errors.append((where, f"duplicate URL for '{e.name}': {nurl} (also on line {seen_urls[nurl]})"))
        else:
            seen_urls[nurl] = where
        if not e.paused:
            by_section.setdefault(e.section, []).append(e)

    # DR ranges and sorting inside each DR section
    for section, items in by_section.items():
        bounds = section_bounds(section)
        if not bounds:
            errors.append((items[0].line, f"entry sits in a section that is not a DR range: '{section}'"))
            continue
        key, lo, hi = bounds
        prev = None
        for e in items:
            if e.dr is None:
                continue
            if not lo <= e.dr < hi:
                errors.append((e.line, f"{e.name}: DR {e.dr_text} does not belong in '{section}' ({lo} to <{hi})"))
            if prev is not None and e.dr > prev.dr:
                errors.append((e.line, f"{e.name} (DR {e.dr_text}) is out of order: DR must be sorted high to low (after {prev.name}, DR {prev.dr_text})"))
            prev = e

    # counters
    n_active = len(active)
    n_dofollow = sum(1 for e in active if e.follow == "dofollow")
    n_90 = sum(1 for e in active if e.dr is not None and e.dr >= 90)

    def expect(label: str, pattern: str, value: int):
        m = re.search(pattern, text)
        if not m:
            errors.append((1, f"README counter not found: {label}"))
        elif int(m.group(1)) != value:
            line = text[: m.start()].count("\n") + 1
            errors.append((line, f"README counter '{label}' says {m.group(1)} but the tables contain {value}"))

    m = re.search(r"^# Awesome Free SEO Backlinks: (\d+)\+? Free", text, re.M)
    if not m:
        errors.append((1, "README title with source count not found"))
    elif int(m.group(1)) != n_active:
        errors.append((1, f"README title says {m.group(1)} sources but the tables contain {n_active}"))
    expect("intro count", r"curated list of \*\*(\d+)\+? free backlink sources\*\*", n_active)
    expect("sources badge", r"badge/sources-(\d+)", n_active)
    expect("dofollow badge", r"badge/dofollow-(\d+)", n_dofollow)
    expect("DR 90+ badge", r"badge/DR%2090%2B-(\d+)", n_90)
    expect("FAQ DR 90+ count", r"This list includes (\d+) sources at DR 90\+", n_90)
    m = re.search(r"\*\*Last checked: (\d{4}-\d{2}-\d{2})\.\*\*", text)
    if not m:
        errors.append((1, "README 'Last checked: YYYY-MM-DD.' line not found"))
    m2 = re.search(r"badge/last%20checked-(\d{4}-\d{2}-\d{2})", text)
    if m and m2 and m.group(1) != m2.group(1):
        errors.append((1, "last-checked date differs between the text and the badge"))

    # referral parameters must not be new
    if base_text is not None:
        base_entries, _ = parse_readme(base_text)
        base_urls = {e.url for e in base_entries}
        for e in entries:
            if e.url not in base_urls and referral_params(e.url):
                errors.append((e.line, f"{e.name}: new affiliate/referral parameter ({', '.join(referral_params(e.url))}); needs maintainer approval"))
    return errors, warnings


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--readme", default=str(README))
    ap.add_argument("--base-readme", default=None)
    args = ap.parse_args()
    path = Path(args.readme)
    text = path.read_text(encoding="utf-8")
    base = Path(args.base_readme).read_text(encoding="utf-8") if args.base_readme and Path(args.base_readme).exists() else None
    errors, warnings = validate(text, base)
    for line, msg in warnings:
        print(f"::warning file={path.name},line={line}::{msg}")
    for line, msg in errors:
        print(f"::error file={path.name},line={line}::{msg}")
    entries, _ = parse_readme(text)
    print(f"Checked {len(entries)} rows: {len(errors)} error(s), {len(warnings)} warning(s).")
    return 1 if errors else 0


if __name__ == "__main__":
    sys.exit(main())
