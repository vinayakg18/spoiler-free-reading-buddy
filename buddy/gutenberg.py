"""Find and download public-domain books from Project Gutenberg."""
import httpx

SEARCH = "https://gutendex.com/books"
UA = {"User-Agent": "spoiler-free-reading-buddy/0.1"}


def search(query, limit=8):
    r = httpx.get(SEARCH, params={"search": query, "languages": "en"}, headers=UA, timeout=90, follow_redirects=True)
    r.raise_for_status()
    out = []
    for b in r.json().get("results", [])[:limit]:
        out.append({
            "gutenberg_id": b["id"],
            "title": b["title"],
            "author": ", ".join(a["name"] for a in b.get("authors", [])),
            "text_url": _text_url(b.get("formats", {})),
        })
    return [b for b in out if b["text_url"]]


def _text_url(formats):
    for mime, url in formats.items():
        if mime.startswith("text/plain") and not url.endswith(".zip"):
            return url
    return None


DIRECT = "https://www.gutenberg.org/cache/epub/{gid}/pg{gid}.txt"


def info(gid):
    """Book metadata. Falls back to the direct text URL if the catalogue is slow."""
    try:
        r = httpx.get(f"{SEARCH}/{gid}", headers=UA, timeout=90, follow_redirects=True)
        r.raise_for_status()
        b = r.json()
    except httpx.HTTPError:
        return {"gutenberg_id": gid, "title": None, "author": "", "text_url": DIRECT.format(gid=gid)}
    return {"gutenberg_id": b["id"], "title": b["title"],
            "author": ", ".join(a["name"] for a in b.get("authors", [])), "text_url": _text_url(b.get("formats", {}))}


def download(url):
    r = httpx.get(url, headers=UA, timeout=60, follow_redirects=True)
    r.raise_for_status()
    return r.content.decode("utf-8-sig", errors="replace")
