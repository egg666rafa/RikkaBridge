"""Install the pinned public encoder into the local workbench cache."""

from __future__ import annotations

import hashlib
import shutil
from pathlib import Path
from urllib.request import urlopen

from desk.embedding import LOCAL, MODEL_HASH, MODEL_PATH, TOKENIZER_HASH

SOURCE = (
    "https://huggingface.co/Xenova/bge-small-zh-v1.5/resolve/75c43b069aac4d136ba6bc1122f995fedcfd2781/"
)


def download(target: Path, source: str, digest: str):
    if not target.is_file():
        if target.parent != LOCAL / "bge":
            raise FileNotFoundError("RIKKA_BGE_PATH must contain verified.onnx and tokenizer.json.")
        target.parent.mkdir(parents=True, exist_ok=True)
        tmp = target.with_suffix(target.suffix + ".part")
        with urlopen(SOURCE + source, timeout=90) as response, tmp.open("wb") as output:
            shutil.copyfileobj(response, output)
        if hashlib.sha256(tmp.read_bytes()).hexdigest() != digest:
            raise ValueError("Model download checksum mismatch")
        tmp.replace(target)
    if hashlib.sha256(target.read_bytes()).hexdigest() != digest:
        raise ValueError(f"Unexpected file at {target}")


def run():
    LOCAL.mkdir(exist_ok=True)
    download(MODEL_PATH / "verified.onnx", "onnx/model_quantized.onnx", MODEL_HASH)
    download(MODEL_PATH / "tokenizer.json", "tokenizer.json", TOKENIZER_HASH)
    print("BGE-small-zh-v1.5 · tokenizer and encoder verified")


if __name__ == "__main__":
    run()
