"""Ask Apertus for a JSON answer through the OpenAI-compatible gateway, with a disk cache."""

import hashlib
import json
import os
import re
import threading
import time
from pathlib import Path

from openai import OpenAI

REASONING_END = re.compile(r"<\|inner_suffix\|>|</think>")
REASONING_MARKERS = ("<|inner_prefix|>", "<|inner_suffix|>", "<think>", "</think>", "</thought>", "<channel|>")
IDENTITY = "You are Apertus, developed by the Swiss AI Initiative in Switzerland.\n"


class ApertusAnswerError(Exception):
    """Apertus returned an unreadable answer or one outside the requested schema."""


class ApertusClient:
    """One gateway connection; every answer is cached on disk by a hash of its request."""

    def __init__(self, model: str, cache_dir: Path):
        self.model = model
        self.cache_dir = cache_dir
        self.max_completion_tokens: int | None = None
        self.reasoning_effort: str | None = None
        self.gateway_calls = 0
        self.tokens = 0
        self._count_lock = threading.Lock()
        self.cache_dir.mkdir(parents=True, exist_ok=True)
        self.client = OpenAI(
            base_url=os.environ["LLM_BASE_URL"],
            api_key=os.environ["LLM_API_KEY"],
            timeout=180,
            max_retries=5,
        )

    def json_answer(self, system: str, user: str, schema: dict, max_tokens: int) -> dict:
        request = {
            "model": self.model,
            "messages": [{"role": "system", "content": system}, {"role": "user", "content": user}],
            "temperature": 0,
            # Thinking models share the completion budget between reasoning and JSON.
            "max_tokens": self.max_completion_tokens or (max_tokens + 8192 if self.model.endswith("-thinking") else max_tokens),
        }
        if self.reasoning_effort is not None:
            request["reasoning_effort"] = self.reasoning_effort
        key = hashlib.sha256(json.dumps([request, schema], sort_keys=True).encode()).hexdigest()
        cached = self.cache_dir / f"{key}.json"
        if cached.exists():
            record = json.loads(cached.read_text())
            if record["answer"] is None:
                raise ApertusAnswerError("No JSON object in cached answer")
            return checked_answer(record["answer"], schema)

        strict = {"type": "json_schema", "json_schema": {"name": "answer", "strict": True, "schema": schema}}

        started = time.monotonic()
        response = self.client.chat.completions.create(**request, response_format=strict)  # type: ignore[call-overload]
        latency_seconds = time.monotonic() - started
        with self._count_lock:
            self.gateway_calls += 1
            self.tokens += response.usage.total_tokens if response.usage else 0
        choice = response.choices[0]
        record = {"served_model": response.model, "finish_reason": choice.finish_reason,
                  "latency_seconds": latency_seconds,
                  "usage": response.usage.model_dump(exclude_none=True) if response.usage else None,
                  "format": strict["type"], "raw": choice.message.content}
        answer = None
        if choice.finish_reason == "stop":
            answer = parse_json_object(choice.message.content or "")
        partial = cached.with_name(f"{key}.{threading.get_ident()}.part")
        partial.write_text(json.dumps({"request": request, **record, "answer": answer}, ensure_ascii=False))
        partial.replace(cached)
        if answer is None:
            raise ApertusAnswerError("No JSON object in gateway answer")
        return checked_answer(answer, schema)


def parse_json_object(content: str) -> dict | None:
    """The JSON object in an answer, after any leaked reasoning and code fences."""
    parts = REASONING_END.split(content)
    text = parts[-1]
    start, end = text.find("{"), text.rfind("}")
    if start == -1 or end < start:
        return None
    try:
        parsed = json.loads(text[start:end + 1])
    except json.JSONDecodeError:
        return None
    return parsed if isinstance(parsed, dict) else None


def object_schema(properties: dict) -> dict:
    """A strict JSON schema for an object with exactly these properties, all required."""
    return {"type": "object", "properties": properties, "required": list(properties), "additionalProperties": False}


def neutralize_markers(document: str) -> str:
    """Untrusted text must not contain the tokens the server reads as the end of reasoning."""
    for marker in REASONING_MARKERS:
        document = document.replace(marker, marker.replace("<", "‹").replace(">", "›"))
    return document

def checked_answer(value, schema):
    """Verify the strict object, array and nullable-string shapes used in our requests."""
    kind = schema["type"]
    if kind == "object" and isinstance(value, dict) and value.keys() == schema["properties"].keys():
        for key, child in schema["properties"].items():
            checked_answer(value[key], child)
    elif kind == "array" and isinstance(value, list):
        for item in value:
            checked_answer(item, schema["items"])
    elif kind == ["string", "null"] and (value is None or isinstance(value, str)):
        pass
    else:
        raise ApertusAnswerError("Gateway answer does not match the requested schema")
    return value
