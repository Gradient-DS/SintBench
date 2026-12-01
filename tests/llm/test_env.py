import os
import subprocess

import pytest

from sintbench.llm import env
from sintbench.llm.env import load_env_file, load_secrets, parse_env_file, resolve_secret


def test_parse_env_file():
    text = '# comment\n\nexport A=1\nB = \'two\'\nC="op://vault/item/field"\nnot a setting\nD=a=b\nE="\n'
    assert parse_env_file(text) == {"A": "1", "B": "two", "C": "op://vault/item/field", "D": "a=b", "E": '"'}


def fake_op(returncode: int, stdout: str = "", stderr: str = ""):
    calls = []

    def run(args, **kwargs):
        calls.append(args)
        return subprocess.CompletedProcess(args, returncode, stdout=stdout, stderr=stderr)

    return run, calls


def test_resolve_secret_leaves_plain_values_alone(monkeypatch):
    run, calls = fake_op(0)
    monkeypatch.setattr(env.subprocess, "run", run)
    assert resolve_secret("http://localhost:4000/v1") == "http://localhost:4000/v1"
    assert not calls


def test_resolve_secret_reads_1password_reference(monkeypatch):
    run, calls = fake_op(0, stdout="sk-secret")
    monkeypatch.setattr(env.subprocess, "run", run)
    assert resolve_secret("op://vault/item/key") == "sk-secret"
    assert calls == [["op", "read", "--no-newline", "op://vault/item/key"]]


def test_resolve_secret_raises_when_op_fails(monkeypatch):
    run, _ = fake_op(1, stderr="[ERROR] not signed in\n")
    monkeypatch.setattr(env.subprocess, "run", run)
    with pytest.raises(RuntimeError, match="could not read a secret reference: \\[ERROR\\] not signed in"):
        resolve_secret("op://vault/item/key")


def test_load_env_file_keeps_existing_variables_unless_override(monkeypatch, tmp_path):
    path = tmp_path / "secrets.env"
    path.write_text("SINTBENCH_TEST_A=from-file\nSINTBENCH_TEST_B=op://vault/item/b\n", encoding="utf-8")
    run, _ = fake_op(0, stdout="resolved")
    monkeypatch.setattr(env.subprocess, "run", run)
    monkeypatch.setenv("SINTBENCH_TEST_A", "already-set")
    monkeypatch.delenv("SINTBENCH_TEST_B", raising=False)

    assert load_env_file(path) == ["SINTBENCH_TEST_B"]
    assert os.environ["SINTBENCH_TEST_A"] == "already-set"
    assert os.environ["SINTBENCH_TEST_B"] == "resolved"

    assert load_env_file(path, override=True) == ["SINTBENCH_TEST_A", "SINTBENCH_TEST_B"]
    assert os.environ["SINTBENCH_TEST_A"] == "from-file"


def test_load_env_file_missing_file_raises(tmp_path):
    with pytest.raises(FileNotFoundError):
        load_env_file(tmp_path / "missing.env")


def test_load_secrets_without_a_file_uses_the_environment(tmp_path):
    assert load_secrets(tmp_path / "secrets.env") == []


def test_load_secrets_loads_the_file(tmp_path, monkeypatch):
    monkeypatch.delenv("SINTBENCH_TEST_KEY", raising=False)
    path = tmp_path / "secrets.env"
    path.write_text("SINTBENCH_TEST_KEY=plain-value\n", encoding="utf-8")
    assert load_secrets(path) == ["SINTBENCH_TEST_KEY"]
    assert os.environ["SINTBENCH_TEST_KEY"] == "plain-value"
