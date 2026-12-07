"""Command line.

  python -m buddy search "hound of the baskervilles"
  python -m buddy add 2852            # needs ANTHROPIC_API_KEY or `ant auth login`
  python -m buddy split 2852          # just show how the book splits (no AI)
  python -m buddy summarize <book-id>  # add chapter summaries to an existing book (API)
  python -m buddy load                # rebuild data/buddy.rl from data/books/*/facts.json
"""
import sys

from . import gutenberg
from .store import Store


def main(argv):
    if not argv:
        print(__doc__); return
    cmd, *rest = argv
    if cmd == "search":
        for b in gutenberg.search(" ".join(rest)):
            print(f"{b['gutenberg_id']:>6}  {b['title']}  ({b['author']})")
    elif cmd == "split":
        from .splitter import split
        meta = gutenberg.info(int(rest[0]))
        for s in split(gutenberg.download(meta["text_url"])):
            print(f"{s.index:>3}. {s.label:<14} {s.title[:50]:<50} {len(s.text.split()):>6} words")
    elif cmd == "add":
        from .pipeline import add_book
        print("Added", add_book(int(rest[0]), Store()))
    elif cmd == "summarize":
        from .splitter import split
        from .store import BOOKS_DIR
        from .summarize import add_summaries
        folder = BOOKS_DIR / rest[0]
        sections = [x.__dict__ for x in split((folder / "book.txt").read_text(encoding="utf-8"))]
        add_summaries(folder / "facts.json", sections)
        Store().load_all()
        print("Done")
    elif cmd == "load":
        s = Store(); s.load_all(); print(s.books())
    else:
        print(__doc__)


main(sys.argv[1:])
