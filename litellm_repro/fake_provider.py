"""OpenAI-compatible stand-in provider for the LiteLLM proxy.

/v1/embeddings serves real open embedding models on CPU, so the semantic cache
sees real vectors. /v1/chat/completions answers "Answer to: <question>", so a
response names the question it was generated for. /calls counts chat calls,
which tells the client whether the proxy answered from its cache.

    EMBED_MODELS='{"embed-old": "redis/langcache-embed-v1", "embed-new": "redis/langcache-embed-v2"}' \
      uvicorn fake_provider:app --port 8001
"""

import json
import os
import threading

from fastapi import FastAPI, Request
from sentence_transformers import SentenceTransformer

app = FastAPI()
MODELS = {alias: SentenceTransformer(name) for alias, name in json.loads(os.environ["EMBED_MODELS"]).items()}
_lock = threading.Lock()
_chat_calls = {"count": 0}


def _texts(value):
    return [value] if isinstance(value, str) else list(value)


@app.post("/v1/embeddings")
async def embeddings(request: Request):
    body = await request.json()
    alias = body["model"].split("/")[-1]
    vectors = MODELS[alias].encode(_texts(body["input"]), normalize_embeddings=True)
    return {
        "object": "list",
        "model": alias,
        "data": [{"object": "embedding", "index": i, "embedding": v.tolist()} for i, v in enumerate(vectors)],
        "usage": {"prompt_tokens": 1, "total_tokens": 1},
    }


@app.post("/v1/chat/completions")
async def chat(request: Request):
    body = await request.json()
    question = body["messages"][-1]["content"]
    with _lock:
        _chat_calls["count"] += 1
        n = _chat_calls["count"]
    return {
        "id": f"chatcmpl-{n}",
        "object": "chat.completion",
        "created": 0,
        "model": body["model"],
        "choices": [{"index": 0, "finish_reason": "stop",
                     "message": {"role": "assistant", "content": f"Answer to: {question}"}}],
        "usage": {"prompt_tokens": 1, "completion_tokens": 1, "total_tokens": 2},
    }


@app.get("/calls")
async def calls():
    return {"count": _chat_calls["count"]}
