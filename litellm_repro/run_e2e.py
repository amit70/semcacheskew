"""Before/after proof through a live LiteLLM proxy with a redis-semantic cache.

For each LiteLLM build (base, fix), each similarity threshold, and each
scenario, Redis is flushed and:
  1. a proxy using embedding model "embed-old" answers every cached question
     once, which fills the semantic cache;
  2. the proxy is restarted, using "embed-old" again (scenario "same") or
     "embed-new" (scenario "switch", the upgrade), and is asked each
     paraphrase and each unseen question.
A response counts as a cache hit when the provider's chat-call counter did not
move. A hit is correct when its "Answer to: <question>" names the asked intent,
otherwise it is another question's answer.

    python run_e2e.py --build base=/path/venv-base --build fix=/path/venv-fix
"""

import argparse
import json
import os
import secrets
import signal
import subprocess
import time
from pathlib import Path

import httpx

from faq import CACHED, UNSEEN, intent_of

PROVIDER = "http://localhost:8001"
PROXY_PORT = 4000
PROXY = f"http://localhost:{PROXY_PORT}"
OUT = Path("e2e_out")
MASTER_KEY = os.environ.get("LITELLM_MASTER_KEY") or "sk-" + secrets.token_hex(32)
AUTH = {"Authorization": f"Bearer {MASTER_KEY}"}

CONFIG = """model_list:
  - model_name: faq-bot
    litellm_params:
      model: openai/faq-bot
      api_base: {provider}/v1
      api_key: os.environ/FAKE_PROVIDER_KEY
  - model_name: embed-old
    litellm_params:
      model: openai/embed-old
      api_base: {provider}/v1
      api_key: os.environ/FAKE_PROVIDER_KEY
  - model_name: embed-new
    litellm_params:
      model: openai/embed-new
      api_base: {provider}/v1
      api_key: os.environ/FAKE_PROVIDER_KEY
litellm_settings:
  cache: true
  cache_params:
    type: redis-semantic
    redis_url: redis://localhost:6379
    similarity_threshold: {threshold}
    redis_semantic_cache_embedding_model: {embedding_model}
"""


def flush_redis():
    subprocess.run(["docker", "exec", "semcache-redis", "redis-cli", "FLUSHALL"], check=True, capture_output=True)


def start_proxy(venv, config_path, log_path):
    cmd = [f"{venv}/bin/litellm", "--config", str(config_path), "--port", str(PROXY_PORT), "--num_workers", "2"]
    log = open(log_path, "w")
    env = {**os.environ, "LITELLM_MASTER_KEY": MASTER_KEY}
    proc = subprocess.Popen(cmd, stdout=log, stderr=subprocess.STDOUT, start_new_session=True, env=env)
    for _ in range(180):
        if proc.poll() is not None:
            raise RuntimeError(f"proxy exited during startup, see {log_path}")
        try:
            if httpx.get(f"{PROXY}/health/liveliness", timeout=2).status_code == 200:
                return proc, " ".join(cmd)
        except httpx.HTTPError:
            pass
        time.sleep(1)
    raise RuntimeError(f"proxy did not start in 3 min, see {log_path}")


def stop_proxy(proc):
    os.killpg(proc.pid, signal.SIGTERM)
    try:
        proc.wait(timeout=30)
    except subprocess.TimeoutExpired:
        os.killpg(proc.pid, signal.SIGKILL)
    time.sleep(2)


def provider_calls():
    return httpx.get(f"{PROVIDER}/calls", timeout=10).json()["count"]


def ask(question):
    before = provider_calls()
    r = httpx.post(f"{PROXY}/v1/chat/completions", timeout=120, headers=AUTH,
                   json={"model": "faq-bot", "messages": [{"role": "user", "content": question}]})
    r.raise_for_status()
    answer = r.json()["choices"][0]["message"]["content"]
    hit = provider_calls() == before
    answered_question = answer.removeprefix("Answer to: ")
    return {"question": question, "asked_intent": intent_of(question), "cache_hit": hit,
            "answer": answer, "answer_intent": intent_of(answered_question),
            "cache_key_header": r.headers.get("x-litellm-cache-key")}


def run(build, venv, threshold, scenario):
    tag = f"{build}_t{threshold}_{scenario}"
    flush_redis()
    cfg_fill = OUT / f"{tag}_fill.yaml"
    cfg_fill.write_text(CONFIG.format(provider=PROVIDER, threshold=threshold, embedding_model="embed-old"))
    proc, cmd = start_proxy(venv, cfg_fill, OUT / f"{tag}_fill_proxy.log")
    fill = [ask(q) for q, _ in CACHED.values()]
    stop_proxy(proc)

    query_model = "embed-old" if scenario == "same" else "embed-new"
    cfg_query = OUT / f"{tag}_query.yaml"
    cfg_query.write_text(CONFIG.format(provider=PROVIDER, threshold=threshold, embedding_model=query_model))
    proc, _ = start_proxy(venv, cfg_query, OUT / f"{tag}_query_proxy.log")
    queries = [ask(p) for _, p in CACHED.values()] + [ask(q) for q in UNSEEN.values()]
    stop_proxy(proc)

    hits = [q for q in queries if q["cache_hit"]]
    summary = {
        "build": build, "threshold": threshold, "scenario": scenario,
        "fill_embedding_model": "embed-old", "query_embedding_model": query_model,
        "fill_cache_hits": sum(q["cache_hit"] for q in fill),
        "queries": len(queries),
        "correct_hits": sum(1 for q in hits if q["answer_intent"] == q["asked_intent"]),
        "wrong_answers": sum(1 for q in hits if q["answer_intent"] != q["asked_intent"]),
        "misses": len(queries) - len(hits),
        "proxy_command": cmd,
    }
    (OUT / f"{tag}.json").write_text(json.dumps({"summary": summary, "fill": fill, "queries": queries}, indent=1))
    examples = [f"    asked {q['question']!r} got {q['answer']!r}" for q in hits
                if q["answer_intent"] != q["asked_intent"]][:3]
    print(f"{build:5} t={threshold} {scenario:6} correct {summary['correct_hits']:2}  "
          f"wrong answers {summary['wrong_answers']:2}  misses {summary['misses']:2}", flush=True)
    print("\n".join(examples), flush=True)
    return summary


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--build", action="append", required=True, help="name=/path/to/venv")
    parser.add_argument("--threshold", action="append", type=float)
    args = parser.parse_args()
    OUT.mkdir(exist_ok=True)
    builds = [b.split("=", 1) for b in args.build]
    thresholds = args.threshold or [0.8, 0.9]
    summaries = [run(name, venv, t, s) for name, venv in builds for t in thresholds for s in ("same", "switch")]
    (OUT / "summary.json").write_text(json.dumps(summaries, indent=1))
    lines = ["| Build | Threshold | Scenario | Correct hits | Wrong answers | Misses |", "| --- | --- | --- | --- | --- | --- |"]
    lines += [f"| {s['build']} | {s['threshold']} | {s['scenario']} | {s['correct_hits']} | {s['wrong_answers']} | "
              f"{s['misses']} |" for s in summaries]
    (OUT / "summary.md").write_text("\n".join(lines) + "\n")
    print("\n".join(lines))


if __name__ == "__main__":
    main()
