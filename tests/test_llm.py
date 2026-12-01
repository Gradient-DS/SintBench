import time
from types import SimpleNamespace

from sintbench.llm import gateway, map_concurrently
from sintbench.llm.env import parse_env_file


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
    monkeypatch.setattr(gateway, "client", lambda: fake_client)

    first = gateway.complete("m", "sys", "user", cache_dir=tmp_path)
    second = gateway.complete("m", "sys", "user", cache_dir=tmp_path)
    other_prompt = gateway.complete("m", "sys", "other user", cache_dir=tmp_path)
    refreshed = gateway.complete("m", "sys", "user", cache_dir=tmp_path, refresh=True)

    assert (first.text, first.cached) == ("gedicht", False)
    assert (second.text, second.cached, second.completion_tokens) == ("gedicht", True, 2)
    assert not other_prompt.cached and not refreshed.cached
    assert len(calls) == 3


def test_map_concurrently_keeps_order_runs_in_parallel_and_captures_errors():
    def work(i):
        time.sleep(0.2)
        if i == 3:
            raise ValueError("boom")
        return i * 2

    start = time.perf_counter()
    results = map_concurrently(work, range(10))
    assert time.perf_counter() - start < 1.0
    assert results[:3] == [0, 2, 4] and isinstance(results[3], ValueError)
