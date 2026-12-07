"""Read a book one section at a time and pull out story facts with Claude.

Spoiler safety by construction: when section N is processed, the model sees
only section N's text plus the facts found in sections 1..N-1. It never sees
later text, so it cannot tag a fact with an earlier section than the one that
actually reveals it.
"""
import json
import re

import anthropic

from .model import ENTITY_KINDS, REL_TYPES

MODEL = "claude-opus-5-5"

SCHEMA = {
    "type": "object",
    "additionalProperties": False,
    "required": ["new_entities", "new_facts", "retractions"],
    "properties": {
        "new_entities": {
            "type": "array",
            "items": {
                "type": "object",
                "additionalProperties": False,
                "required": ["id", "name", "kind", "aliases"],
                "properties": {
                    "id": {"type": "string", "description": "lowercase-hyphenated stable id, e.g. 'sir-henry'"},
                    "name": {"type": "string"},
                    "kind": {"type": "string", "enum": ENTITY_KINDS},
                    "aliases": {"type": "array", "items": {"type": "string"}},
                },
            },
        },
        "new_facts": {
            "type": "array",
            "items": {
                "type": "object",
                "additionalProperties": False,
                "required": ["from", "rel", "to", "quote", "summary"],
                "properties": {
                    "from": {"type": "string", "description": "entity id"},
                    "rel": {"type": "string", "enum": list(REL_TYPES)},
                    "to": {"type": "string", "description": "entity id"},
                    "quote": {"type": "string", "description": "short verbatim sentence from THIS section that reveals the fact"},
                    "summary": {"type": "string", "description": "one plain sentence a reader would understand"},
                },
            },
        },
        "retractions": {
            "type": "array",
            "items": {
                "type": "object",
                "additionalProperties": False,
                "required": ["fact_id", "quote", "summary"],
                "properties": {
                    "fact_id": {"type": "string"},
                    "quote": {"type": "string"},
                    "summary": {"type": "string"},
                },
            },
        },
    },
}

SYSTEM = """You build a spoiler-free knowledge graph of a novel for readers.
You are given ONE section of the book, plus the entities and facts already revealed earlier.
Report only what THIS section reveals to a first-time reader:
- new_entities: characters, places or important objects first mentioned here that matter to the plot. Reuse existing ids; never duplicate.
- new_facts: relationships that this section states or clearly shows, using only the allowed types. Record what the reader is told, even if it later proves false (e.g. a character claiming to be someone's sister).
- retractions: earlier facts that this section proves false.
Every quote must be copied exactly from this section's text. Use CHILD_OF only for parent and child; use RELATIVE_OF for any other family tie. Skip anything only hinted at. Be precise, not exhaustive: 0 to 8 facts per section is normal."""


def _norm(s: str) -> str:
    return re.sub(r"\s+", " ", s).strip().lower()


def extract_section(client, book_title, section, entities, facts):
    known = "\n".join(f"- {e['id']} ({e['kind']}): {e['name']}" for e in entities) or "(none yet)"
    active = [f for f in facts if f.get("retracted_in") is None]
    so_far = "\n".join(f"- {f['id']}: {f['from']} {f['rel']} {f['to']} ({f['summary']})" for f in active) or "(none yet)"
    rels = "\n".join(f"- {k}: {v}" for k, v in REL_TYPES.items())
    prompt = (
        f"Book: {book_title}\nSection {section['index']}: {section['label']} {section['title']}\n\n"
        f"Allowed relationship types:\n{rels}\n\nKnown entities:\n{known}\n\n"
        f"Facts revealed so far:\n{so_far}\n\n<section_text>\n{section['text']}\n</section_text>"
    )
    resp = client.beta.messages.create(
        model=MODEL,
        max_tokens=16000,
        betas=["server-side-fallback-2026-07-01"],
        fallbacks="default",
        system=SYSTEM,
        output_config={"effort": "medium", "format": {"type": "json_schema", "schema": SCHEMA}},
        messages=[{"role": "user", "content": prompt}],
    )
    if resp.stop_reason in ("refusal", "max_tokens"):
        raise RuntimeError(f"Section {section['index']}: stopped with {resp.stop_reason}")
    text = next(b.text for b in resp.content if b.type == "text")
    return json.loads(text)


def extract_book(book, sections, progress=print, client=None):
    """Returns the facts document (see data/books/*/facts.json)."""
    client = client or anthropic.Anthropic()
    doc = {
        "book": book,
        "sections": [{k: s[k] for k in ("index", "label", "title")} for s in sections],
        "entities": [],
        "facts": [],
    }
    ids = set()
    for s in sections:
        progress(f"Reading {s['label']} ({s['index']}/{len(sections)})")
        out = extract_section(client, book["title"], s, doc["entities"], doc["facts"])
        body = _norm(s["text"])
        for e in out["new_entities"]:
            if e["id"] not in ids:
                ids.add(e["id"])
                doc["entities"].append({**e, "first_seen": s["index"]})
        for f in out["new_facts"]:
            if f["from"] not in ids or f["to"] not in ids or f["from"] == f["to"]:
                continue
            doc["facts"].append({
                "id": f"f{len(doc['facts']) + 1}", **f,
                "revealed_in": s["index"], "retracted_in": None,
                # quote_found=False means the model paraphrased: flag for human review
                "quote_found": _norm(f["quote"]) in body, "checked": False,
            })
        by_id = {f["id"]: f for f in doc["facts"]}
        for r in out["retractions"]:
            f = by_id.get(r["fact_id"])
            if f and f["retracted_in"] is None and f["revealed_in"] < s["index"]:
                f["retracted_in"] = s["index"]
                f["retraction"] = {"quote": r["quote"], "summary": r["summary"],
                                   "quote_found": _norm(r["quote"]) in body}
    return doc
