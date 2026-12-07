"""Spoiler-safe MCP server: lets an AI assistant be your book-club partner.

Run:  python -m buddy.mcp_server     (stdio transport, for Claude Desktop etc.)

The assistant never chooses the chapter. Every tool reads the reader's
bookmark from the Relate graph ((:Reader)-[:READ_UP_TO]->(:Section)) and caps
every query at it, so even a curious model can't pull facts from chapters the
reader hasn't finished. The reader moves the bookmark in the web app.
"""
from mcp.server.mcpserver import MCPServer

from .store import Store

store = Store()
server = MCPServer(
    name="spoiler-free-reading-buddy",
    instructions=(
        "You are a spoiler-free reading companion. Answer questions about a book ONLY from what these tools "
        "return. They are limited to the chapters the reader has finished. Never use your own knowledge of the "
        "book, even if you know it, and never hint at what happens later. If a tool says something isn't known "
        "yet, tell the reader to keep reading. Quote the book's lines the tools give you when helpful."
    ),
)


def _book(book: str) -> dict:
    books = store.books()
    for b in books:
        if book.lower() in (b["id"], b["title"].lower()) or book.lower() in b["title"].lower():
            return b
    raise ValueError(f"Unknown book '{book}'. Available: " + ", ".join(b["title"] for b in books))


def _where(reader: str, book: dict) -> int:
    return store.progress(reader, book["id"])


TITLES = {"sir", "mr", "mrs", "miss", "dr", "the", "inspector", "lady", "lord"}


def _tokens(text: str) -> set[str]:
    return {w for w in "".join(c if c.isalnum() else " " for c in text.lower()).split() if w not in TITLES}


def _find(book: dict, ch: int, name: str) -> dict | None:
    """Match only among entities the reader has met, so names can't leak.
    Exact name or alias first, then word match ignoring titles ("Sir Henry" -> "Henry Baskerville")."""
    n = name.lower().strip()
    people = store.known_entities(book["id"], ch)
    labels = lambda e: [e["name"]] + list(e.get("aliases") or [])
    for e in people:
        if any(n == x.lower() for x in labels(e)):
            return e
    want = _tokens(name)
    if not want:
        return None
    hits = [e for e in people if any(want <= _tokens(x) for x in labels(e))]
    # prefer the tightest match: "Stapleton" -> "Mr. Stapleton" over "Miss Stapleton's ..."
    hits.sort(key=lambda e: min(len(_tokens(x) - want) for x in labels(e) if want <= _tokens(x)))
    return hits[0] if hits else None


@server.tool()
def list_books() -> list[dict]:
    """Books available, with their number of chapters (sections)."""
    return store.books()


@server.tool()
def where_am_i(reader: str, book: str) -> dict:
    """The chapter this reader has finished in this book (their bookmark)."""
    b = _book(book)
    ch = _where(reader, b)
    s = next(s for s in store.sections(b["id"]) if s["index"] == ch)
    return {"book": b["title"], "finished_up_to": ch, "label": s["label"], "title": s["title"], "of": b["sections"]}


@server.tool()
def people_met(reader: str, book: str) -> list[str]:
    """Characters, places and objects the reader has met so far."""
    b = _book(book)
    return [e["name"] for e in store.known_entities(b["id"], _where(reader, b))]


@server.tool()
def who_is(reader: str, book: str, name: str) -> dict:
    """What the reader knows so far about a character, place or object, with quotes,
    plus anything they used to believe that the book has since proved false."""
    b = _book(book)
    ch = _where(reader, b)
    e = _find(b, ch, name)
    if not e:
        return {"answer": f"'{name}' hasn't appeared by chapter {ch} (or isn't in the graph). Keep reading."}
    return {"name": e["name"], "as_of_chapter": ch, **store.who_is(b["id"], e["id"], ch)}


@server.tool()
def how_connected(reader: str, book: str, a: str, b: str, family_only: bool = False) -> dict:
    """The shortest chain of known relationships between two names, as of the reader's chapter.
    family_only=True follows only family ties (child, sibling, married, relative)."""
    bk = _book(book)
    ch = _where(reader, bk)
    x, y = _find(bk, ch, a), _find(bk, ch, b)
    if not x or not y:
        return {"answer": f"Not known yet as of chapter {ch}. Keep reading."}
    path = store.connection(bk["id"], x["id"], y["id"], ch, family_only)
    if not path:
        return {"answer": f"No connection between {x['name']} and {y['name']} is known yet as of chapter {ch}. Keep reading."}
    return {"as_of_chapter": ch, **path}


@server.tool()
def chapter_recap(reader: str, book: str, chapter: int) -> dict:
    """New faces, new connections and disproved beliefs in one chapter the reader has finished."""
    b = _book(book)
    ch = _where(reader, b)
    if chapter > ch:
        return {"answer": f"You've only finished chapter {ch}. No peeking!"}
    return {"chapter": chapter, **store.recap(b["id"], chapter)}


if __name__ == "__main__":
    server.run("stdio")
