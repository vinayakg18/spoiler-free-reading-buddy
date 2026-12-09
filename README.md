# Spoiler-Free Reading Buddy

Ask questions about a book you're reading and only get answers from the chapters you've already finished.

Looking up a character halfway through a mystery usually spoils the ending. This app keeps a graph of the story where every relationship remembers the chapter that reveals it, so it can answer "who is this again?" without giving anything away.

Built for the Relate by Neo4j hackathon (Dec 2026).

Demo video (1:29): [YouTube](https://youtu.be/XLtlaNOqfkU) · [docs/demo.mp4](docs/demo.mp4)

## Example

You've finished chapter 8 of *The Hound of the Baskervilles*.

- Who is Beryl? Stapleton's sister. She lives with him at Merripit House, knew Sir Charles, and Sir Henry is falling for her. Each fact shows the line from the book it came from.
- Is Stapleton related to Sir Henry? Not known yet. Keep reading.

Move to chapter 12 and "Stapleton's sister" gets crossed out, because that's the chapter where you find out she's actually his wife. Finish chapter 15 and the family link between Sir Henry and Stapleton shows up.

## How it works

Each story relationship has a `revealed_in` chapter, and a `retracted_in` chapter if the book later shows it was false. Every query only follows relationships that are true at the reader's chapter:

```cypher
MATCH (x:Entity {book: $book, id: 'henry-baskerville'}), (y:Entity {book: $book, id: 'stapleton'})
WHERE x.first_seen <= $ch AND y.first_seen <= $ch
MATCH p = shortestPath((x)-[:CHILD_OF|SIBLING_OF|MARRIED_TO|RELATIVE_OF*..6]-(y))
WHERE all(r IN relationships(p)
          WHERE r.revealed_in <= $ch AND (r.retracted_in IS NULL OR r.retracted_in > $ch))
RETURN p
```

Names are filtered too, so the character list only shows people you've already met.

Every answer in the web page has a "Show the Cypher" link with the query that produced it.

## Graph model

Nodes:

| Label | Properties |
| --- | --- |
| `Book` | id, title, author, source, sections |
| `Section` | book, index, label, title |
| `Entity` (plus `Character`, `Place` or `Object`) | book, id, name, aliases, first_seen |
| `Reader` | name |

Relationships:

| Relationship | Meaning |
| --- | --- |
| `(Book)-[:HAS_SECTION]->(Section)`, `(Section)-[:NEXT]->(Section)` | book structure |
| `(Entity)-[:FIRST_APPEARS_IN]->(Section)` | where the reader first meets them |
| `(Reader)-[:READ_UP_TO]->(Section)` | a reader's bookmark in a book |
| `CHILD_OF`, `SIBLING_OF`, `MARRIED_TO`, `RELATIVE_OF`, `ENGAGED_TO`, `LOVES`, `FRIEND_OF`, `ENEMY_OF`, `WORKS_FOR`, `LIVES_AT`, `HIDING_AT`, `OWNS`, `WROTE`, `SUSPECTS`, `KILLED`, `SAME_PERSON_AS` | story facts, each with `revealed_in`, `retracted_in`, `quote`, `summary` |

## Storage mode

A single-file Relate store, `data/buddy.rl`, checked into the repo.

- It's a local app with no server, which is what an embedded database is for.
- One file is easy to commit and easy for anyone to open. After `pip install -r requirements.txt`:
  `python -c "import relate; c = relate.connect('data/buddy.rl', read_only=True).cursor(); c.execute('MATCH (b:Book) RETURN b.title, b.sections'); print(c.fetchall())"`
  (or `relate --database data/buddy.rl --read-only "..."` if you have the Relate command-line tool installed)
- The reviewed facts live in `data/books/<book>/facts.json`. `python -m buddy load` rebuilds the store from them.
- Relate has a single writer and locks the file while a connection is open. Opening takes a few milliseconds, so the web app, the CLI and the MCP server each open a connection per operation and close it right away (retrying if the file is busy). That way all three can share the same store.

## Setup

Python 3.10 or newer.

```
git clone https://github.com/vinayakg18/spoiler-free-reading-buddy
cd spoiler-free-reading-buddy
python -m venv .venv
.venv\Scripts\activate        # macOS/Linux: source .venv/bin/activate
pip install -r requirements.txt
uvicorn app:app
```

Then open http://127.0.0.1:8000. The Hound of the Baskervilles is already loaded, so you don't need an API key to try it.

## Adding a book

Any Project Gutenberg book that's split into headed sections (chapters, parts, staves, letters) can be added from the app or the CLI. Books without headings are rejected.

```
python -m buddy search "a christmas carol"
python -m buddy split 46      # preview how it splits
python -m buddy add 46        # needs ANTHROPIC_API_KEY
```

`add` downloads the book, splits it, and sends it to Claude one section at a time, in order. For each section the model only gets that section's text and the facts found so far, so it can't tag something earlier than the book actually reveals it. Each quote is checked against the section text, and any that don't match are flagged.

## Asking from Claude Desktop (MCP)

`buddy/mcp_server.py` exposes the graph as MCP tools: `list_books`, `where_am_i`, `people_met`, `who_is`, `how_connected`, `chapter_recap`.

The tools don't take a chapter. They read the reader's bookmark from the graph and cap every query at it, so the assistant can't ask about chapters you haven't read. You move the bookmark in the web app.

Add this to `claude_desktop_config.json` (`%APPDATA%\Claude\` on Windows, `~/Library/Application Support/Claude/` on macOS):

```json
{
  "mcpServers": {
    "reading-buddy": {
      "command": "C:\\path\\to\\spoiler-free-reading-buddy\\.venv\\Scripts\\python.exe",
      "args": ["-m", "buddy.mcp_server"],
      "cwd": "C:\\path\\to\\spoiler-free-reading-buddy"
    }
  }
}
```

Then ask something like "I'm Vinayak, reading The Hound of the Baskervilles. Who is Beryl?"

The assistant is told to answer only from the tools. A model that already knows the book could still slip, so the tools are what actually enforces it.

To look at the raw store (all chapters, so spoilers): `relate serve --mcp stdio --database data/buddy.rl --read-only`

## Limits

- Only books with headed sections.
- Extracted facts can be wrong. The Hound of the Baskervilles was checked by hand; books you add aren't.
- Reader names instead of accounts. It's a single-machine app for now.

Ideas for later: accounts, a hosted version, letting readers flag wrong facts.

## AI use

Required by the hackathon rules:

- Built with help from Claude (Anthropic) through Claude Code.
- The facts in `facts.json` were extracted by Claude one chapter at a time, then checked and fixed by hand.

Book text is from Project Gutenberg (public domain).
