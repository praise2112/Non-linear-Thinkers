"""Run the pipeline (invoice_pipeline.__main__ args) with a cap on Apertus gateway calls.

DRY=1 makes no call: each cache miss is counted and fails its invoice. CAP=<n> stops the run before call n+1.
Usage, from a pipeline checkout: [DRY=1] [CAP=200] uv run python <this file> <pipeline args...>
"""
import os
import runpy
import sys
import threading

from invoice_pipeline import llm

DRY = os.environ.get("DRY") == "1"
CAP = int(os.environ.get("CAP", "200"))
misses: set[str] = set()
clients: set = set()
lock = threading.Lock()
original = llm.ApertusClient.json_answer


class CallCapReached(BaseException):
    pass


def capped_json_answer(self, system, user, schema, max_tokens):
    request = {"model": self.model, "messages": [{"role": "system", "content": system},
                                                  {"role": "user", "content": user}],
               "temperature": 0, "max_tokens": max_tokens}
    key = llm.hashlib.sha256(llm.json.dumps([request, schema], sort_keys=True).encode()).hexdigest()
    if not (self.cache_dir / f"{key}.json").exists():
        with lock:
            misses.add(key)
            clients.add(self)
            if DRY:
                raise llm.ApertusAnswerError("dry run: cache miss")
            if sum(client.gateway_calls for client in clients) >= CAP:
                raise CallCapReached(f"{CAP} gateway calls reached")
    return original(self, system, user, schema, max_tokens)


llm.ApertusClient.json_answer = capped_json_answer
sys.argv = ["invoice_pipeline", *sys.argv[1:]]
try:
    runpy.run_module("invoice_pipeline", run_name="__main__")
finally:
    print(f"cache misses: {len(misses)}", flush=True)
