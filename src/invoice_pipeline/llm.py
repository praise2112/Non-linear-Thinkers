"""Ask Apertus for a JSON answer through the OpenAI-compatible gateway, with a disk cache."""

import hashlib
import json
import os
import re
import threading
from pathlib import Path

from openai import OpenAI

REASONING_END = re.compile(r"<\|inner_suffix\|>|</think>")
REASONING_MARKERS = ("<|inner_prefix|>", "<|inner_suffix|>", "<think>", "</think>", "</thought>", "<channel|>")
IDENTITY = "You are Apertus, developed by the Swiss AI Initiative in Switzerland.\n"


class ApertusAnswerError(Exception):
    """Apertus returned no parsable JSON object, with the strict schema nor without it."""


class ApertusClient:
    """One gateway connection; every answer is cached on disk by a hash of its request."""

    def __init__(self, model: str, cache_dir: Path):
        self.model = model
        self.cache_dir = cache_dir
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
            "max_tokens": max_tokens,
        }
        key = hashlib.sha256(json.dumps([request, schema], sort_keys=True).encode()).hexdigest()
        cached = self.cache_dir / f"{key}.json"
        if cached.exists():
            record = json.loads(cached.read_text())
            if record["answer"] is None:
                raise ApertusAnswerError(f"no JSON object in the cached answer: {record}")
            return record["answer"]

        strict = {"type": "json_schema", "json_schema": {"name": "answer", "strict": True, "schema": schema}}
        answer, record = None, {}
        formats: list[dict] = [strict, {"type": "json_object"}]
        for response_format in formats:
            response = self.client.chat.completions.create(**request, response_format=response_format)  # type: ignore[call-overload]
            with self._count_lock:
                self.gateway_calls += 1
                self.tokens += response.usage.total_tokens if response.usage else 0
            choice = response.choices[0]
            record = {"served_model": response.model, "finish_reason": choice.finish_reason,
                      "format": response_format["type"], "raw": choice.message.content}
            if choice.finish_reason == "stop":
                answer = parse_json_object(choice.message.content or "")
            if answer is not None:
                break
        partial = cached.with_name(f"{key}.{threading.get_ident()}.part")
        partial.write_text(json.dumps({"request": request, **record, "answer": answer}, ensure_ascii=False))
        partial.replace(cached)
        if answer is None:
            raise ApertusAnswerError(f"no JSON object in the answer: {record}")
        return answer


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


def lines_prompt(lines) -> str:
    """Invoice lines as the user message of a re-ask: neutralized, capped at 2000 characters."""
    return "<lines>\n" + neutralize_markers("\n".join(lines))[:2000] + "\n</lines>"


def neutralize_markers(document: str) -> str:
    """Untrusted text must not contain the tokens the server reads as the end of reasoning."""
    for marker in REASONING_MARKERS:
        document = document.replace(marker, marker.replace("<", "‹").replace(">", "›"))
    return document
