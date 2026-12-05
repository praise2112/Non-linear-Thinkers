"""Run a pipeline worktree with every Apertus call logged: kind, model, characters, tokens, latency, cache or live.

Usage: uv run python cmp_instrument.py <worktree> <log jsonl> <budget file> <max gateway calls> <script.py | -m module> [args...]
The budget file holds the gateway requests spent so far across runs; a request past the maximum raises instead.
Every invoice handled by a pipeline's run_or_hold gets an "invoice" line with its wall time.
"""
import concurrent.futures
import fcntl
import importlib
import json
import pkgutil
import runpy
import sys
import threading
import time
from pathlib import Path

from openai._base_client import SyncHttpxClientWrapper
from openai.resources.chat.completions import Completions

worktree, log_path, budget_path = Path(sys.argv[1]).resolve(), Path(sys.argv[2]).resolve(), Path(sys.argv[3]).resolve()
max_gateway = int(sys.argv[4])
target, rest = sys.argv[5], sys.argv[6:]
sys.path[:0] = [str(worktree / "src"), str(worktree)]
import os  # noqa: E402

os.chdir(worktree)

from invoice_pipeline import llm  # noqa: E402

assert str(worktree) in llm.__file__, llm.__file__
log_lock = threading.Lock()
current = {"invoice": None, "out": None}


def write(entry):
    with log_lock, log_path.open("a") as log:
        log.write(json.dumps({**entry, "invoice": entry.get("invoice", current["invoice"]), "out": current["out"]}) + "\n")


prompts = {}
for module_info in pkgutil.iter_modules([str(worktree / "src/invoice_pipeline")]):
    try:
        module = importlib.import_module(f"invoice_pipeline.{module_info.name}")
    except ImportError:
        continue
    for name, value in vars(module).items():
        if isinstance(value, str) and len(value) > 80 and name.isupper():
            prompts.setdefault(value, f"{module_info.name}.{name}")


def kind_of(system):
    if system in prompts:
        return prompts[system]
    starts = [name for prompt, name in prompts.items() if system.startswith(prompt)]
    return max(starts, key=len) if starts else "other:" + system[len(llm.IDENTITY):][:40]


def describe(request):
    messages = request["messages"]
    return {"model": request["model"], "kind": kind_of(messages[0]["content"]),
            "chars_in": sum(len(message["content"]) for message in messages)}


class RecordJson:
    """Stands in for the json module inside llm.py, to see every cache record read or written."""

    def __getattr__(self, name):
        return getattr(json, name)

    def loads(self, text, *args, **kwargs):
        value = json.loads(text, *args, **kwargs)
        if isinstance(value, dict) and "request" in value:
            write({"event": "record", "source": "cache", **describe(value["request"]),
                   "chars_out": len(value.get("raw") or ""), "format": value.get("format"),
                   "answered": value.get("answer") is not None})
        return value

    def dumps(self, value, *args, **kwargs):
        if isinstance(value, dict) and "request" in value:
            write({"event": "record", "source": "live", **describe(value["request"]),
                   "chars_out": len(value.get("raw") or ""), "format": value.get("format"),
                   "answered": value.get("answer") is not None})
        return json.dumps(value, *args, **kwargs)


llm.json = RecordJson()


def spend():
    budget_path.touch()
    with budget_path.open("r+") as budget:
        fcntl.flock(budget, fcntl.LOCK_EX)
        spent = int(budget.read() or 0)
        if spent >= max_gateway:
            raise RuntimeError(f"gateway budget of {max_gateway} requests spent")
        budget.seek(0)
        budget.truncate()
        budget.write(str(spent + 1))


real_send = SyncHttpxClientWrapper.send


def counted_send(self, request, *args, **kwargs):
    if "chat/completions" in str(request.url):
        spend()
        write({"event": "http"})
    return real_send(self, request, *args, **kwargs)


SyncHttpxClientWrapper.send = counted_send
real_create = Completions.create


def timed_create(self, *args, **kwargs):
    entry = {"event": "call", **describe(kwargs), "format": kwargs["response_format"]["type"]}
    start = time.perf_counter()
    try:
        response = real_create(self, *args, **kwargs)
    except Exception as error:
        write({**entry, "seconds": time.perf_counter() - start, "error": repr(error)[:200]})
        raise
    message = response.choices[0].message
    reasoning = getattr(message, "reasoning_content", None) or getattr(message, "reasoning", None) or ""
    usage = response.usage
    write({**entry, "seconds": time.perf_counter() - start, "finish": response.choices[0].finish_reason,
           "chars_out": len(message.content or ""), "chars_reasoning": len(reasoning),
           "prompt_tokens": usage.prompt_tokens if usage else None,
           "completion_tokens": usage.completion_tokens if usage else None})
    return response


Completions.create = timed_create
real_map = concurrent.futures.ThreadPoolExecutor.map


def timed_map(self, fn, *iterables, **kwargs):
    if getattr(fn, "__name__", "") != "run_or_hold":
        return real_map(self, fn, *iterables, **kwargs)
    out = sys.argv[sys.argv.index("--out") + 1] if "--out" in sys.argv else None

    def timed(invoice_id):
        current.update(invoice=invoice_id, out=out)
        start = time.perf_counter()
        result = fn(invoice_id)
        write({"event": "invoice", "invoice": invoice_id, "seconds": time.perf_counter() - start,
               "decision": result.get("decision")})
        return result

    return real_map(self, timed, *iterables, **kwargs)


concurrent.futures.ThreadPoolExecutor.map = timed_map
if target == "-m":
    sys.argv = [rest[0], *rest[1:]]
    runpy.run_module(rest[0], run_name="__main__", alter_sys=True)
else:
    sys.argv = [target, *rest]
    runpy.run_path(target, run_name="__main__")
