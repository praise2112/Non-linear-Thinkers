from types import SimpleNamespace

from invoice_pipeline.llm import REPAIR, ApertusClient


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
