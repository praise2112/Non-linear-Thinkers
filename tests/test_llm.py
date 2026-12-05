from types import SimpleNamespace

import pytest

from invoice_pipeline.llm import REPAIR, ApertusClient, CacheMissError


def test_an_answer_without_json_is_asked_again_with_a_repair_note(tmp_path, monkeypatch):
    monkeypatch.setenv("LLM_BASE_URL", "http://127.0.0.1:9")
    monkeypatch.setenv("LLM_API_KEY", "unused")
    client = ApertusClient("apertus-v1-5-8b", tmp_path)
    users = []

    def create(messages, **_):
        users.append(messages[1]["content"])
        content = '{"total": "12\'764.-\\", "' if len(users) <= 2 else '{"total": "13\'797.88"}'
        return SimpleNamespace(model="apertus-v1-5-8b", usage=None,
                               choices=[SimpleNamespace(finish_reason="stop", message=SimpleNamespace(content=content))])

    client.client = SimpleNamespace(chat=SimpleNamespace(completions=SimpleNamespace(create=create)))
    assert client.json_answer("system", "invoice", {}, max_tokens=50) == {"total": "13'797.88"}
    assert users == ["invoice", "invoice", f"invoice\n\n{REPAIR}"]


def test_an_offline_client_refuses_a_request_without_a_saved_answer(tmp_path, monkeypatch):
    monkeypatch.setenv("LLM_BASE_URL", "http://127.0.0.1:9")
    monkeypatch.setenv("LLM_API_KEY", "unused")
    client = ApertusClient("apertus-v1-5-8b", tmp_path, offline=True)
    client.client = None
    with pytest.raises(CacheMissError):
        client.json_answer("system", "invoice", {}, max_tokens=50)
