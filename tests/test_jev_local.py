import json
from types import SimpleNamespace

import pytest
from jev_sentiment.client import JevClassifier, parse_decision

from services.jev_local import DecisionError, decide


class FakeOllama:
    def __init__(self, *contents: str) -> None:
        self.contents = list(contents)
        self.calls: list[dict] = []

    def chat(self, **kwargs):
        self.calls.append(kwargs)
        content = self.contents[min(len(self.calls), len(self.contents)) - 1]
        return SimpleNamespace(message=SimpleNamespace(content=content), prompt_eval_count=42)


def jev_request(model: str = "local/jev-ollama-test") -> dict:
    return JevClassifier(api_key="x", model=model).request_body("Das ist leider kaputt.")


def test_answer_passes_group_parser_with_cost_zero():
    backend = FakeOllama(json.dumps({"positive": 0.1, "neutral": 0.3, "negative": 0.7}))
    payload = decide(backend, "qwen", jev_request())

    decision = parse_decision(payload)

    assert decision.model_version == "local/jev-ollama-test"
    assert decision.choice == "negative"
    assert decision.positive + decision.neutral + decision.negative == pytest.approx(1, abs=1e-3)
    assert decision.cost == 0
    assert payload["usage"] == {"cost": 0.0, "input_tokens": 42}
    sent = backend.calls[0]
    assert sent["model"] == "qwen"
    assert set(sent["format"]["required"]) == {"positive", "neutral", "negative"}
    assert "kaputt" in sent["messages"][1]["content"]


@pytest.mark.parametrize(
    ("content", "status"),
    [("kein json", 502), (json.dumps({"positive": 0, "neutral": 0, "negative": 0}), 502),
     (json.dumps({"positive": "hoch", "neutral": 0.5, "negative": 0.5}), 502)],
)
def test_invalid_model_output_is_rejected(content, status):
    with pytest.raises(DecisionError) as exc:
        decide(FakeOllama(content), "qwen", jev_request())
    assert exc.value.status == status


def test_only_choice_questions_are_supported():
    body = jev_request() | {"questions": {"x": {"type": "noul"}}}
    with pytest.raises(DecisionError) as exc:
        decide(FakeOllama("{}"), "qwen", body)
    assert exc.value.status == 400


def test_invalid_first_answer_gets_one_correction_attempt():
    zeros = json.dumps({"positive": 0, "neutral": 0, "negative": 0})
    backend = FakeOllama(zeros, json.dumps({"positive": 0.8, "neutral": 0.2, "negative": 0}))

    payload = decide(backend, "qwen", jev_request())

    assert parse_decision(payload).choice == "positive"
    assert len(backend.calls) == 2
    assert backend.calls[1]["messages"][-2]["content"] == zeros
