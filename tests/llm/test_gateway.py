import json
import logging
import time

import pytest
from openai import OpenAI

from sintbench.llm import gateway, map_concurrently
from sintbench.llm.gateway import Completion, cache_key, complete, list_models, model_info


@pytest.fixture
def fresh_client():
    """`client()` is cached per process; clear it around tests that construct the real one."""
    gateway.client.cache_clear()
    yield
    gateway.client.cache_clear()


def test_client_needs_a_key(monkeypatch, fresh_client):
    monkeypatch.delenv("LITELLM_KEY", raising=False)
    with pytest.raises(RuntimeError, match="LITELLM_KEY is not set"):
        gateway.client()


def test_client_uses_key_and_base_url(monkeypatch, fresh_client):
    monkeypatch.setenv("LITELLM_KEY", "sk-test")
    monkeypatch.setenv("LITELLM_BASE_URL", "http://gateway.test/v1")
    client = gateway.client()
    assert isinstance(client, OpenAI)
    assert str(client.base_url) == "http://gateway.test/v1/"
    assert client.api_key == "sk-test"
    assert gateway.client() is client


def test_client_defaults_to_local_port_forward(monkeypatch, fresh_client):
    monkeypatch.setenv("LITELLM_KEY", "sk-test")
    monkeypatch.delenv("LITELLM_BASE_URL", raising=False)
    assert str(gateway.client().base_url) == gateway.DEFAULT_BASE_URL + "/"


def test_list_models_is_sorted(fake_gateway):
    fake_gateway.model_ids = ["zai-org/GLM-5.3", "claude-sonnet-4-6"]
    assert list_models() == ["claude-sonnet-4-6", "zai-org/GLM-5.3"]


def test_model_info_returns_data(fake_gateway):
    fake_gateway.info = [{"model_name": "m"}]
    assert model_info() == [{"model_name": "m"}]


def test_complete_returns_stripped_text_and_usage(fake_gateway):
    fake_gateway.answer("  Een gedicht  ", usage=(10, 20))
    completion = complete("m", "sys", "user")
    assert (completion.text, completion.prompt_tokens, completion.completion_tokens) == ("Een gedicht", 10, 20)
    assert completion.finish_reason == "stop" and not completion.cached
    request = fake_gateway.requests[0]
    assert request["messages"] == [{"role": "system", "content": "sys"}, {"role": "user", "content": "user"}]
    assert request["extra_body"] == {"disable_fallbacks": True}
    assert "max_tokens" not in request


def test_complete_passes_max_tokens(fake_gateway):
    fake_gateway.answer("ok")
    complete("m", "sys", "user", max_tokens=100)
    assert fake_gateway.requests[0]["max_tokens"] == 100


def test_complete_without_usage(fake_gateway):
    fake_gateway.answer("ok", usage=None)
    completion = complete("m", "sys", "user")
    assert completion.prompt_tokens is None and completion.completion_tokens is None


def test_complete_logs_and_reraises_errors(fake_gateway, caplog):
    fake_gateway.fail(ConnectionError("gateway down"))
    with pytest.raises(ConnectionError), caplog.at_level(logging.ERROR):
        complete("m", "sys", "user")
    assert "m: failed after" in caplog.text and "gateway down" in caplog.text


def test_complete_warns_about_empty_answer_and_does_not_cache_it(fake_gateway, caplog, tmp_path):
    fake_gateway.answer(None, finish_reason="content_filter")
    with caplog.at_level(logging.WARNING):
        completion = complete("m", "sys", "user", cache_dir=tmp_path)
    assert completion.text == ""
    assert "empty answer (finish reason content_filter)" in caplog.text
    assert not list(tmp_path.iterdir())


def test_complete_warns_about_cut_off_answer(fake_gateway, caplog):
    fake_gateway.answer("half a po", finish_reason="length")
    with caplog.at_level(logging.WARNING):
        completion = complete("m", "sys", "user", max_tokens=5)
    assert completion.finish_reason == "length"
    assert "cut off at max_tokens=5" in caplog.text


def test_complete_uses_disk_cache(fake_gateway, tmp_path):
    for _ in range(3):
        fake_gateway.answer(" gedicht ")

    first = complete("m", "sys", "user", cache_dir=tmp_path)
    second = complete("m", "sys", "user", cache_dir=tmp_path)
    other_prompt = complete("m", "sys", "other user", cache_dir=tmp_path)
    refreshed = complete("m", "sys", "user", cache_dir=tmp_path, refresh=True)

    assert (first.text, first.cached) == ("gedicht", False)
    assert (second.text, second.cached, second.completion_tokens) == ("gedicht", True, 2)
    assert not other_prompt.cached and not refreshed.cached
    assert len(fake_gateway.requests) == 3


def test_cached_file_round_trips(fake_gateway, tmp_path):
    fake_gateway.answer("gedicht")
    original = complete("m", "sys", "user", cache_dir=tmp_path)
    [path] = tmp_path.iterdir()
    assert path.name == f"{cache_key('m', 'sys', 'user')}.json"
    stored = json.loads(path.read_text(encoding="utf-8"))
    assert Completion(**stored) == original


def test_cache_key_depends_on_every_input():
    base = cache_key("m", "sys", "user")
    assert base == cache_key("m", "sys", "user", None)
    assert len({base, cache_key("x", "sys", "user"), cache_key("m", "x", "user"), cache_key("m", "sys", "x")}) == 4
    assert cache_key("m", "sys", "user", 100) != base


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


def test_map_concurrently_with_no_items():
    assert map_concurrently(lambda x: x, []) == []
