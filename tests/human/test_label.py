import json

import pytest

from sintbench.human import label as label_module
from sintbench.human.label import LabelError, label_poem, parse_label


def answer(**kw) -> str:
    raw = {"surprise_poem": True, "clean": True, "recipient": "Dorine", "relation": "zus", "roast_level": 2} | kw
    return "Sure:\n" + json.dumps(raw)


def test_parse_label() -> None:
    label = parse_label(answer(recipient=""), "m")
    assert label.surprise_poem and label.clean and label.roast_level == 2
    assert label.recipient is None and label.relation == "zus" and label.model == "m"


@pytest.mark.parametrize("text", ["no json here", answer(roast_level=5), '{"surprise_poem": true}'])
def test_parse_label_rejects_bad_answers(text) -> None:
    with pytest.raises(LabelError):
        parse_label(text, "m")


def test_label_poem_calls_gateway_with_cache(fake_gateway, tmp_path, monkeypatch) -> None:
    monkeypatch.setattr(label_module, "LABEL_CACHE_DIR", tmp_path)
    fake_gateway.answer(answer(roast_level=0))
    assert label_poem("Sint zat te denken").roast_level == 0
    assert label_poem("Sint zat te denken").roast_level == 0  # second call from the cache
    assert len(fake_gateway.requests) == 1
    assert "Sint zat te denken" in fake_gateway.requests[0]["messages"][1]["content"]


def test_load_label_file(tmp_path) -> None:
    from sintbench.human.label import load_label_file

    path = tmp_path / "labels.jsonl"
    path.write_text(json.dumps({"id": "a-1"} | json.loads(answer().split("\n", 1)[1])) + "\n\n")
    labels = load_label_file(path, "claude-opus-5-5")
    assert labels["a-1"].recipient == "Dorine" and labels["a-1"].model == "claude-opus-5-5"

    path.write_text('{"surprise_poem": true}\n')
    with pytest.raises(LabelError, match="labels.jsonl:1"):
        load_label_file(path, "x")
