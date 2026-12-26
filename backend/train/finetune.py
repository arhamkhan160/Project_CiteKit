"""
Fine-tune the embedding model on "short query -> paper" pairs, and check it
against the original on benchmarks it was never trained on.

Needs its own environment (PyTorch is not used by the app) and about 4 GB of GPU memory:

    pip install torch --index-url https://download.pytorch.org/whl/cu128
    pip install transformers onnx onnxscript onnxruntime pyarrow
    python finetune.py --out ../models/citekit-embed

Training data: BeIR/scidocs-generated-queries (CC BY-SA 4.0).
Tests: SciFact and NFCorpus, whose queries were written by people.

Result on 2026-12-26 (nDCG@10): no reliable gain on people's queries (SciFact
0.7005 -> 0.7001, NFCorpus 0.3437 -> 0.3464), only on machine-written ones
(0.9177 -> 0.9434). So the app keeps the original model. Real searches and the
papers users save for them would be better training data than this set.
To use a model that does win, save it with --out and change MODEL_NAME in
app/services/embeddings.py.
"""
import argparse
import csv
import gzip
import json
import math
import random
import time
from pathlib import Path

import pyarrow.parquet as pq
import torch
import torch.nn.functional as F
from huggingface_hub import hf_hub_download
from transformers import AutoModel, AutoTokenizer

BASE = "BAAI/bge-small-en-v1.5"
BASE_REVISION = "5c38ec7c405ec4b44b94cc5a9bb96e735b38267a"
QUERY_PREFIX = "Represent this sentence for searching relevant passages: "
MAX_TOKENS = 256
TEMPERATURE = 0.02
DEVICE = "cuda" if torch.cuda.is_available() else "cpu"


def download(repo: str, name: str, revision: str) -> str:
    return hf_hub_download(repo, name, repo_type="dataset", revision=revision)


# -------- Data -------- #

def training_pairs() -> tuple[list, list]:
    """(train, held out), each a list of (paper text, [queries]), split by paper."""
    path = download("BeIR/scidocs-generated-queries", "train.jsonl.gz",
                    "cf98811dd1e94557e7fc39d30f670512bb747aee")
    papers: dict[str, tuple[str, list]] = {}
    with gzip.open(path, "rt", encoding="utf-8") as f:
        for line in f:
            row = json.loads(line)
            if row["title"] and row["text"]:
                text = f"{row['title']}\n{row['text']}"
                papers.setdefault(text, (text, []))[1].append(row["query"])
    rows = list(papers.values())
    random.Random(0).shuffle(rows)
    return rows[1000:], rows[:1000]


def benchmark(name: str, revision: str, qrels_revision: str, split: str) -> dict:
    corpus = pq.read_table(
        download(f"BeIR/{name}", "corpus/corpus-00000-of-00001.parquet", revision)
    ).to_pylist()
    queries = pq.read_table(
        download(f"BeIR/{name}", "queries/queries-00000-of-00001.parquet", revision)
    ).to_pylist()
    relevant: dict[str, dict] = {}
    with open(download(f"BeIR/{name}-qrels", f"{split}.tsv", qrels_revision)) as f:
        for row in csv.DictReader(f, delimiter="\t"):
            if int(row["score"]) > 0:
                relevant.setdefault(row["query-id"], {})[row["corpus-id"]] = int(row["score"])
    text_of = {str(q["_id"]): q["text"] for q in queries}
    return {
        "ids": [str(d["_id"]) for d in corpus],
        "docs": [f"{d['title']}\n{d['text']}" for d in corpus],
        "queries": [text_of[q] for q in relevant],
        "relevant": list(relevant.values()),
    }


# -------- Model -------- #

def embed(model, tokenizer, texts: list[str]) -> torch.Tensor:
    batch = tokenizer(texts, padding=True, truncation=True, max_length=MAX_TOKENS,
                      return_tensors="pt").to(DEVICE)
    return F.normalize(model(**batch).last_hidden_state[:, 0].float(), dim=-1)


@torch.no_grad()
def embed_all(model, tokenizer, texts: list[str], size: int = 64) -> torch.Tensor:
    model.eval()
    order = sorted(range(len(texts)), key=lambda i: len(texts[i]))
    out = torch.empty(len(texts), model.config.hidden_size)
    for start in range(0, len(order), size):
        ids = order[start:start + size]
        with torch.autocast(DEVICE, dtype=torch.bfloat16):
            out[ids] = embed(model, tokenizer, [texts[i] for i in ids]).cpu()
    return out


def score(model, tokenizer, data: dict) -> list[float]:
    """nDCG@10 of every query."""
    docs = embed_all(model, tokenizer, data["docs"])
    queries = embed_all(model, tokenizer, [QUERY_PREFIX + q for q in data["queries"]])
    result = []
    for row, relevant in zip((queries @ docs.T).topk(10).indices.tolist(), data["relevant"]):
        gain = sum(relevant.get(data["ids"][d], 0) / math.log2(i + 2)
                   for i, d in enumerate(row))
        best = sum(g / math.log2(i + 2)
                   for i, g in enumerate(sorted(relevant.values(), reverse=True)[:10]))
        result.append(gain / best)
    return result


def compare(before: list[float], after: list[float]) -> str:
    """Average difference with a 95% bootstrap interval over queries."""
    diffs = [b - a for a, b in zip(before, after)]
    rng = random.Random(0)
    means = sorted(sum(rng.choices(diffs, k=len(diffs))) / len(diffs) for _ in range(2000))
    return (f"{sum(before) / len(before):.4f} -> {sum(after) / len(after):.4f}  "
            f"difference {sum(diffs) / len(diffs):+.4f} [{means[50]:+.4f}, {means[1949]:+.4f}]")


def train(model, tokenizer, rows: list, epochs: int, batch_size: int, lr: float) -> None:
    """Each query must pick its own paper out of all papers in the batch."""
    optimizer = torch.optim.AdamW(model.parameters(), lr=lr, weight_decay=0.01)
    total = epochs * (len(rows) // batch_size)
    schedule = torch.optim.lr_scheduler.LambdaLR(
        optimizer, lambda s: min(1, (s + 1) / (0.1 * total)) * max(0, 1 - s / total)
    )
    rng, step, started = random.Random(0), 0, time.time()
    model.gradient_checkpointing_enable()  # fits large batches in 4 GB
    torch.cuda.empty_cache()
    model.train()
    for _ in range(epochs):
        rng.shuffle(rows)
        for start in range(0, len(rows) - batch_size + 1, batch_size):
            batch = rows[start:start + batch_size]
            with torch.autocast(DEVICE, dtype=torch.bfloat16):
                queries = embed(model, tokenizer,
                                [QUERY_PREFIX + rng.choice(q) for _, q in batch])
                papers = embed(model, tokenizer, [text for text, _ in batch])
            scores = queries @ papers.T / TEMPERATURE
            target = torch.arange(len(batch), device=DEVICE)
            loss = (F.cross_entropy(scores, target) + F.cross_entropy(scores.T, target)) / 2
            loss.backward()
            torch.nn.utils.clip_grad_norm_(model.parameters(), 1.0)
            optimizer.step()
            schedule.step()
            optimizer.zero_grad()
            step += 1
            if step % 50 == 0:
                print(f"step {step}/{total} loss {loss.item():.4f} {time.time() - started:.0f}s",
                      flush=True)


class LastHidden(torch.nn.Module):
    """Plain inputs and output, as the ONNX exporter needs."""

    def __init__(self, model):
        super().__init__()
        self.model = model

    def forward(self, input_ids, attention_mask, token_type_ids):
        return self.model(input_ids=input_ids, attention_mask=attention_mask,
                          token_type_ids=token_type_ids).last_hidden_state


def export(model, tokenizer, out: Path) -> None:
    """Write the 8-bit ONNX file the app loads."""
    from onnxruntime.quantization import quantize_dynamic

    out.mkdir(parents=True, exist_ok=True)
    model.gradient_checkpointing_disable()
    wrapped = LastHidden(model.cpu()).eval()
    sample = tokenizer(["a", "b c"], padding=True, return_tensors="pt")
    names = ["input_ids", "attention_mask", "token_type_ids"]
    full = out / "full.onnx"
    torch.onnx.export(
        wrapped, tuple(sample[n] for n in names), str(full), input_names=names,
        output_names=["last_hidden_state"], opset_version=17, dynamo=False,
        dynamic_axes={n: {0: "batch", 1: "tokens"} for n in [*names, "last_hidden_state"]},
    )
    quantize_dynamic(str(full), str(out / "model.onnx"))
    full.unlink()
    tokenizer.save_pretrained(out)
    for extra in out.iterdir():  # the app needs only these two
        if extra.name not in ("model.onnx", "tokenizer.json"):
            extra.unlink()


def main():
    parser = argparse.ArgumentParser(description="Fine-tune the embedding model")
    parser.add_argument("--epochs", type=int, default=1)
    parser.add_argument("--batch-size", type=int, default=64)
    parser.add_argument("--lr", type=float, default=1e-5)
    parser.add_argument("--out", type=Path, help="save the ONNX model here")
    args = parser.parse_args()
    torch.manual_seed(0)

    tokenizer = AutoTokenizer.from_pretrained(BASE, revision=BASE_REVISION)
    model = AutoModel.from_pretrained(BASE, revision=BASE_REVISION).to(DEVICE)
    rows, held_out = training_pairs()
    scifact = ("scifact", "b3b5335604bf5ee3c4447671af975ea25143d4f5",
               "2938d17dc3b09882fdb8c12bbbe2e2dc0e75a029")
    # Used only to choose how much of the fine-tuning to keep
    choose = benchmark(*scifact, "train")
    tests = {
        "SciFact test": benchmark(*scifact, "test"),
        "NFCorpus test": benchmark("nfcorpus", "b5026a0e96e8a7ac4f95f482a596389289d46269",
                                   "a451b3b26d3ae1358f259c1a3a4dd61fcea35a65", "test"),
        "SciDocs held-out papers": {
            "ids": [str(i) for i in range(len(held_out))],
            "docs": [text for text, _ in held_out],
            "queries": [queries[0] for _, queries in held_out],
            "relevant": [{str(i): 1} for i in range(len(held_out))],
        },
    }
    before = {name: score(model, tokenizer, data) for name, data in tests.items()}
    print("Original model scored", flush=True)
    original = {k: v.detach().clone() for k, v in model.state_dict().items()}

    train(model, tokenizer, rows, args.epochs, args.batch_size, args.lr)

    # Blending original and tuned weights often generalises better than either
    tuned = {k: v.detach().clone() for k, v in model.state_dict().items()}
    best = (-1.0, 0.0)
    for keep in (0.0, 0.25, 0.5, 0.75, 1.0):
        model.load_state_dict({
            k: torch.lerp(original[k], tuned[k], keep) if v.is_floating_point() else v
            for k, v in tuned.items()
        })
        values = score(model, tokenizer, choose)
        value = sum(values) / len(values)
        print(f"keep {keep:.2f} of the change: SciFact train queries {value:.4f}", flush=True)
        best = max(best, (value, keep))
    keep = best[1]
    model.load_state_dict({
        k: torch.lerp(original[k], tuned[k], keep) if v.is_floating_point() else v
        for k, v in tuned.items()
    })
    print(f"\nKept {keep:.2f}. nDCG@10, original -> fine-tuned, 95% interval:")
    for name, data in tests.items():
        print(f"{name:24} {compare(before[name], score(model, tokenizer, data))}", flush=True)
    if args.out and not keep:
        print("The original model is better, so nothing was saved.")
    elif args.out:
        export(model, tokenizer, args.out)
        print(f"Saved to {args.out}")


if __name__ == "__main__":
    main()
