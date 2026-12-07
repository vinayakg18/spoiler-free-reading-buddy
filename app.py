"""Spoiler-Free Reading Buddy web app.   Run:  uvicorn app:app --reload"""
import threading
import uuid

from fastapi import FastAPI, HTTPException
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel

from buddy import gutenberg
from buddy.store import ROOT, Store

store = Store()
app = FastAPI(title="Spoiler-Free Reading Buddy")
app.mount("/static", StaticFiles(directory=ROOT / "static"), name="static")
jobs = {}


@app.get("/")
def index():
    return FileResponse(ROOT / "static" / "index.html")


def _ch(book, ch):
    n = next((b["sections"] for b in store.books() if b["id"] == book), None)
    if n is None:
        raise HTTPException(404, "Unknown book")
    return max(1, min(int(ch), n))


@app.get("/api/books")
def books():
    return store.books()


@app.get("/api/books/{book}/sections")
def sections(book: str):
    return store.sections(book)


@app.get("/api/readers")
def readers():
    return store.readers()


class Progress(BaseModel):
    reader: str
    book: str
    ch: int


@app.get("/api/progress")
def get_progress(reader: str, book: str):
    return {"ch": store.progress(reader, book)}


@app.put("/api/progress")
def put_progress(p: Progress):
    store.set_progress(p.reader.strip()[:40] or "Reader", p.book, _ch(p.book, p.ch))
    return {"ok": True}


@app.get("/api/books/{book}/entities")
def entities(book: str, ch: int):
    return store.known_entities(book, _ch(book, ch))


@app.get("/api/books/{book}/who")
def who(book: str, id: str, ch: int):
    trace = []
    return {**store.who_is(book, id, _ch(book, ch), trace), "cypher": trace}


@app.get("/api/books/{book}/connection")
def connection(book: str, a: str, b: str, ch: int, family: bool = False):
    trace = []
    return {"path": store.connection(book, a, b, _ch(book, ch), family, trace), "cypher": trace}


@app.get("/api/books/{book}/recap")
def recap(book: str, ch: int):
    trace = []
    return {**store.recap(book, _ch(book, ch), trace), "cypher": trace}


@app.get("/api/books/{book}/map")
def graph_map(book: str, ch: int):
    return store.map(book, _ch(book, ch))


# ----- adding books on demand -----
@app.get("/api/search")
def search(q: str):
    return gutenberg.search(q)


class AddBook(BaseModel):
    gutenberg_id: int


@app.post("/api/books")
def add(req: AddBook):
    from buddy.pipeline import add_book
    jid = uuid.uuid4().hex[:8]
    jobs[jid] = {"status": "running", "log": []}

    def run():
        try:
            jobs[jid]["book"] = add_book(req.gutenberg_id, store, progress=jobs[jid]["log"].append)
            jobs[jid]["status"] = "done"
        except Exception as e:  # shown to the user in the page
            jobs[jid].update(status="error", error=str(e))

    threading.Thread(target=run, daemon=True).start()
    return {"job": jid}


@app.get("/api/jobs/{jid}")
def job(jid: str):
    return jobs.get(jid) or {"status": "unknown"}
