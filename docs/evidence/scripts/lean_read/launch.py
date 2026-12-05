"""Run invoice_pipeline with every json_answer (cache hits too) and every gateway call logged to $CALL_LOG."""
import json, os, sys, threading, time
from invoice_pipeline import llm, __main__ as pipeline

LOG = os.environ["CALL_LOG"]
lock = threading.Lock()
local = threading.local()
orig_answer = llm.ApertusClient.json_answer
orig_init = llm.ApertusClient.__init__


def write(record):
    with lock, open(LOG, "a") as f:
        f.write(json.dumps(record) + "\n")


def kind(system):
    return system.split("\n", 1)[1][:50] if "\n" in system else system[:50]


def json_answer(self, system, user, schema, max_tokens):
    local.kind = kind(system)
    local.gateway = 0
    start = time.time()
    try:
        return orig_answer(self, system, user, schema, max_tokens)
    finally:
        write({"event": "answer", "model": self.model, "kind": local.kind, "gateway": local.gateway,
               "seconds": round(time.time() - start, 3), "thread": threading.get_ident()})


def init(self, model, cache_dir):
    orig_init(self, model, cache_dir)
    create = self.client.chat.completions.create

    def timed(**kwargs):
        if os.environ.get("OFFLINE") == "1":
            raise OSError("offline: cache miss")
        start = time.time()
        response = create(**kwargs)
        local.gateway += 1
        usage = response.usage
        write({"event": "gateway", "model": self.model, "kind": local.kind, "seconds": round(time.time() - start, 3),
               "format": kwargs["response_format"]["type"], "finish": response.choices[0].finish_reason,
               "prompt_tokens": usage.prompt_tokens if usage else None,
               "completion_tokens": usage.completion_tokens if usage else None})
        return response
    self.client.chat.completions.create = timed


llm.ApertusClient.json_answer = json_answer
llm.ApertusClient.__init__ = init
pipeline.ApertusClient = llm.ApertusClient
sys.argv[0] = "invoice_pipeline"
pipeline.main()
