"""Add a book: download, split into sections, extract facts, save, load into Relate."""
import json
import re

from . import gutenberg
from .extract import extract_book
from .splitter import split
from .summarize import add_summaries
from .store import BOOKS_DIR


def slug(title):
    return re.sub(r"[^a-z0-9]+", "-", title.lower()).strip("-")[:60]


def add_book(gid, store, progress=print):
    meta = gutenberg.info(gid)
    if not meta["text_url"]:
        raise ValueError("No plain-text edition on Project Gutenberg.")
    progress("Downloading the book")
    raw = gutenberg.download(meta["text_url"])
    if not meta["title"]:  # catalogue was unreachable: read title/author from the text header
        t = re.search(r"^Title:\s*(.+)$", raw, re.M)
        a = re.search(r"^Author:\s*(.+)$", raw, re.M)
        meta["title"] = t.group(1).strip() if t else f"Gutenberg {gid}"
        meta["author"] = a.group(1).strip() if a else ""
    bid = slug(meta["title"])
    folder = BOOKS_DIR / bid
    folder.mkdir(parents=True, exist_ok=True)
    (folder / "book.txt").write_text(raw, encoding="utf-8", newline="")
    sections = [s.__dict__ for s in split(raw)]  # raises UnsupportedBook
    progress(f"Found {len(sections)} sections")
    book = {"id": bid, "title": meta["title"], "author": meta["author"],
            "source": f"https://www.gutenberg.org/ebooks/{gid}", "extracted_by": "claude-opus-5-5", "reviewed": False}
    doc = extract_book(book, sections, progress=progress)
    (folder / "facts.json").write_text(json.dumps(doc, indent=2, ensure_ascii=False), encoding="utf-8", newline="\n")
    doc = add_summaries(folder / "facts.json", sections, progress=progress)
    progress("Saving to Relate")
    store.load_book(doc)
    return bid
