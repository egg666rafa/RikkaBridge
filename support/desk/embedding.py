"""Reuse the trial BGE-small-zh-v1.5 encoder and normalized CLS convention without its private data."""

from __future__ import annotations

import hashlib
import os
import re
import unicodedata
from functools import lru_cache
from itertools import pairwise
from pathlib import Path
from threading import Lock

import numpy as np
import onnxruntime as ort
from tokenizers import Tokenizer

ROOT = Path(__file__).resolve().parents[1]
LOCAL = ROOT / ".local"
MODEL_PATH = Path(os.getenv("RIKKA_BGE_PATH", LOCAL / "bge"))
MODEL_HASH = "15b717c382bcb518ba457b93ea6850ede7f4f1cd8937454aa06972366cd19bcc"
TOKENIZER_HASH = "48cea5d44424912a6fd1ea647bf4fe50b55ab8b1e5879c3275f80e339e8fae26"
PREFIX = re.compile(
    r"^\s*[\[【#]*\s*(?:bug|feat(?:ure)?(?: request)?|enhancement|问题反馈|功能请求|功能建议|建议|需求|缺陷)\s*[\]】:#：\-]+\s*",
    re.IGNORECASE,
)


def normalize(text: str):
    text = unicodedata.normalize("NFKC", text).casefold().strip()
    while PREFIX.match(text):
        text = PREFIX.sub("", text).strip()
    return text


def tokens(text: str):
    """Chinese overlapping bigrams and whole Latin tokens for serial numbers, models and exceptions."""
    words = []
    for part in re.findall(r"[\u3400-\u9fff]+|[a-z0-9_]+", normalize(text)):
        if part[0].isascii():
            words.append(part)
        else:
            words.extend(part)
            words.extend(a + b for a, b in pairwise(part))
    return words


def vector(x):
    return "[" + ",".join(format(float(n), ".8g") for n in x) + "]"


class Encoder:
    def __init__(self):
        for name, digest in [("verified.onnx", MODEL_HASH), ("tokenizer.json", TOKENIZER_HASH)]:
            if hashlib.sha256((MODEL_PATH / name).read_bytes()).hexdigest() != digest:
                raise RuntimeError(f"Unexpected BGE artifact: {name}")
        self.tokenizer = Tokenizer.from_file(str(MODEL_PATH / "tokenizer.json"))
        self.tokenizer.enable_truncation(max_length=192)
        self.tokenizer.enable_padding()
        opt = ort.SessionOptions()
        opt.intra_op_num_threads = 3
        self.session = ort.InferenceSession(
            str(MODEL_PATH / "verified.onnx"), opt, providers=["CPUExecutionProvider"]
        )
        self.mutex = Lock()

    def batch(self, texts):
        with self.mutex:
            encoded = self.tokenizer.encode_batch([normalize(t) for t in texts])
            tensors = {
                name: np.array([getattr(t, attr) for t in encoded], dtype=np.int64)
                for name, attr in [
                    ("input_ids", "ids"),
                    ("attention_mask", "attention_mask"),
                    ("token_type_ids", "type_ids"),
                ]
            }
            a = self.session.run(None, tensors)[0][:, 0, :]
            return a / np.linalg.norm(a, axis=1, keepdims=True)

    def encode(self, text):
        return vector(self.batch([text])[0])


@lru_cache(maxsize=1)
def encoder():
    return Encoder()
