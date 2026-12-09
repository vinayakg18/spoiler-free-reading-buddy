"""Relate store: load facts documents and answer spoiler-safe questions.

Every story relationship carries revealed_in / retracted_in (section indexes).
A relationship is "live" for a reader at section ch when
    revealed_in <= ch AND (retracted_in IS NULL OR retracted_in > ch)
"""
import json
import time
from pathlib import Path

import relate

from .model import ENTITY_KINDS, FAMILY, REL_TYPES

ROOT = Path(__file__).resolve().parent.parent
DB_PATH = ROOT / "data" / "buddy.rl"
BOOKS_DIR = ROOT / "data" / "books"

LIVE = "r.revealed_in <= $ch AND (r.retracted_in IS NULL OR r.retracted_in > $ch)"

class Store:
    """Short-lived Relate connections, one per operation.

    Relate allows a single writer and locks the file while a connection is
    open, and connections are thread-affine. Opening is cheap (a few ms), so
    every read and every write opens, runs and closes on the calling thread.
    That lets the web app, the command line and the MCP server share one
    store file: if another process holds the lock, we wait briefly and retry.
    """

    def __init__(self, path=DB_PATH):
        self.path = str(path)
        Path(path).parent.mkdir(parents=True, exist_ok=True)

    def _open(self, read_only):
        deadline = time.monotonic() + 10
        while True:
            try:
                return relate.connect(self.path, read_only=read_only)
            except relate.OperationalError as e:
                if "locked" not in str(e) or time.monotonic() > deadline:
                    raise
                time.sleep(0.05)

    def q(self, cypher, trace=None, **params):
        if trace is not None:
            trace.append({"cypher": cypher, "params": params})
        db = self._open(read_only=Path(self.path).exists())
        try:
            cur = db.cursor()
            cur.execute(cypher, params)
            return cur.fetchall()
        finally:
            db.close()

    def write(self, statements):
        db = self._open(read_only=False)
        try:
            for cypher, params in statements:
                db.cursor().execute(cypher, params)
            db.commit()
        except Exception:
            db.rollback()
            raise
        finally:
            db.close()

    # ---------- loading ----------
    def load_book(self, doc):
        b = doc["book"]
        bid = b["id"]
        st = [
            ("MATCH (n {book: $b}) DETACH DELETE n", {"b": bid}),
            ("MATCH (bk:Book {id: $b}) DETACH DELETE bk", {"b": bid}),
            ("CREATE (:Book {id: $b, title: $t, author: $a, source: $s, sections: $n})",
             {"b": bid, "t": b["title"], "a": b.get("author", ""), "s": b.get("source", ""), "n": len(doc["sections"])}),
        ]
        for s in doc["sections"]:
            st.append(("MATCH (bk:Book {id: $b}) CREATE (bk)-[:HAS_SECTION]->(:Section {book: $b, index: $i, label: $l, title: $t, summary: $sm})",
                       {"b": bid, "i": s["index"], "l": s["label"], "t": s["title"], "sm": s.get("summary")}))
        st.append(("MATCH (a:Section {book: $b}), (c:Section {book: $b}) WHERE c.index = a.index + 1 CREATE (a)-[:NEXT]->(c)", {"b": bid}))
        for e in doc["entities"]:
            kind = e["kind"] if e["kind"] in ENTITY_KINDS else "Object"
            st.append((f"MATCH (s:Section {{book: $b, index: $fs}}) "
                       f"CREATE (:Entity:{kind} {{book: $b, id: $id, name: $name, aliases: $al, first_seen: $fs}})-[:FIRST_APPEARS_IN]->(s)",
                       {"b": bid, "id": e["id"], "name": e["name"], "al": e.get("aliases", []), "fs": e["first_seen"]}))
        for f in doc["facts"]:
            if f["rel"] not in REL_TYPES:
                continue
            st.append((f"MATCH (a:Entity {{book: $b, id: $from}}), (c:Entity {{book: $b, id: $to}}) "
                       f"CREATE (a)-[:{f['rel']} {{fact_id: $fid, revealed_in: $rv, retracted_in: $rt, quote: $qt, summary: $sm, "
                       f"retraction: $rs, checked: $ck}}]->(c)",
                       {"b": bid, "from": f["from"], "to": f["to"], "fid": f["id"], "rv": f["revealed_in"],
                        "rt": f.get("retracted_in"), "qt": f["quote"], "sm": f["summary"],
                        "rs": (f.get("retraction") or {}).get("summary"), "ck": bool(f.get("checked"))}))
        self.write(st)

    def load_all(self):
        for p in sorted(BOOKS_DIR.glob("*/facts.json")):
            self.load_book(json.loads(p.read_text(encoding="utf-8")))

    # ---------- readers ----------
    def set_progress(self, reader, book, ch):
        self.write([
            ("MERGE (r:Reader {name: $r}) WITH r OPTIONAL MATCH (r)-[x:READ_UP_TO]->(:Section {book: $b}) DELETE x", {"r": reader, "b": book}),
            ("MATCH (r:Reader {name: $r}), (s:Section {book: $b, index: $ch}) CREATE (r)-[:READ_UP_TO]->(s)", {"r": reader, "b": book, "ch": ch}),
        ])

    def progress(self, reader, book):
        rows = self.q("MATCH (:Reader {name: $r})-[:READ_UP_TO]->(s:Section {book: $b}) RETURN s.index AS ch", r=reader, b=book)
        return rows[0]["ch"] if rows else 1

    def readers(self):
        return [r["name"] for r in self.q("MATCH (r:Reader) RETURN r.name AS name ORDER BY name")]

    # ---------- questions ----------
    def books(self):
        return self.q("MATCH (b:Book) RETURN b.id AS id, b.title AS title, b.author AS author, b.sections AS sections ORDER BY title")

    def sections(self, book):
        return self.q("MATCH (s:Section {book: $b}) RETURN s.index AS index, s.label AS label, s.title AS title ORDER BY index", b=book)

    def known_entities(self, book, ch):
        """Only entities the reader has met: even a name can be a spoiler."""
        return self.q("MATCH (e:Entity {book: $b}) WHERE e.first_seen <= $ch "
                      "RETURN e.id AS id, e.name AS name, e.aliases AS aliases, labels(e) AS labels, e.first_seen AS first_seen ORDER BY name", b=book, ch=ch)

    def who_is(self, book, eid, ch, trace=None):
        live = self.q(f"MATCH (e:Entity {{book: $b, id: $id}})-[r]-(o:Entity) WHERE e.first_seen <= $ch AND {LIVE} "
                      "RETURN type(r) AS rel, startNode(r) = e AS outgoing, o.id AS other_id, o.name AS other, r.summary AS summary, "
                      "r.quote AS quote, r.revealed_in AS revealed_in ORDER BY revealed_in", trace, b=book, id=eid, ch=ch)
        disproved = self.q("MATCH (e:Entity {book: $b, id: $id})-[r]-(o:Entity) WHERE r.retracted_in <= $ch "
                           "RETURN type(r) AS rel, o.name AS other, r.summary AS summary, r.revealed_in AS revealed_in, "
                           "r.retracted_in AS retracted_in, r.retraction AS why ORDER BY retracted_in", trace, b=book, id=eid, ch=ch)
        return {"live": live, "disproved": disproved}

    def connection(self, book, a, b, ch, family_only=False, trace=None):
        types = "|".join(FAMILY if family_only else REL_TYPES)
        rows = self.q(
            f"MATCH (x:Entity {{book: $bk, id: $a}}), (y:Entity {{book: $bk, id: $b}}) "
            f"WHERE x.first_seen <= $ch AND y.first_seen <= $ch "
            f"MATCH p = shortestPath((x)-[:{types}*..6]-(y)) "
            f"WHERE all(r IN relationships(p) WHERE {LIVE}) "
            "RETURN [n IN nodes(p) | n.name] AS names, "
            "[r IN relationships(p) | {rel: type(r), from: startNode(r).name, to: endNode(r).name, summary: r.summary, quote: r.quote, revealed_in: r.revealed_in}] AS steps",
            trace, bk=book, a=a, b=b, ch=ch)
        return rows[0] if rows else None

    def recap(self, book, ch, trace=None):
        new = self.q("MATCH (a:Entity {book: $b})-[r]->(o:Entity) WHERE r.revealed_in = $ch "
                     "RETURN a.name AS from, type(r) AS rel, o.name AS to, r.summary AS summary, r.quote AS quote", trace, b=book, ch=ch)
        gone = self.q("MATCH (a:Entity {book: $b})-[r]->(o:Entity) WHERE r.retracted_in = $ch "
                      "RETURN a.name AS from, type(r) AS rel, o.name AS to, r.summary AS summary, r.retraction AS why, r.revealed_in AS revealed_in, r.retracted_in AS retracted_in", trace, b=book, ch=ch)
        met = self.q("MATCH (e:Entity {book: $b, first_seen: $ch}) RETURN e.name AS name ORDER BY name", b=book, ch=ch)
        story = self.q("MATCH (s:Section {book: $b, index: $ch}) RETURN s.summary AS summary", trace, b=book, ch=ch)
        return {"story": story[0]["summary"] if story else None, "new": new, "disproved": gone, "met": [m["name"] for m in met]}

    def map(self, book, ch):
        nodes = self.known_entities(book, ch)
        edges = self.q(f"MATCH (a:Entity {{book: $b}})-[r]->(o:Entity) WHERE {LIVE} "
                       "RETURN a.id AS source, o.id AS target, type(r) AS rel", b=book, ch=ch)
        return {"nodes": nodes, "edges": edges}
