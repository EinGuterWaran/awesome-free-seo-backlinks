#!/usr/bin/env python3
"""Check every submission URL in the README.

For each entry the script records the HTTP status, the redirect chain, the
final URL, the page title and a few content signals (shutdown, paused or paid
only wording). Transient failures are retried with back-off. The script never
edits the README and never decides to delete an entry: it only reports.

Usage:
    python scripts/check_links.py --json audit.json --markdown audit.md
"""
from __future__ import annotations

import argparse
import concurrent.futures as cf
import json
import re
import sys
import time
from datetime import date
from pathlib import Path
from urllib.parse import urlsplit

import requests

sys.path.insert(0, str(Path(__file__).resolve().parent))
from readme_lib import normalize_url, parse_readme  # noqa: E402

UA = (
    "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 (KHTML, like Gecko) "
    "Chrome/124.0 Safari/537.36 awesome-free-seo-backlinks-link-audit (+https://github.com/EinGuterWaran/awesome-free-seo-backlinks)"
)
TRANSIENT_STATUS = {408, 425, 429, 500, 502, 503, 504, 520, 521, 522, 523, 524}
# Statuses that are usually bot protection, not a dead site. They never justify removal.
BOT_BLOCK_STATUS = {401, 403, 405, 406, 429, 451, 999}

SIGNALS = {
    "shutdown": re.compile(
        r"(has (been )?(shut ?down|discontinued|closed)|we (have )?(shut|closed) down|no longer (available|in service|accepting|operating)"
        r"|service (has )?(ended|been discontinued)|this (site|website|service) is (closed|discontinued)|ceased operations)",
        re.I,
    ),
    "paused": re.compile(
        r"(submissions? (are |is )?(currently |temporarily )?(paused|closed|disabled)|not (currently )?accepting (new )?(submissions|listings|tools)"
        r"|(paused|closed) (for|to) (new )?submissions|submissions? (will )?(reopen|resume))",
        re.I,
    ),
    "paid_only": re.compile(
        r"(paid (listing|submission|placement)s? only|submission fee|listing fee|(one[- ]time|lifetime) (payment|fee) (to|for) (list|submit)"
        r"|\$\s?\d+\s*(one[- ]time|/\s*(listing|submission)))",
        re.I,
    ),
    "parked": re.compile(
        r"(domain (is )?(for sale|parked|expired)|this domain (may be|is) for sale|buy this domain|sedoparking|hugedomains|dan\.com/buy)",
        re.I,
    ),
}


def host_of(url: str) -> str:
    h = (urlsplit(url).hostname or "").lower()
    return h[4:] if h.startswith("www.") else h


def registrable(host: str) -> str:
    parts = host.split(".")
    if len(parts) >= 3 and parts[-2] in {"co", "com", "org", "net", "ac", "gov"} and len(parts[-1]) == 2:
        return ".".join(parts[-3:])
    return ".".join(parts[-2:])


def fetch(url: str, timeout: int, retries: int) -> dict:
    result = {
        "url": url,
        "status": None,
        "final_url": None,
        "redirects": [],
        "title": None,
        "signals": [],
        "error": None,
        "attempts": 0,
    }
    session = requests.Session()
    session.headers.update({"User-Agent": UA, "Accept": "text/html,application/xhtml+xml,*/*;q=0.8", "Accept-Language": "en"})
    for attempt in range(1, retries + 2):
        result["attempts"] = attempt
        try:
            r = session.get(url, timeout=timeout, allow_redirects=True)
            result["status"] = r.status_code
            result["final_url"] = r.url
            result["redirects"] = [h.url for h in r.history]
            result["error"] = None
            ctype = r.headers.get("content-type", "")
            if "html" in ctype or not ctype:
                body = r.text[:400_000]
                m = re.search(r"<title[^>]*>(.*?)</title>", body, re.I | re.S)
                if m:
                    result["title"] = re.sub(r"\s+", " ", m.group(1)).strip()[:160]
                visible = re.sub(r"<(script|style)[^>]*>.*?</\1>", " ", body, flags=re.I | re.S)
                visible = re.sub(r"<[^>]+>", " ", visible)
                visible = re.sub(r"\s+", " ", visible)
                result["signals"] = [k for k, rx in SIGNALS.items() if rx.search(visible)]
            if r.status_code in TRANSIENT_STATUS and attempt <= retries:
                time.sleep(2 * attempt)
                continue
            return result
        except requests.RequestException as exc:
            result["error"] = f"{type(exc).__name__}: {str(exc)[:160]}"
            if attempt <= retries:
                time.sleep(2 * attempt)
                continue
            return result
    return result


def classify(entry, res) -> tuple[str, list[str]]:
    """Return (severity, reasons). Severity: ok | info | warn | broken."""
    reasons: list[str] = []
    status, err = res["status"], res["error"]
    sev = "ok"
    if err and status is None:
        low = err.lower()
        if "nameresolution" in low or "name or service not known" in low or "failed to resolve" in low or "getaddrinfo" in low:
            sev, reasons = "broken", ["DNS lookup failed (domain may have expired)"]
        else:
            sev, reasons = "warn", [f"request failed after retries ({err.split(':')[0]}), re-check manually"]
        return sev, reasons
    if status in (404, 410):
        sev, reasons = "broken", [f"HTTP {status}"]
    elif status and status >= 500:
        sev, reasons = "warn", [f"HTTP {status} after retries"]
    elif status in BOT_BLOCK_STATUS:
        sev, reasons = "info", [f"HTTP {status} (likely bot protection, not evidence the site is dead)"]
    elif status and status >= 400:
        sev, reasons = "warn", [f"HTTP {status}"]
    final = res["final_url"] or entry.url
    if status and status < 400:
        if registrable(host_of(final)) != registrable(host_of(entry.url)):
            sev = max(sev, "warn", key=["ok", "info", "warn", "broken"].index)
            reasons.append(f"redirects to a different domain: {final}")
        else:
            path = urlsplit(final).path.rstrip("/")
            if path in ("", "/") and urlsplit(entry.url).path.rstrip("/") not in ("", "/"):
                sev = max(sev, "info", key=["ok", "info", "warn", "broken"].index)
                reasons.append("deep submission URL now redirects to the home page")
    for sig in res["signals"]:
        if sig in ("shutdown", "parked"):
            sev = max(sev, "warn", key=["ok", "info", "warn", "broken"].index)
        elif sig == "paused":
            sev = max(sev, "warn", key=["ok", "info", "warn", "broken"].index)
        else:
            sev = max(sev, "info", key=["ok", "info", "warn", "broken"].index)
        reasons.append(f"page wording suggests: {sig.replace('_', ' ')}")
    return sev, reasons


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--readme", default=None)
    ap.add_argument("--json", default="audit.json")
    ap.add_argument("--markdown", default="audit.md")
    ap.add_argument("--workers", type=int, default=8)
    ap.add_argument("--timeout", type=int, default=20)
    ap.add_argument("--retries", type=int, default=2)
    args = ap.parse_args()

    entries, errors = parse_readme(path=Path(args.readme) if args.readme else None)
    if errors:
        print("README structure errors:\n" + "\n".join(errors), file=sys.stderr)
    print(f"Checking {len(entries)} entries…", file=sys.stderr)

    results = []
    with cf.ThreadPoolExecutor(max_workers=args.workers) as pool:
        futs = {pool.submit(fetch, e.url, args.timeout, args.retries): e for e in entries}
        for fut in cf.as_completed(futs):
            e = futs[fut]
            res = fut.result()
            sev, reasons = classify(e, res)
            if e.paused and sev in ("warn", "broken"):
                sev = "info"  # already parked in "Temporarily unavailable": informational only
                reasons = reasons + ["entry is in the Temporarily unavailable section"]
            results.append({"name": e.name, "section": e.section, "paused_section": e.paused, "line": e.line, "severity": sev, "reasons": reasons, **res})
    order = {e.line: i for i, e in enumerate(entries)}
    results.sort(key=lambda r: order[r["line"]])
    Path(args.json).write_text(json.dumps(results, indent=2, ensure_ascii=False), encoding="utf-8")

    counts = {k: sum(1 for r in results if r["severity"] == k) for k in ("ok", "info", "warn", "broken")}
    lines = [f"# Link audit {date.today().isoformat()}", "", f"Checked {len(results)} submission URLs. "
             f"OK: {counts['ok']}, informational: {counts['info']}, needs review: {counts['warn']}, broken: {counts['broken']}.", ""]
    actionable = [r for r in results if r["severity"] in ("warn", "broken")]
    if actionable:
        lines += ["## Needs attention", "", "| Entry | Severity | Status | Why | URL |", "|---|---|---|---|---|"]
        for r in actionable:
            why = "; ".join(r["reasons"]).replace("|", "\\|")
            lines.append(f"| {r['name']} | {r['severity']} | {r['status'] or 'n/a'} | {why} | {r['url']} |")
        lines.append("")
    info = [r for r in results if r["severity"] == "info"]
    if info:
        lines += ["<details><summary>Informational (bot protection, home-page redirects)</summary>", "", "| Entry | Status | Note |", "|---|---|---|"]
        for r in info:
            lines.append(f"| {r['name']} | {r['status'] or 'n/a'} | {'; '.join(r['reasons']).replace('|', chr(92) + '|')} |")
        lines += ["", "</details>", ""]
    lines.append("_Automated check only: a 403, timeout or CAPTCHA is never proof that a site is dead. Entries are never removed automatically._")
    Path(args.markdown).write_text("\n".join(lines) + "\n", encoding="utf-8")
    print(json.dumps(counts), file=sys.stderr)
    return 0


if __name__ == "__main__":
    sys.exit(main())
