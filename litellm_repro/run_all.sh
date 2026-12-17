#!/usr/bin/env bash
# LiteLLM semantic cache: embedding-model switch, before and after the fix.
# Runs in a GitHub Codespace (Docker and internet needed), CPU only, about 30 min.
#
#   cd litellm_repro && bash run_all.sh 2>&1 | tee run_all.log
#
# Optional: OPENAI_API_KEY=... also measures text-embedding-ada-002 -> text-embedding-3-small
# (embedding check only, a few cents). EMBED_OLD / EMBED_NEW pick the pair for the proxy run.
set -euo pipefail
cd "$(dirname "$0")"

BASE_SHA=26091c75637c0b0175d8804d5ebafa411fccbbc4
PATCH=litellm-semantic-cache-embedding-model.patch
EMBED_OLD=${EMBED_OLD:-redis/langcache-embed-v1}
EMBED_NEW=${EMBED_NEW:-redis/langcache-embed-v2}
REDIS_IMAGE=redis/redis-stack-server:7.4.0-v1
LITELLM_VERSION=1.115.0rc1
REDISVL_VERSION=0.26.0  # the version in LiteLLM's uv.lock

command -v uv >/dev/null || pip install -q uv
echo "== 1. Redis Stack ($REDIS_IMAGE)"
docker rm -f semcache-redis >/dev/null 2>&1 || true
docker run -d --name semcache-redis -p 6379:6379 "$REDIS_IMAGE" >/dev/null
until docker exec semcache-redis redis-cli PING 2>/dev/null | grep -q PONG; do sleep 1; done

echo "== 2. Tools (sentence-transformers, FastAPI)"
[ -x .venv-tools/bin/python ] || uv venv -q -p 3.12 .venv-tools
uv pip install -q --python .venv-tools/bin/python sentence-transformers fastapi uvicorn httpx numpy openai

echo "== 3. LiteLLM $LITELLM_VERSION (prebuilt) and the same with the fix"
# The prebuilt release avoids compiling LiteLLM's Rust extension from source.
# Its caching files are byte-identical to main at $BASE_SHA; the check below shows it.
rm -rf litellm-base litellm-fix ~/.cache/puccinialin 2>/dev/null || true
for b in base fix; do
  if [ ! -x "venv-$b/bin/litellm" ]; then
    uv venv -q -p 3.12 "venv-$b"
    uv pip install -q --python "venv-$b/bin/python" "litellm[proxy]==$LITELLM_VERSION" "redisvl==$REDISVL_VERSION"
  fi
done
SP_FIX=$(venv-fix/bin/python -c 'import sysconfig; print(sysconfig.get_paths()["purelib"])')
if ! grep -q _semantic_cache_embedding_model_fragment "$SP_FIX/litellm/caching/caching.py"; then
  patch -p1 -d "$SP_FIX" < litellm-semantic-cache-embedding-model.src.patch
fi
SP_BASE=$(venv-base/bin/python -c 'import sysconfig; print(sysconfig.get_paths()["purelib"])')
echo "base caching.py vs main $BASE_SHA:"
for f in caching.py redis_semantic_cache.py valkey_semantic_cache.py qdrant_semantic_cache.py; do
  curl -sf "https://raw.githubusercontent.com/BerriAI/litellm/$BASE_SHA/litellm/caching/$f" -o /tmp/main_$f
  cmp -s "/tmp/main_$f" "$SP_BASE/litellm/caching/$f" && echo "  same: $f" || echo "  DIFFERENT: $f"
done
grep -q _semantic_cache_embedding_model_fragment "$SP_FIX/litellm/caching/caching.py" || { echo "fix NOT applied"; exit 1; }
grep -q _semantic_cache_embedding_model_fragment "$SP_BASE/litellm/caching/caching.py" && { echo "base is patched by mistake"; exit 1; }
echo "fix applied in venv-fix only"
for b in base fix; do
  [ -n "$(venv-$b/bin/python -c 'import redisvl' 2>&1)" ] && uv pip install -q --python "venv-$b/bin/python" "redisvl==$REDISVL_VERSION"
  echo "$b: redisvl $(venv-$b/bin/python -c 'import redisvl; print(redisvl.__version__)')"
done
df -h . | tail -n 1

echo "== 4. Embedding check: how close are old and new vectors?"
OPENAI_FLAG=""; [ -n "${OPENAI_API_KEY:-}" ] && OPENAI_FLAG="--openai"
.venv-tools/bin/python embed_check.py $OPENAI_FLAG | tail -n 40

echo "== 5. Proxy run: fill with $EMBED_OLD, query with $EMBED_NEW"
export FAKE_PROVIDER_KEY=not-a-real-key
export EMBED_MODELS="{\"embed-old\": \"$EMBED_OLD\", \"embed-new\": \"$EMBED_NEW\"}"
.venv-tools/bin/uvicorn fake_provider:app --port 8001 > fake_provider.log 2>&1 &
PROVIDER_PID=$!
trap 'kill $PROVIDER_PID 2>/dev/null; pkill -f "litellm --config" 2>/dev/null || true' EXIT
until curl -sf localhost:8001/calls >/dev/null; do sleep 2; done
.venv-tools/bin/python run_e2e.py --build "base=$PWD/venv-base" --build "fix=$PWD/venv-fix" ${THRESHOLDS:-}

echo "== 6. Pack results"
{ echo "litellm $LITELLM_VERSION (caching code = main $BASE_SHA)"; echo "embed-old $EMBED_OLD"; echo "embed-new $EMBED_NEW"; echo "redis $REDIS_IMAGE"; } > e2e_out/setup.txt
tar czf litellm_repro_out.tgz e2e_out embed_check.json run_all.log 2>/dev/null || tar czf litellm_repro_out.tgz e2e_out embed_check.json
echo "Done. Download litellm_repro_out.tgz (and run_all.log)."
