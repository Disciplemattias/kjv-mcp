import hashlib
import re
import sqlite3
import tempfile
from contextlib import closing
from pathlib import Path

ROOT = Path(__file__).resolve().parent
DB = ROOT / "data/kjv.sqlite"
SOURCE = Path.home() / ".local/share/kjv/kjv.txt"
SHA256 = "1648a2cb04e58f807beb39440f2a3ad6ddcaa726c75addfbc629c45392ecd2b8"
BOOKS = {name: int(n) for name, n in (
    line.split("|") for line in (ROOT / "books.txt").read_text().splitlines()
)}
ALIASES = {name.lower(): name for name in BOOKS}
ALIASES.update({"psalm": "Psalms", "revelation": "Revelation of John"})
for name in BOOKS:
    first, _, rest = name.partition(" ")
    if first in ("I", "II", "III"):
        ALIASES[f"{len(first)} {rest.lower()}"] = name


def book_name(value):
    key = " ".join(value.lower().split())
    if key not in ALIASES:
        raise ValueError("Unknown book. Use the full English book name.")
    return ALIASES[key]


def parse(raw):
    if hashlib.sha256(raw).hexdigest() != SHA256:
        raise ValueError("Unexpected KJV source checksum. Check edition and export format.")
    for line in raw.decode("utf-8").splitlines():
        match = re.fullmatch(r"(?:(.+ )(?=Psalms ))?([A-Za-z ]+) (\d+):(\d+): (.+)", line)
        if not match:
            raise ValueError(f"Invalid record: {line[:60]}")
        prefix, book, chapter, verse, text = match.groups()
        yield book, int(chapter), int(verse), text, prefix or ""


def validate(conn):
    digest = hashlib.sha256()
    chapters = iter((b, c) for b, n in BOOKS.items() for c in range(1, n + 1))
    previous = None
    count = 0
    for i, book, chapter, verse, text, prefix in conn.execute("SELECT * FROM verses ORDER BY id"):
        count += 1
        if previous != (book, chapter):
            previous = (book, chapter)
            if previous != next(chapters, None):
                raise ValueError("Unexpected chapter order")
            expected = 1
        if i != count or verse != expected or not text.strip():
            raise ValueError(f"Invalid sequence at {book} {chapter}:{verse}")
        expected += 1
        digest.update(f"{prefix}{book} {chapter}:{verse}: {text}\n".encode())
    if count != 31102 or next(chapters, None) or digest.hexdigest() != SHA256:
        raise ValueError("Database verification failed. Rebuild with bible.py.")


def build(source=SOURCE, target=DB):
    target.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=target.parent) as tmp:
        path = Path(tmp) / "new.sqlite"
        with closing(sqlite3.connect(path)) as conn, conn:
            conn.execute("""CREATE TABLE verses (
                id INTEGER PRIMARY KEY, book TEXT, chapter INTEGER, verse INTEGER,
                text TEXT, prefix TEXT, UNIQUE(book,chapter,verse))""")
            conn.executemany("INSERT INTO verses VALUES(NULL,?,?,?,?,?)", parse(source.read_bytes()))
            validate(conn)
        path.replace(target)


def connect():
    return sqlite3.connect(DB.as_uri() + "?mode=ro", uri=True)


if __name__ == "__main__":
    import argparse
    parser = argparse.ArgumentParser()
    parser.add_argument("source", nargs="?", type=Path, default=SOURCE)
    build(parser.parse_args().source)
    print(f"Verified 31,102 verses in {DB}")
