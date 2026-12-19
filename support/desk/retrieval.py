"""One ranking implementation for live cases and chronological replay."""

from __future__ import annotations

from collections import Counter, defaultdict
from math import log1p
from threading import Lock

from .embedding import tokens


class Lexical:
    """Okapi BM25 for short issue titles. Rebuild from the eligible snapshot only."""

    def __init__(self, rows):
        self.postings = defaultdict(list)
        self.lengths = {}
        for row in rows:
            seq = tokens(row["title"])
            n = row["id"]
            self.lengths[n] = len(seq)
            for word, count in Counter(seq).items():
                self.postings[word].append((n, count))
        self.n = len(rows)
        self.avg = sum(self.lengths.values()) / max(1, self.n) or 1

    def rank(self, text, k=40):
        scores = Counter()
        for word in sorted(set(tokens(text))):
            postings = self.postings.get(word, ())
            f = len(postings)
            idf = log1p((self.n - f + 0.5) / (f + 0.5))
            for n, count in postings:
                weight = 1.2 * (0.25 + 0.75 * self.lengths[n] / self.avg)
                scores[n] += idf * count * 2.2 / (count + weight)
        return sorted(scores, key=lambda n: (-scores[n], n))[:k]


def fusion(lexical, semantic):
    scores = Counter()
    for rank in (lexical, semantic):
        for i, key in enumerate(rank[:40], 1):
            scores[key] += 1 / (15 + i)
    return sorted(scores, key=lambda i: (-scores[i], i))


def route(db, topic):
    """BGE 5-NN on labelled historical titles. Show agreement, never treat it as a probability."""
    from .embedding import encoder

    if not db.execute("SELECT 1 FROM upstream WHERE category IS NOT NULL LIMIT 1").fetchone():
        return None
    votes = db.execute(
        """SELECT id,category FROM upstream WHERE category IS NOT NULL
        ORDER BY embedding <=> %s::vector,id LIMIT 5""",
        (encoder().encode(topic),),
    ).fetchall()
    label, count = Counter(r["category"] for r in votes).most_common(1)[0]
    return {"label": label, "count": count, "votes": votes}


def build_lexical(db):
    records = db.execute("SELECT id,title,opened FROM upstream ORDER BY id").fetchall()
    return Lexical(records), {r["id"]: r for r in records}


_cached = None
_lock = Lock()


def public_index(db):
    """Reuse the immutable public snapshot until the indexer commits a new fingerprint."""
    global _cached
    record = db.execute("SELECT value FROM metadata WHERE key='index'").fetchone()
    if not record:
        return build_lexical(db)
    with _lock:
        if not _cached or _cached[0] != record["value"]:
            _cached = (record["value"], build_lexical(db))
        return _cached[1]


def search(db, query, limit=5):
    from .embedding import encoder

    lexical, lookup = public_index(db)
    if not lookup:
        return []
    ann = db.execute(
        """SELECT id,1-(embedding <=> %s::vector) AS sim FROM upstream
                     ORDER BY sim DESC,id LIMIT 40""",
        (encoder().encode(query),),
    ).fetchall()
    sims = {x["id"]: x["sim"] for x in ann}
    lex = lexical.rank(query)
    ids = fusion(lex, list(sims))[:limit]
    return [
        {
            "id": n,
            "title": lookup[n]["title"],
            "opened": lookup[n]["opened"].date().isoformat(),
            "similarity": round(sims[n], 3) if n in sims else None,
            "url": f"https://github.com/rikkahub/rikkahub/issues/{n}",
        }
        for n in ids
    ]
