"""Split a Project Gutenberg plain-text book into its headed sections.

Hard rule: a book is supported only if it is divided into numbered, headed
sections (Chapter, Part, Stave, Letter, Book...). If no such structure is
found, split() raises UnsupportedBook.
"""
import re
from dataclasses import dataclass

KINDS = r"(?:chapter|stave|letter|part|book|section|canto|adventure)"
NUM = r"(?:[ivxlcdm]+|\d+|one|two|three|four|five|six|seven|eight|nine|ten|eleven|twelve|thirteen|fourteen|fifteen|sixteen|seventeen|eighteen|nineteen|twenty)"
HEADING = re.compile(rf"^\s*({KINDS})\s+({NUM})\b[.:]?\s*(.*)$", re.IGNORECASE)
MIN_SECTIONS = 3
MIN_SECTION_WORDS = 300


class UnsupportedBook(ValueError):
    pass


@dataclass
class Section:
    index: int      # 1-based reading order
    label: str      # e.g. "Chapter 7"
    title: str      # e.g. "The Stapletons of Merripit House" (may be "")
    text: str


def strip_gutenberg(raw: str) -> str:
    start = re.search(r"\*\*\*\s*START OF (THE|THIS) PROJECT GUTENBERG.*?\*\*\*", raw, re.I)
    end = re.search(r"\*\*\*\s*END OF (THE|THIS) PROJECT GUTENBERG", raw, re.I)
    return raw[start.end() if start else 0 : end.start() if end else len(raw)]


def _title_after(lines, i, rest):
    """Heading title: text on the heading line, else the next short non-blank line."""
    if rest.strip():
        return rest.strip(" .—-")
    for j in range(i + 1, min(i + 4, len(lines))):
        s = lines[j].strip()
        if s:
            return s.strip(" .") if len(s) < 80 and not s.endswith((".", ",")) or s.isupper() else ""
    return ""


def split(raw: str) -> list[Section]:
    lines = strip_gutenberg(raw).replace("\r\n", "\n").split("\n")
    hits = []
    for i, line in enumerate(lines):
        m = HEADING.match(line)
        # headings are short lines, usually with blank lines around them
        if m and len(line.strip()) < 90:
            hits.append((i, m.group(1).lower(), m.group(2), m.group(3)))
    if not hits:
        raise UnsupportedBook("No chapter-style headings found.")

    # Use the most common heading kind as the unit (skips 'Part' wrappers etc.)
    kinds = {}
    for _, k, _, _ in hits:
        kinds[k] = kinds.get(k, 0) + 1
    unit = max(kinds, key=kinds.get)
    hits = [h for h in hits if h[1] == unit]

    # A table of contents repeats the headings; keep the LAST run of each label.
    last = {}
    for h in hits:
        last[h[2].lower()] = h
    hits = sorted(last.values())

    sections = []
    for n, (i, kind, num, rest) in enumerate(hits):
        end = hits[n + 1][0] if n + 1 < len(hits) else len(lines)
        body = "\n".join(lines[i + 1 : end]).strip()
        title = _title_after(lines, i, rest)
        if title and body.startswith(title):
            body = body[len(title):].strip()
        sections.append(Section(n + 1, f"{kind.title()} {num.upper() if re.fullmatch('[ivxlcdm]+', num, re.I) else num}", title, body))

    sections = [s for s in sections if len(s.text.split()) >= MIN_SECTION_WORDS]
    for k, s in enumerate(sections, 1):
        s.index = k
    if len(sections) < MIN_SECTIONS:
        raise UnsupportedBook(f"Only {len(sections)} headed sections found; need at least {MIN_SECTIONS}.")
    return sections
