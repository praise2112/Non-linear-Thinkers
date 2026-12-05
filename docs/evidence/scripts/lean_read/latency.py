"""Live, uncached, sequential: old field read, old totals read, merged read on the same invoices. Usage: latency.py ids.csv N"""
import csv, json, os, sys, time
from dotenv import dotenv_values
os.environ.update({k: v for k, v in dotenv_values(".env").items() if v})
from openai import OpenAI
from invoice_pipeline import extraction
from invoice_pipeline.llm import neutralize_markers
W = "explore/out/ocr_bakeoff/"
S = "/tmp/claude-1000/s/623872998913/scratchpad/"
requests = json.load(open(S + "old_requests.json")) | {"merged": [extraction.SYSTEM, extraction.SCHEMA, 1000]}
client = OpenAI(base_url=os.environ["LLM_BASE_URL"], api_key=os.environ["LLM_API_KEY"], timeout=180)
ids = [r["id"] for r in csv.DictReader(open(sys.argv[1]))][: int(sys.argv[2])]
order = ["extract", "totals", "merged"]
with open(S + "latency.jsonl", "a") as log:
    for index, invoice in enumerate(ids):
        path = next(W + d + f"/{invoice}.txt" for d in ("lighton4_hf", "heldout_lighton4", "fresh_lighton4") if os.path.exists(W + d + f"/{invoice}.txt"))
        user = f"<invoice>\n{neutralize_markers(open(path).read())}\n</invoice>"
        for kind in order[index % 3:] + order[: index % 3]:
            system, schema, max_tokens = requests[kind]
            start = time.time()
            response = client.chat.completions.create(
                model=os.environ["LLM_NAME"], temperature=0, max_tokens=max_tokens,
                messages=[{"role": "system", "content": system}, {"role": "user", "content": user}],
                response_format={"type": "json_schema", "json_schema": {"name": "answer", "strict": True, "schema": schema}})
            record = {"id": invoice, "kind": kind, "seconds": round(time.time() - start, 3), "finish": response.choices[0].finish_reason,
                      "prompt_tokens": response.usage.prompt_tokens, "completion_tokens": response.usage.completion_tokens,
                      "chars_out": len(response.choices[0].message.content or ""), "chars_in": len(system) + len(user)}
            log.write(json.dumps(record) + "\n"); print(record, flush=True)
