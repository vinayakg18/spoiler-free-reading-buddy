"""Write a short plot summary for each section, one section at a time.

Each call sees only that section's text, so a summary can't mention anything
the reader hasn't reached yet.
"""
import json

import anthropic

MODEL = "claude-haiku-5-5"  # short summaries: the small model is plenty and costs about a cent per book

SYSTEM = (
    "Summarise one section of a novel for a reader who has just finished it. "
    "3 to 5 plain sentences, past tense, what happens in this section only. "
    "Use only the text given. Don't mention or hint at later events, and don't use outside knowledge of the book."
)


def summarize_section(client, book_title, section):
    resp = client.messages.create(
        model=MODEL,
        max_tokens=2000,
        system=SYSTEM,
        output_config={"effort": "low"},
        messages=[{"role": "user", "content":
                   f"Book: {book_title}\n{section['label']}: {section['title']}\n\n<section_text>\n{section['text']}\n</section_text>"}],
    )
    if resp.stop_reason in ("refusal", "max_tokens"):
        raise RuntimeError(f"{section['label']}: stopped with {resp.stop_reason}")
    return " ".join(b.text for b in resp.content if b.type == "text").strip()


def add_summaries(facts_path, sections, progress=print, client=None, only_missing=True):
    """Fill doc['sections'][i]['summary'] and save after each section."""
    client = client or anthropic.Anthropic()
    doc = json.loads(facts_path.read_text(encoding="utf-8"))
    text = {s["index"]: s for s in sections}
    for s in doc["sections"]:
        if only_missing and s.get("summary"):
            continue
        progress(f"Summarising {s['label']}")
        s["summary"] = summarize_section(client, doc["book"]["title"], {**s, "text": text[s["index"]]["text"]})
        facts_path.write_text(json.dumps(doc, indent=2, ensure_ascii=False), encoding="utf-8", newline="\n")
    return doc
