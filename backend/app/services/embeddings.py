"""Local text embeddings. Runs on the CPU and sends no text to other services."""
import re
import threading
from functools import lru_cache
from pathlib import Path

import numpy as np

# Fine-tuned by train/finetune.py. Without this folder, the original model is
# downloaded once (133 MB).
TUNED = Path(__file__).resolve().parents[2] / "models" / "citekit-embed"
BASE = "BAAI/bge-small-en-v1.5"
BASE_REVISION = "5c38ec7c405ec4b44b94cc5a9bb96e735b38267a"
# Stored with each vector, since vectors from different models cannot be
# compared. Change it whenever the model files change.
MODEL_NAME = "citekit-embed-1" if TUNED.exists() else "bge-small-en-v1.5"

QUERY_PREFIX = "Represent this sentence for searching relevant passages: "
MAX_TOKENS = 384
BATCH = 4  # with 16, memory use passes the 512 MB of small servers

_lock = threading.Lock()


@lru_cache()
def _load():
    import onnxruntime
    from huggingface_hub import hf_hub_download
    from tokenizers import Tokenizer

    if TUNED.exists():
        model, vocabulary = TUNED / "model.onnx", TUNED / "tokenizer.json"
    else:
        model = hf_hub_download(BASE, "onnx/model.onnx", revision=BASE_REVISION)
        vocabulary = hf_hub_download(BASE, "tokenizer.json", revision=BASE_REVISION)
    tokenizer = Tokenizer.from_file(str(vocabulary))
    tokenizer.enable_truncation(MAX_TOKENS)
    tokenizer.enable_padding()
    options = onnxruntime.SessionOptions()
    # Several threads take three times the processor time, too much for small servers
    options.intra_op_num_threads = 1
    options.enable_cpu_mem_arena = False  # gives memory back after each batch
    session = onnxruntime.InferenceSession(
        str(model), options, providers=["CPUExecutionProvider"]
    )
    return tokenizer, session


def _embed(texts: list[str]) -> np.ndarray:
    with _lock:  # one download, even if two requests arrive first
        tokenizer, session = _load()
    # Similar lengths together, so short texts are not padded to the longest
    order = sorted(range(len(texts)), key=lambda i: len(texts[i]))
    vectors: list = [None] * len(texts)
    for start in range(0, len(order), BATCH):
        ids = order[start:start + BATCH]
        batch = tokenizer.encode_batch([texts[i] for i in ids])
        found = session.run(None, {
            "input_ids": np.array([e.ids for e in batch], dtype=np.int64),
            "attention_mask": np.array([e.attention_mask for e in batch], dtype=np.int64),
            "token_type_ids": np.array([e.type_ids for e in batch], dtype=np.int64),
        })[0][:, 0]
        for i, vector in zip(ids, found / np.linalg.norm(found, axis=1, keepdims=True)):
            vectors[i] = vector
    return np.stack(vectors)


def embed_query(text: str) -> np.ndarray:
    return _embed([QUERY_PREFIX + text])[0]


def embed_texts(texts: list[str]) -> np.ndarray:
    return _embed(texts)


def paper_text(paper: dict) -> str:
    """Same layout as in training."""
    return re.sub(r"[ \t]+", " ", f"{paper['title']}\n{paper.get('abstract') or ''}").strip()
