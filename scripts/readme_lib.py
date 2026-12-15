"""Shared helpers for parsing and validating the README directory tables.

Only the Python standard library is used so the PR validation workflow needs
no dependency installation.
"""
from __future__ import annotations

import re
from dataclasses import dataclass, field
from pathlib import Path
from urllib.parse import parse_qsl, urlsplit, urlunsplit

README = Path(__file__).resolve().parent.parent / "README.md"

FOLLOW_VALUES = {
    "✅ dofollow": "dofollow",
    "➖ nofollow": "nofollow",
    "❔ unverified": "unverified",
}

# (key, lower bound inclusive, upper bound exclusive) per DR section heading.
DR_SECTIONS = [
    ("DR 90+", 90, 101),
    ("DR 80–89", 80, 90),
    ("DR 70–79", 70, 80),
    ("DR 60–69", 60, 70),
    ("DR 50–59", 50, 60),
    ("DR 40–49", 40, 50),
    ("DR 30–39", 30, 40),
    ("DR 20–29", 20, 30),
    ("DR 10–19", 10, 20),
    ("DR < 10", 0, 10),
]

PAUSED_SECTION_MARKER = "Temporarily unavailable"

# Query parameters that indicate a referral/affiliate link.
REFERRAL_PARAMS = {"ref", "refs", "referral", "referrer", "aff", "affiliate", "aff_id", "via", "utm_source", "partner"}

LINK_RE = re.compile(r"^\[(?P<label>[^\]]+)\]\((?P<url>[^)\s]+)\)$")


@dataclass
class Entry:
    name: str
    dr: float | None
    dr_text: str
    category: str
    follow_raw: str
    requirements: str
    url: str
    section: str
    line: int
    paused: bool = False
    problems: list[str] = field(default_factory=list)

    @property
    def follow(self) -> str:
        return FOLLOW_VALUES.get(self.follow_raw.strip(), "invalid")


def normalize_name(name: str) -> str:
    return re.sub(r"[^a-z0-9]+", "", name.lower())


def normalize_url(url: str) -> str:
    """Normalize a URL for duplicate detection (case, www, tracking, fragments)."""
    parts = urlsplit(url.strip())
    host = (parts.hostname or "").lower()
    if host.startswith("www."):
        host = host[4:]
    path = parts.path.rstrip("/") or ""
    keep = [
        (k, v)
        for k, v in parse_qsl(parts.query, keep_blank_values=True)
        if k.lower() not in REFERRAL_PARAMS and not k.lower().startswith("utm_") and k.lower() != "typeform-source"
    ]
    query = "&".join(f"{k}={v}" for k, v in sorted(keep))
    return f"{host}{path}" + (f"?{query}" if query else "")


def referral_params(url: str) -> list[str]:
    return [k for k, _ in parse_qsl(urlsplit(url).query, keep_blank_values=True) if k.lower() in REFERRAL_PARAMS]


def split_row(line: str) -> list[str]:
    """Split a markdown table row on unescaped pipes."""
    body = line.strip()
    if body.startswith("|"):
        body = body[1:]
    if body.endswith("|"):
        body = body[:-1]
    return [c.strip().replace("\\|", "|") for c in re.split(r"(?<!\\)\|", body)]


def parse_readme(text: str | None = None, path: Path | None = None):
    """Return (entries, structural_errors). Understands the 5-column legacy
    layout and the 6-column layout that has a Requirements column."""
    if text is None:
        text = (path or README).read_text(encoding="utf-8")
    entries: list[Entry] = []
    errors: list[str] = []
    section = ""
    paused = False
    header: list[str] | None = None
    in_table = False
    for lineno, line in enumerate(text.splitlines(), 1):
        if line.startswith("## "):
            section = line[3:].strip()
            paused = PAUSED_SECTION_MARKER.lower() in section.lower()
            header, in_table = None, False
            continue
        if not line.startswith("|"):
            if in_table and line.strip() == "":
                in_table = False
                header = None
            continue
        cells = split_row(line)
        if header is None:
            header = [c.lower() for c in cells]
            in_table = True
            continue
        if all(re.fullmatch(r":?-{3,}:?", c) for c in cells):
            continue
        if len(cells) != len(header):
            errors.append(f"line {lineno}: expected {len(header)} columns, found {len(cells)}")
            continue
        row = dict(zip(header, cells))
        if "name" not in row or "link" not in row:
            continue  # not a directory table
        m = LINK_RE.match(row["link"])
        url = m.group("url") if m else row["link"]
        if not m:
            errors.append(f"line {lineno}: link cell is not '[Submit](url)': {row['link']!r}")
        dr_text = row.get("dr", "")
        try:
            dr = float(dr_text)
        except ValueError:
            dr = None
        entries.append(
            Entry(
                name=row["name"],
                dr=dr,
                dr_text=dr_text,
                category=row.get("category", ""),
                follow_raw=row.get("follow", ""),
                requirements=row.get("requirements", ""),
                url=url,
                section=section,
                line=lineno,
                paused=paused,
            )
        )
    return entries, errors


def section_bounds(section: str):
    for key, lo, hi in DR_SECTIONS:
        if key.replace("–", "").replace("-", "") in section.replace("–", "").replace("-", ""):
            return key, lo, hi
    return None
