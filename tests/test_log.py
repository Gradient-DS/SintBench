import logging

import pytest

from sintbench.log import NOISY_LOGGERS, setup_logging


@pytest.mark.usefixtures("restore_logging")
def test_setup_logging_writes_to_file_at_given_level(tmp_path):
    log_file = tmp_path / "logs" / "run.log"
    setup_logging(level="debug", log_file=log_file)
    logging.getLogger("sintbench.test").debug("hello from the test")
    for handler in logging.getLogger().handlers:
        handler.flush()
    assert logging.getLogger().level == logging.DEBUG
    assert "DEBUG   sintbench.test: hello from the test" in log_file.read_text(encoding="utf-8")


@pytest.mark.usefixtures("restore_logging")
def test_setup_logging_reads_level_from_environment(monkeypatch):
    monkeypatch.setenv("SINTBENCH_LOG_LEVEL", "error")
    setup_logging()
    assert logging.getLogger().level == logging.ERROR


@pytest.mark.usefixtures("restore_logging")
def test_setup_logging_defaults_to_info_and_quiets_noisy_loggers(monkeypatch):
    monkeypatch.delenv("SINTBENCH_LOG_LEVEL", raising=False)
    setup_logging()
    assert logging.getLogger().level == logging.INFO
    assert all(logging.getLogger(name).level == logging.WARNING for name in NOISY_LOGGERS)


@pytest.mark.usefixtures("restore_logging")
def test_setup_logging_rejects_unknown_level():
    with pytest.raises(ValueError):
        setup_logging(level="chatty")
