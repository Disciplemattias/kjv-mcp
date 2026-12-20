import re
from contextlib import closing

from mcp.server.mcpserver import MCPServer

from bible import SHA256, book_name, connect, validate

mcp = MCPServer("kjv-mcp", instructions="""
Quote Scripture only from returned text fields and cite the references.
Preserve KJV wording, punctuation and spelling. Never substitute another translation.
Label interpretation separately. Report missing exact matches and tool failures.
Distinguish occurrences from matching verses. State search scope and case settings.
Only claim an exhaustive search after running it. Follow next_offset to list all hits.
""")

with closing(connect()) as db:
    validate(db)


def record(row):
    _, book, chapter, verse, text, prefix = row
    result = {"reference": f"{book} {chapter}:{verse}", "text": text}
    if prefix and verse == 1:
        result["heading"] = prefix.rstrip()
    return result


def lookup(db, book, chapter, verse):
    row = db.execute("SELECT * FROM verses WHERE book=? AND chapter=? AND verse=?",
                     (book, chapter, verse)).fetchone()
    if not row:
        raise ValueError(f"No verse at {book} {chapter}:{verse}")
    return row


def span(reference, single=False, radius=0):
    match = re.fullmatch(r"(.+?) (\d{1,3}):(\d{1,3})(?:-(?:(\d{1,3}):)?(\d{1,3}))?",
                         reference.strip().replace("–", "-"))
    if not match or (single and match[5]):
        raise ValueError("Use John 3:16" if single else "Use John 3:16, John 3:16-18 or John 3:36-4:2")
    book = book_name(match[1])
    with closing(connect()) as db:
        start = lookup(db, book, int(match[2]), int(match[3]))
        end = lookup(db, book, int(match[4] or match[2]), int(match[5])) if match[5] else start
        if not 0 <= end[0] - start[0] < 200:
            raise ValueError("Specify 1 to 200 verses in forward order")
        return [record(row) for row in db.execute(
            "SELECT * FROM verses WHERE book=? AND id BETWEEN ? AND ? ORDER BY id",
            (book, start[0] - radius, end[0] + radius))]


@mcp.tool()
def source_info() -> dict:
    """Identify the verified kjv-terminal export used for all tools."""
    return dict(module="engKJV2006eb", version="22.29", sha256=SHA256,
                books=66, chapters=1189, verses=31102)


@mcp.tool()
def get_verse(reference: str) -> dict:
    """Read one exact KJV verse by full reference, e.g. John 3:16 or 1 John 4:8."""
    return span(reference, single=True)[0]


@mcp.tool()
def get_passage(reference: str) -> dict:
    """Read up to 200 consecutive verses, e.g. John 3:16-18 or Genesis 1:31-2:3."""
    return {"verses": span(reference)}


@mcp.tool()
def get_chapter(book: str, chapter: int) -> dict:
    """Return a complete chapter by full book name and chapter number."""
    book = book_name(book)
    with closing(connect()) as db:
        lookup(db, book, chapter, 1)
        return {"verses": [record(row) for row in db.execute(
            "SELECT * FROM verses WHERE book=? AND chapter=? ORDER BY verse", (book, chapter))]}


@mcp.tool()
def get_context(reference: str, radius: int = 3) -> dict:
    """Include up to 20 verses on each side, crossing chapters within the same book."""
    if not 0 <= radius <= 20:
        raise ValueError("Use radius 0–20")
    return {"focus": reference, "verses": span(reference, single=True, radius=radius)}


@mcp.tool()
def compare_passages(references: list[str]) -> dict:
    """Retrieve 2–8 selected passages across books for comparison, e.g. Genesis 1:1 and John 1:1-3."""
    if not 2 <= len(references) <= 8:
        raise ValueError("Supply 2–8 passages")
    return {"passages": [get_passage(ref) for ref in references]}


@mcp.tool()
def verify_quote(reference: str, quote: str) -> dict:
    """Check exact full text and literal substring separately, including case and ¶. Join verses with one space."""
    if not quote.strip():
        raise ValueError("Supply a quotation")
    verses = span(reference)
    text = " ".join(v["text"] for v in verses)
    return {"exact_match": quote == text, "contains_exact_quote": quote in text, "verses": verses}


def search(query, book, case_sensitive, whole, limit, offset):
    if not query.strip() or len(query) > 500:
        raise ValueError("Supply 1–500 characters including non-whitespace")
    if whole and not re.fullmatch(r"[^\W\d_]+(?:[’'-][^\W\d_]+)*", query):
        raise ValueError("Supply one word or use search_phrase")
    if not 0 <= limit <= 100 or offset < 0:
        raise ValueError("Use limit 0–100 and a nonnegative offset")
    pattern = re.escape(query)
    if whole:
        pattern = rf"\b{pattern}\b"
    regex = re.compile(pattern, 0 if case_sensitive else re.IGNORECASE)
    sql = "SELECT * FROM verses"
    params = ()
    if book is not None:
        book = book_name(book)
        sql += " WHERE book=?"
        params = (book,)
    hits = []
    occurrences = matching = 0
    with closing(connect()) as db:
        for row in db.execute(sql + " ORDER BY id", params):
            count = len(regex.findall(row[4]))
            if count:
                if offset <= matching < offset + limit:
                    hits.append(dict(record(row), occurrences=count))
                occurrences += count
                matching += 1
    return dict(query=query, book=book, case_sensitive=case_sensitive,
                occurrences=occurrences, matching_verses=matching, results=hits,
                next_offset=offset + limit if limit and offset + limit < matching else None)


@mcp.tool()
def search_word(word: str, book: str | None = None, case_sensitive: bool = False,
                limit: int = 25, offset: int = 0) -> dict:
    """Whole-word concordance. Punctuation separates words. Totals cover all hits, pages hold up to 100 verses."""
    return search(word, book, case_sensitive, True, limit, offset)


@mcp.tool()
def count_word(word: str, book: str | None = None, case_sensitive: bool = False) -> dict:
    """Count whole-word occurrences and distinct matching verses in one book or the Bible."""
    result = search_word(word, book, case_sensitive, 0)
    del result["results"], result["next_offset"]
    return result


@mcp.tool()
def search_phrase(phrase: str, book: str | None = None, case_sensitive: bool = False,
                  limit: int = 25, offset: int = 0) -> dict:
    """Literal non-overlapping substring matches within verses, including punctuation. Page with next_offset."""
    return search(phrase, book, case_sensitive, False, limit, offset)


if __name__ == "__main__":
    mcp.run(transport="stdio")
