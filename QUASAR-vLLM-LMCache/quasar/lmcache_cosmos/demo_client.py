#!/usr/bin/env python3
"""Send the same long agent-style prompt to vLLM (OpenAI API) and report TTFT, total time and output.

  python demo_client.py --tag cold     # first time: prefill computed, KV stored via LMCache -> Cosmos+
  python demo_client.py --tag warm     # after restarting vLLM + LMCache: KV loaded from Cosmos+

Appends one JSON line per run to results.jsonl.
"""
import argparse
import json
import time
import urllib.request

NEEDLE = "The access code for the archive room is 7319-KESTREL."


def agent_transcript(n_turns):
    turns = []
    for i in range(n_turns):
        turns.append(
            "[tool:search] query='inventory batch %d'\n[observation] Batch %d contains %d crates of item SKU-%04d, "
            "stored in aisle %d, shelf %d. Last audit by team %s found no discrepancies. Temperature log normal; "
            "humidity %d%%. Next audit scheduled in %d days.\n" % (
                i, i, 10 + i % 37, (i * 7919) % 10000, i % 23, i % 9, "ABCDEFG"[i % 7], 30 + i % 40, 5 + i % 60))
        if i == int(n_turns * 0.37):
            turns.append("[tool:read_note] file='security.txt'\n[observation] %s Do not share it.\n" % NEEDLE)
    return "".join(turns)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--url", default="http://localhost:8000/v1/completions")
    ap.add_argument("--model", default="Qwen/Qwen3-0.6B")
    ap.add_argument("--turns", type=int, default=45)
    ap.add_argument("--tag", default="run")
    ap.add_argument("--max-tokens", type=int, default=16)
    ap.add_argument("--salt", default="", help="unique first line -> no prefix shared with earlier prompts")
    a = ap.parse_args()

    prompt = ("[session %s]\n" % a.salt if a.salt else "") + agent_transcript(a.turns) + "\n[user] What is the access code for the archive room? Answer with the code only.\n[assistant] The access code is"
    body = json.dumps({"model": a.model, "prompt": prompt, "max_tokens": a.max_tokens, "temperature": 0,
                       "stream": True, "stream_options": {"include_usage": True}}).encode()
    req = urllib.request.Request(a.url, data=body, headers={"Content-Type": "application/json"})
    t0 = time.perf_counter()
    ttft, text, usage = None, "", None
    with urllib.request.urlopen(req, timeout=1800) as r:
        for line in r:
            line = line.decode().strip()
            if not line.startswith("data:") or line == "data: [DONE]":
                continue
            d = json.loads(line[5:])
            if d.get("usage"):
                usage = d["usage"]
            for c in d.get("choices", []):
                if c.get("text"):
                    if ttft is None:
                        ttft = time.perf_counter() - t0
                    text += c["text"]
    total = time.perf_counter() - t0
    rec = {"tag": a.tag, "salt": a.salt, "turns": a.turns, "time": time.strftime("%Y-%m-%d %H:%M:%S"), "prompt_tokens": usage and usage.get("prompt_tokens"),
           "ttft_s": round(ttft or -1, 3), "total_s": round(total, 3), "output": text}
    print(json.dumps(rec, ensure_ascii=False))
    with open("results.jsonl", "a") as f:
        f.write(json.dumps(rec, ensure_ascii=False) + "\n")


if __name__ == "__main__":
    main()
