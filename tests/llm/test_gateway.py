import json
import logging
import time

import pytest
from support import FakeGateway

from sintbench.llm import gateway, map_concurrently
from sintbench.llm.gateway import Completion, cache_key, complete, list_models, message_text, model_info
from sintbench.llm.providers import routes


@pytest.fixture
def only_keys(monkeypatch):
    """Set exactly the given key variables, so tests don't depend on the developer's environment."""

    def set_keys(*names):
        for provider in routes():
            monkeypatch.delenv(provider.key_env, raising=False)
        for name in names:
            monkeypatch.setenv(name, "sk-test")

    return set_keys


def test_list_models_is_sorted(fake_gateway, only_keys):
    only_keys("LITELLM_KEY")
    fake_gateway.model_ids = ["zai-org/GLM-5.3", "claude-sonnet-4-6"]
    assert list_models() == ["claude-sonnet-4-6", "zai-org/GLM-5.3"]


def test_list_models_prefixes_direct_providers(monkeypatch, only_keys):
    only_keys("LITELLM_KEY", "ANTHROPIC_API_KEY")
    fakes = {"gateway": FakeGateway(model_ids=["gemini-2.5-pro"]), "anthropic": FakeGateway(model_ids=["claude-x"])}
    monkeypatch.setattr(gateway, "client", lambda provider="gateway": fakes[provider])
    assert list_models() == ["anthropic:claude-x", "gemini-2.5-pro"]


def test_list_models_skips_an_unreachable_route(monkeypatch, only_keys, caplog):
    only_keys("LITELLM_KEY", "OPENAI_API_KEY")

    def fake_client(provider="gateway"):
        if provider == "gateway":
            raise ConnectionError("no port-forward")
        return FakeGateway(model_ids=["gpt-x"])

    monkeypatch.setattr(gateway, "client", fake_client)
    with caplog.at_level(logging.ERROR):
        assert list_models() == ["openai:gpt-x"]
    assert "gateway: could not list models: no port-forward" in caplog.text


def test_list_models_needs_some_key(only_keys):
    only_keys()
    with pytest.raises(RuntimeError, match="no API key is set"):
        list_models()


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


def test_complete_calls_a_provider_directly(monkeypatch, tmp_path):
    fake = FakeGateway()
    used = []
    monkeypatch.setattr(gateway, "client", lambda provider="gateway": used.append(provider) or fake)
    fake.answer("ok")
    completion = complete("openai:gpt-x", "sys", "user", max_tokens=100, cache_dir=tmp_path)
    request = fake.requests[0]
    assert used == ["openai"]
    assert request["model"] == "gpt-x"
    assert request["max_completion_tokens"] == 100 and "max_tokens" not in request
    assert "extra_body" not in request  # LiteLLM's options mean nothing to a provider
    assert completion.model == "openai:gpt-x"
    assert [p.name for p in tmp_path.iterdir()] == [f"{cache_key('openai:gpt-x', 'sys', 'user', 100)}.json"]


THINKING = {"type": "thinking", "thinking": [{"type": "text", "text": "hmm"}]}


@pytest.mark.parametrize(
    ("content", "text"),
    [
        ("  Mond ", "Mond"),
        (None, ""),
        ([THINKING, {"type": "text", "text": " Mond"}], "Mond"),
        ([THINKING], ""),
    ],
)
def test_message_text(content, text):
    assert message_text(content) == text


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


def test_a_route_that_keeps_refusing_connections_is_given_up_on(fake_gateway, monkeypatch):
    import httpx
    from openai import APIConnectionError

    monkeypatch.setattr(gateway, "_connection_errors", {})
    monkeypatch.setattr(gateway, "ROUTE_DOWN_AFTER", 2)
    for _ in range(2):
        fake_gateway.fail(APIConnectionError(request=httpx.Request("POST", "http://localhost")))
        with pytest.raises(APIConnectionError):
            gateway.complete("some-model", "s", "u")

    with pytest.raises(gateway.RouteDownError, match="unreachable"):
        gateway.complete("some-model", "s", "u")
    assert len(fake_gateway.requests) == 2  # the third call never reached the route


def test_a_successful_call_clears_earlier_connection_errors(fake_gateway, monkeypatch):
    import httpx
    from openai import APIConnectionError

    monkeypatch.setattr(gateway, "_connection_errors", {})
    monkeypatch.setattr(gateway, "ROUTE_DOWN_AFTER", 2)
    fake_gateway.fail(APIConnectionError(request=httpx.Request("POST", "http://localhost")))
    with pytest.raises(APIConnectionError):
        gateway.complete("some-model", "s", "u")
    fake_gateway.answer("gedicht")
    assert gateway.complete("some-model", "s", "u").text == "gedicht"
    assert gateway._connection_errors == {"gateway": 0}
