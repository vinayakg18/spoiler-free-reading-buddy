# Spoiler-Free Reading Buddy

Ask questions about a novel and get answers built **only from the chapters you've finished**.

You're on chapter 8 of *The Hound of the Baskervilles* and you've lost track of who's who on the moor. Searching the web would spoil the ending. Here, you set "I've finished chapter 8" and ask:

- **Who is Beryl?** Stapleton's sister. She lives with him at Merripit House, knew Sir Charles well, and Sir Henry is falling for her. Each fact comes with the line from the book that reveals it.
- **Is Stapleton related to Sir Henry?** "Not known yet as of chapter 8. Keep reading."

Move the slider to chapter 12 and "Stapleton's sister" is crossed out, because that chapter reveals she is his wife. Finish chapter 15 and ask again: now you get the full family chain from Sir Henry to Stapleton.

> Demo video: _TODO_

## How it works

Every relationship in the graph records **the section where the book reveals it**. When the book later proves it false, the relationship also records **the section that disproves it**. A question only follows relationships that are live at the reader's section:

```cypher
// "How are Sir Henry and Stapleton related?" for a reader who has finished chapter $ch
MATCH (x:Entity {book: $book, id: 'henry-baskerville'}), (y:Entity {book: $book, id: 'stapleton'})
WHERE x.first_seen <= $ch AND y.first_seen <= $ch
MATCH p = shortestPath((x)-[:CHILD_OF|SIBLING_OF|MARRIED_TO|RELATIVE_OF*..6]-(y))
WHERE all(r IN relationships(p)
          WHERE r.revealed_in <= $ch AND (r.retracted_in IS NULL OR r.retracted_in > $ch))
RETURN p
```

Even names are spoiler-checked: the character picker only lists people the reader has already met.

Every answer in the app has a **"Show the Cypher"** link that shows the exact query Relate ran, with its parameters.

### Ask an AI assistant, spoiler-free (MCP)

`buddy/mcp_server.py` is an MCP server, so Claude Desktop or any MCP client can be your book-club partner. Its tools are `list_books`, `where_am_i`, `people_met`, `who_is`, `how_connected` and `chapter_recap`.

**The assistant never chooses the chapter.** Every tool reads the reader's bookmark from the graph (`(:Reader)-[:READ_UP_TO]->(:Section)`) and caps the query at it. A curious model can't ask for chapter 15, and names you haven't met yet don't resolve. You move the bookmark in the web app.

Claude Desktop config (`%APPDATA%\Claude\claude_desktop_config.json` on Windows, `~/Library/Application Support/Claude/claude_desktop_config.json` on macOS):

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

Then ask: *"I'm Vinayak, reading The Hound of the Baskervilles. Who is Beryl?"*

The assistant is told to use only what the tools return. A model that already knows the book could still slip, so the tools are the guarantee and the instructions are a backstop.

To inspect the raw store with Relate's own MCP server instead (read-only, all chapters, so it will show spoilers):

```
relate serve --mcp stdio --database data/buddy.rl --read-only
```

### Adding a book on demand

Search any Project Gutenberg title in the app. If the book is divided into headed sections (chapters, parts, staves, letters), the app:

1. downloads it and splits it at the headings (books without headed sections are rejected),
2. reads it **one section at a time, in order**. For each section, Claude sees only that section plus the facts found so far, and reports new facts and any earlier facts this section disproves,
3. checks that every quote really appears in that section (unverified quotes are flagged for review),
4. saves the facts to `data/books/<book>/facts.json` and loads them into Relate.

Because the model never sees later sections while it processes section N, a fact can't be tagged earlier than the point where the book reveals it.

## The graph model

| Node | Key properties |
| --- | --- |
| `Book` | id, title, author, source, sections |
| `Section` | book, index (reading order), label ("Chapter 7"), title |
| `Entity:Character` / `Entity:Place` / `Entity:Object` | book, id, name, aliases, first_seen |
| `Reader` | name |

| Relationship | Meaning |
| --- | --- |
| `(Book)-[:HAS_SECTION]->(Section)`, `(Section)-[:NEXT]->(Section)` | Book structure |
| `(Entity)-[:FIRST_APPEARS_IN]->(Section)` | Where the reader meets them |
| `(Reader)-[:READ_UP_TO]->(Section)` | Each reader's bookmark per book |
| Story relationships: `CHILD_OF`, `SIBLING_OF`, `MARRIED_TO`, `RELATIVE_OF`, `ENGAGED_TO`, `LOVES`, `FRIEND_OF`, `ENEMY_OF`, `WORKS_FOR`, `LIVES_AT`, `HIDING_AT`, `OWNS`, `WROTE`, `SUSPECTS`, `KILLED`, `SAME_PERSON_AS` | Each carries `revealed_in`, `retracted_in`, `quote`, `summary` |

## Storage mode, and why

**Single-file Relate store: `data/buddy.rl`.** It's committed to this repo, so you can inspect it with no setup:

```
relate --database data/buddy.rl --read-only "MATCH (b:Book) RETURN b.title, b.sections"
```

- The app runs on one machine with no server, which is exactly what an embedded store is for.
- One file is easy to commit, copy and inspect.
- The plain `facts.json` files are the reviewable source of truth. `python -m buddy load` rebuilds the store from them.
- Relate allows a single writer and locks the file while a connection is open. Opening takes only a few milliseconds, so the web app, the command line and the MCP server each open a connection per operation, close it straight away, and retry briefly if the file is locked. That lets all three share one store file.

## Setup

Requires Python 3.10+.

```
git clone https://github.com/vinayakg18/spoiler-free-reading-buddy
cd spoiler-free-reading-buddy
python -m venv .venv
.venv\Scripts\activate            # macOS/Linux: source .venv/bin/activate
pip install -r requirements.txt
uvicorn app:app
```

Open http://127.0.0.1:8000. *The Hound of the Baskervilles* is already in the store, so no API key is needed to try it.

To add more books you need a Claude API key (`ANTHROPIC_API_KEY`):

```
python -m buddy search "a christmas carol"
python -m buddy add 46        # Gutenberg id
```

## Limits and next steps

- Only books divided into headed sections are supported.
- Extracted facts can be wrong. The bundled book was reviewed by hand (see below). Books you add yourself are not.
- Next: accounts instead of reader names, a hosted version, and letting readers flag wrong facts.

## AI use

Required by the hackathon rules:

- Built with help from Claude (Anthropic) through Claude Code.
- The facts in `facts.json` were extracted by Claude one chapter at a time, then checked and fixed by hand.

Built for the Relate by Neo4j hackathon. Book text is from Project Gutenberg (public domain).
