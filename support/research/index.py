"""Index the frozen public titles by default. Explicitly opt into a newer local collection."""

import argparse
import json

from desk.database import LOCAL, connect, schema
from desk.embedding import MODEL_HASH, TOKENIZER_HASH, normalize, vector
from research.replay import embed, load, sha


def run(collected=False):
    snapshot = (
        json.loads((LOCAL / "issues.json").read_text("utf-8")) if collected else load("issues.json")
    )
    rows = snapshot["issues"]
    titles = [x["title"] for x in rows]
    for x in rows:
        labels = set(x["labels"]) & {"bug", "enhancement"}
        x["category"] = next(iter(labels)) if len(labels) == 1 else None
    fingerprint = sha(
        [
            "single-v1",
            MODEL_HASH,
            TOKENIZER_HASH,
            [[x["id"], x["title"], normalize(x["title"]), x["opened"], x["category"]] for x in rows],
        ]
    )
    with connect() as db:
        schema(db)
        saved = db.execute("SELECT value FROM metadata WHERE key='index'").fetchone()
        if (
            saved
            and saved["value"] == fingerprint
            and db.execute("SELECT count(*) AS n FROM upstream").fetchone()["n"] == len(rows)
        ):
            print("Index up to date", len(rows))
            return
        matrix = embed(titles)
        db.execute("DELETE FROM upstream")
        with db.cursor().copy("COPY upstream (id,title,opened,embedding,category) FROM STDIN") as sink:
            for x, v in zip(rows, matrix, strict=True):
                sink.write_row((x["id"], x["title"], x["opened"], vector(v), x["category"]))
        db.execute(
            "INSERT INTO metadata VALUES ('index',%s) ON CONFLICT (key) DO UPDATE SET value=excluded.value",
            (fingerprint,),
        )
    print("Indexed", len(rows), "public issue titles")


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--collected", action="store_true", help="Use the fresh collection in .local")
    run(parser.parse_args().collected)
