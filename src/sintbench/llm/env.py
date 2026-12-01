"""Load settings such as API keys from an env file (`secrets.env`), so scripts and notebooks need no wrapper.

Values that are 1Password secret references (`op://vault/item/field`) are resolved with the 1Password CLI, so the
file itself never has to contain a key. Plain values are used as they are.
"""

from __future__ import annotations

import logging
import os
import subprocess
from pathlib import Path

from sintbench.paths import SECRETS_PATH

log = logging.getLogger(__name__)

SECRET_REFERENCE_PREFIX = "op://"


def parse_env_file(text: str) -> dict[str, str]:
    """`KEY=value` lines; blank lines, comments and a leading `export` are allowed, surrounding quotes are removed."""
    values = {}
    for raw in text.splitlines():
        line = raw.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, value = line.removeprefix("export ").split("=", 1)
        value = value.strip()
        if len(value) >= 2 and value[0] == value[-1] and value[0] in "\"'":
            value = value[1:-1]
        values[key.strip()] = value
    return values


def resolve_secret(value: str) -> str:
    """The secret an `op://` reference points to, read with the 1Password CLI; any other value as it is."""
    if not value.startswith(SECRET_REFERENCE_PREFIX):
        return value
    result = subprocess.run(["op", "read", "--no-newline", value], capture_output=True, text=True, check=False)
    if result.returncode != 0:
        raise RuntimeError(f"1Password CLI could not read a secret reference: {result.stderr.strip()}")
    return result.stdout


def load_env_file(path: Path, override: bool = False) -> list[str]:
    """Set the variables from `path` in `os.environ` and return their names (never their values).

    Variables that are already set are kept unless `override` is true, so `op run` or a shell export wins.
    """
    loaded = []
    for key, value in parse_env_file(path.read_text(encoding="utf-8")).items():
        if key in os.environ and not override:
            continue
        os.environ[key] = resolve_secret(value)
        loaded.append(key)
    log.info("loaded %s from %s", ", ".join(loaded) or "nothing new", path.name)
    return loaded


def load_secrets(path: Path = SECRETS_PATH) -> list[str]:
    """`load_env_file` for the repository's `secrets.env`, if there is one; keys can also come from the environment."""
    if not path.exists():
        log.debug("no %s; using the environment as it is", path.name)
        return []
    return load_env_file(path)
