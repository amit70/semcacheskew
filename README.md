# semcacheskew

Reproductions of a freshness failure in LLM semantic caches: a cache keeps matching new prompts against vectors from an embedding model it no longer uses.

A semantic cache stores each LLM answer with an embedding of its prompt and serves it again for similar prompts. If the cache does not record which embedding model produced its vectors, a switch to another model with the same vector size keeps the old index in use. New prompts are then compared against old-model vectors, with no error.

This is the same failure as in the companion repos, one layer up the stack:

| Layer | What goes stale | Repo |
| --- | --- | --- |
| KV cache | Attention state computed by an earlier model revision | [kvskew](https://github.com/amit70/kvskew) |
| RAG | Document embeddings from an earlier embedding-model revision | [ragskew](https://github.com/amit70/ragskew) |
| Semantic cache | Prompt embeddings from an earlier embedding model | this repo |

## Reproductions

| Folder | Library | Status |
| --- | --- | --- |
| [`litellm_repro/`](litellm_repro/) | LiteLLM proxy, `redis-semantic` cache | Measured before and after a fix |

Each folder runs in a GitHub Codespace on CPU. See its README.
