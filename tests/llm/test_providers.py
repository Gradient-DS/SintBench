import pytest
from openai import OpenAI

from sintbench.llm import providers
from sintbench.llm.providers import GATEWAY, PROVIDERS, client, has_key, route, routes


@pytest.fixture
def fresh_client():
    """`client()` is cached per process; clear it around tests that construct the real one."""
    client.cache_clear()
    yield
    client.cache_clear()


@pytest.mark.parametrize(
    ("model", "provider", "name"),
    [
        ("anthropic:claude-opus-5-5", "anthropic", "claude-opus-5-5"),
        ("openai:gpt-6.2-astra", "openai", "gpt-6.2-astra"),
        ("gemini-2.5-pro", "gateway", "gemini-2.5-pro"),
        ("openai/gpt-oss-120b", "gateway", "openai/gpt-oss-120b"),  # a slash is part of a gateway name
        ("unknown:model", "gateway", "unknown:model"),  # only known prefixes route away from the gateway
    ],
)
def test_route(model, provider, name):
    spec, routed_name = route(model)
    assert (spec.name, routed_name) == (provider, name)


def test_routes_start_with_the_gateway():
    assert routes()[0] is GATEWAY
    assert routes()[1:] == list(PROVIDERS.values())


def test_has_key(monkeypatch):
    monkeypatch.setenv("ANTHROPIC_API_KEY", "sk-test")
    monkeypatch.delenv("OPENAI_API_KEY", raising=False)
    assert has_key(PROVIDERS["anthropic"]) and not has_key(PROVIDERS["openai"])


def test_client_needs_a_key(monkeypatch, fresh_client):
    monkeypatch.delenv("LITELLM_KEY", raising=False)
    with pytest.raises(RuntimeError, match="LITELLM_KEY is not set; it is needed for gateway models"):
        client("gateway")


def test_client_uses_key_and_base_url(monkeypatch, fresh_client):
    monkeypatch.setenv("LITELLM_KEY", "sk-test")
    monkeypatch.setenv("LITELLM_BASE_URL", "http://gateway.test/v1")
    gateway_client = client("gateway")
    assert isinstance(gateway_client, OpenAI)
    assert str(gateway_client.base_url) == "http://gateway.test/v1/"
    assert gateway_client.api_key == "sk-test"
    assert client("gateway") is gateway_client


def test_client_defaults_to_local_port_forward(monkeypatch, fresh_client):
    monkeypatch.setenv("LITELLM_KEY", "sk-test")
    monkeypatch.delenv("LITELLM_BASE_URL", raising=False)
    assert str(client("gateway").base_url) == GATEWAY.base_url + "/"


def test_direct_client_uses_provider_key_url_and_headers(monkeypatch, fresh_client):
    monkeypatch.setenv("ANTHROPIC_API_KEY", "sk-ant-test")
    anthropic = client("anthropic")
    assert str(anthropic.base_url) == "https://api.anthropic.com/v1/"
    assert anthropic.api_key == "sk-ant-test"
    assert anthropic.default_headers["anthropic-version"] == "2023-06-01"
    assert client("anthropic") is anthropic  # one client per provider


def test_direct_client_needs_its_own_key(monkeypatch, fresh_client):
    monkeypatch.setenv("LITELLM_KEY", "sk-test")
    monkeypatch.delenv("OPENAI_API_KEY", raising=False)
    with pytest.raises(RuntimeError, match="OPENAI_API_KEY is not set; it is needed for openai models"):
        client("openai")


def test_unknown_provider_is_a_key_error(fresh_client):
    with pytest.raises(KeyError):
        providers.client("nope")
