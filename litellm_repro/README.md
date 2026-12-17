# LiteLLM semantic cache: embedding-model switch

LiteLLM's semantic caches (`redis-semantic`, `valkey-semantic`, `qdrant-semantic`) store each answer with an
embedding of its prompt. The cache key and the index name do not include the embedding model. After a switch to
another model with the same vector size, new prompts are compared against vectors from the old model in the same
index, with no error.

This folder measures what that does, through a live LiteLLM proxy, before and after a fix that adds the embedding
model to the semantic cache key (the default model's key is unchanged).

| File | What it does |
| --- | --- |
| `run_all.sh` | Everything: Redis Stack in Docker, LiteLLM at the base commit and with the fix, the embedding check, the proxy run |
| `embed_check.py` | Offline: similarity between old-model and new-model vectors for several model pairs |
| `fake_provider.py` | OpenAI-compatible stand-in. Real open embedding models on CPU, and a chat model that answers "Answer to: <question>" |
| `run_e2e.py` | Fills the cache with the old model, restarts the proxy on the new model, counts correct hits, wrong answers and misses |
| `faq.py` | 30 cached support questions with paraphrases, and 10 related questions that are never cached |
| `litellm-semantic-cache-embedding-model.patch` | The fix, against LiteLLM `26091c7` |

Run in a GitHub Codespace (needs Docker and internet, CPU only):

```bash
cd litellm_repro
bash run_all.sh 2>&1 | tee run_all.log
```
