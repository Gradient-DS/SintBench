from types import SimpleNamespace

from sintbench import llm
from sintbench.env import parse_env_file


def test_parse_env_file():
    text = "# comment\n\nexport A=1\nB = 'two'\nC=\"op://vault/item/field\"\nnot a setting\n"
    assert parse_env_file(text) == {"A": "1", "B": "two", "C": "op://vault/item/field"}


def test_complete_uses_disk_cache(monkeypatch, tmp_path):
    calls = []

    def create(**kwargs):
        calls.append(kwargs["model"])
        return SimpleNamespace(
            choices=[SimpleNamespace(message=SimpleNamespace(content=" gedicht "), finish_reason="stop")],
            usage=SimpleNamespace(prompt_tokens=3, completion_tokens=2),
        )

    fake_client = SimpleNamespace(chat=SimpleNamespace(completions=SimpleNamespace(create=create)))
    monkeypatch.setattr(llm, "client", lambda: fake_client)

    first = llm.complete("m", "sys", "user", cache_dir=tmp_path)
    second = llm.complete("m", "sys", "user", cache_dir=tmp_path)
    other_prompt = llm.complete("m", "sys", "other user", cache_dir=tmp_path)
    refreshed = llm.complete("m", "sys", "user", cache_dir=tmp_path, refresh=True)

    assert (first.text, first.cached) == ("gedicht", False)
    assert (second.text, second.cached, second.completion_tokens) == ("gedicht", True, 2)
    assert not other_prompt.cached and not refreshed.cached
    assert len(calls) == 3
