"""Predict what a semantic cache does after an embedding-model switch.

Cached questions are embedded with the old model. Later questions are embedded
with the new model (the switch) or the old model (control), and the nearest
cached question is a hit when cosine similarity >= threshold, the rule LiteLLM's
semantic caches use. No Redis or proxy needed.

    python embed_check.py            # open models on CPU
    OPENAI_API_KEY=... python embed_check.py --openai   # also ada-002 -> 3-small
"""

import argparse
import json

import numpy as np

from faq import CACHED, UNSEEN

PAIRS = [
    ("redis/langcache-embed-v1", "redis/langcache-embed-v2"),
    ("BAAI/bge-small-en", "BAAI/bge-small-en-v1.5"),
    ("sentence-transformers/all-MiniLM-L6-v2", "sentence-transformers/all-MiniLM-L12-v2"),
]
THRESHOLDS = [0.8, 0.85, 0.9, 0.95]


def st_encoder(name):
    from sentence_transformers import SentenceTransformer

    model = SentenceTransformer(name)
    return lambda texts: model.encode(texts, normalize_embeddings=True)


def openai_encoder(name):
    from openai import OpenAI

    client = OpenAI()

    def encode(texts):
        data = client.embeddings.create(model=name, input=texts).data
        vectors = np.array([d.embedding for d in data])
        return vectors / np.linalg.norm(vectors, axis=1, keepdims=True)

    return encode


def score(stored, stored_intents, queries, query_intents):
    sims = queries @ stored.T
    best = sims.argmax(axis=1)
    top = sims.max(axis=1)
    rows = []
    for t in THRESHOLDS:
        correct = int(sum(1 for i, s in enumerate(top) if s >= t and stored_intents[best[i]] == query_intents[i]))
        wrong = int(sum(1 for i, s in enumerate(top) if s >= t and stored_intents[best[i]] != query_intents[i]))
        rows.append({"threshold": t, "correct_hits": correct, "wrong_answers": wrong,
                     "misses": len(top) - correct - wrong})
    return rows, top


def run_pair(old_name, new_name, encoder):
    old, new = encoder(old_name), encoder(new_name)
    intents = list(CACHED)
    stored = old([CACHED[i][0] for i in intents])
    q_text = [CACHED[i][1] for i in intents] + list(UNSEEN.values())
    q_intents = intents + list(UNSEEN)
    dims = (stored.shape[1], new(["x"]).shape[1])
    result = {"old": old_name, "new": new_name, "dims": dims}
    if dims[0] != dims[1]:
        result["note"] = "different vector sizes: Redis rejects the switch, so the bug cannot occur"
        return result
    for label, enc in (("control_same_model", old), ("after_switch", new)):
        rows, top = score(stored, intents, enc(q_text), q_intents)
        result[label] = rows
        result[label + "_top_similarity_median"] = round(float(np.median(top)), 3)
    same_text = float(np.mean(np.sum(old(q_text) * new(q_text), axis=1)))
    result["same_text_cross_model_cosine_mean"] = round(same_text, 3)
    return result


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--openai", action="store_true")
    args = parser.parse_args()
    results = [run_pair(o, n, st_encoder) for o, n in PAIRS]
    if args.openai:
        results.append(run_pair("text-embedding-ada-002", "text-embedding-3-small", openai_encoder))
    print(json.dumps(results, indent=1))
    with open("embed_check.json", "w") as f:
        json.dump(results, f, indent=1)
    total = len(CACHED) + len(UNSEEN)
    for r in results:
        print(f"\n{r['old']} -> {r['new']}  dims {r['dims']}")
        if "note" in r:
            print("  " + r["note"])
            continue
        print(f"  same text, old vs new model: mean cosine {r['same_text_cross_model_cosine_mean']}")
        for label in ("control_same_model", "after_switch"):
            for row in r[label]:
                print(f"  {label:20} t={row['threshold']:.2f}  correct {row['correct_hits']:2}/{total}"
                      f"  wrong answers {row['wrong_answers']:2}  misses {row['misses']:2}")


if __name__ == "__main__":
    main()
