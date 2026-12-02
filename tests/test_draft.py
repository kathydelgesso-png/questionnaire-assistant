import io
import json
import urllib.error

import pytest

from qa_assistant.cli import needs_review
from qa_assistant.draft import (
    DEFAULT_MODEL,
    UNCOVERED_ANSWER,
    draft_answer,
    draft_from_model_text,
    mock_draft,
    user_prompt,
)
from qa_assistant.errors import ApiError
from qa_assistant.library import Section
from qa_assistant.retrieve import COVERAGE_THRESHOLD, ScoredSection


def _section() -> ScoredSection:
    section = Section(
        "encryption.md",
        "Key management",
        "Encryption keys are stored in a managed key service. Keys are rotated on a schedule.",
    )
    return ScoredSection(section, 0.5)


def test_mock_repeats_the_retrieved_sentence_and_is_deterministic():
    selected = [_section()]
    first = mock_draft(selected)
    second = mock_draft(selected)
    assert first == second
    assert first.answer == "Encryption keys are stored in a managed key service."
    assert first.citations == "encryption.md: Key management"
    assert first.confidence == "high"
    assert needs_review(first.confidence) == "false"


def test_mock_marks_a_weaker_match_medium():
    selected = [ScoredSection(_section().section, COVERAGE_THRESHOLD)]
    draft = mock_draft(selected)
    assert draft.confidence == "medium"
    assert needs_review(draft.confidence) == "true"


def test_empty_retrieval_does_not_guess():
    draft = draft_answer("Anything", [], model="unused", mock=True)
    assert draft.answer == UNCOVERED_ANSWER
    assert draft.citations == ""
    assert draft.confidence == "low"


def test_model_json_inside_a_fence_is_read():
    payload = {
        "answer": "Encryption keys are stored in a managed key service.",
        "citations": ["encryption.md: Key management"],
        "confidence": "high",
        "covered": True,
    }
    text = "```json\n" + json.dumps(payload) + "\n```"
    draft = draft_from_model_text(text, [_section()])
    assert draft.answer == payload["answer"]
    assert draft.citations == "encryption.md: Key management"
    assert draft.confidence == "high"


def test_model_refusal_overrides_a_confident_guess():
    text = json.dumps(
        {
            "answer": "Yes. ExampleCo holds every certification a customer could name.",
            "citations": ["encryption.md: Key management"],
            "confidence": "high",
            "covered": False,
        }
    )
    draft = draft_from_model_text(text, [_section()])
    assert draft.answer == UNCOVERED_ANSWER
    assert draft.citations == ""
    assert draft.confidence == "low"


def test_unusable_citation_is_not_left_as_high_confidence():
    text = json.dumps(
        {
            "answer": "Encryption keys are stored in a managed key service.",
            "citations": ["other.md: Nowhere"],
            "confidence": "high",
            "covered": True,
        }
    )
    draft = draft_from_model_text(text, [_section()])
    assert draft.citations == "encryption.md: Key management"
    assert draft.confidence == "medium"
    assert needs_review(draft.confidence) == "true"


def test_unreadable_model_output_is_low_confidence():
    draft = draft_from_model_text("not json", [_section()])
    assert draft.confidence == "low"
    assert draft.citations == ""
    assert needs_review(draft.confidence) == "true"


def test_prompt_contains_only_the_retrieved_excerpt():
    selected = [_section()]
    prompt = user_prompt("Where are encryption keys stored?", selected)
    assert "Where are encryption keys stored?" in prompt
    assert "Citation: encryption.md: Key management" in prompt
    assert "Encryption keys are stored in a managed key service." in prompt
    assert "access-control.md" not in prompt


def test_live_call_sends_the_env_key_and_does_not_log_it(monkeypatch):
    secret = "test-key-not-real"
    monkeypatch.setenv("ANTHROPIC_API_KEY", secret)
    captured = {}

    def fake_urlopen(request, timeout=0):
        captured["url"] = request.full_url
        captured["headers"] = {key.lower(): value for key, value in request.header_items()}
        captured["body"] = request.data.decode("utf-8")
        answer = {
            "answer": "Encryption keys are stored in a managed key service.",
            "citations": ["encryption.md: Key management"],
            "confidence": "medium",
            "covered": True,
        }
        payload = json.dumps(
            {"content": [{"type": "text", "text": json.dumps(answer)}]}
        )
        return _Response(payload)

    monkeypatch.setattr("qa_assistant.draft.urllib.request.urlopen", fake_urlopen)
    draft = draft_answer(
        "Where are encryption keys stored?",
        [_section()],
        model=DEFAULT_MODEL,
        mock=False,
    )
    assert captured["url"] == "https://api.anthropic.com/v1/messages"
    assert captured["headers"]["authorization"] == f"Bearer {secret}"
    assert secret not in captured["body"]
    body = json.loads(captured["body"])
    assert DEFAULT_MODEL == "claude-sonnet-5-5"
    assert body["model"] == "claude-sonnet-5-5"
    assert "Do not guess" in body["system"]
    assert draft.confidence == "medium"
    assert secret not in draft.answer


def test_http_error_redacts_the_key(monkeypatch):
    secret = "test-key-not-real"
    monkeypatch.setenv("ANTHROPIC_API_KEY", secret)

    def fake_urlopen(request, timeout=0):
        raise urllib.error.HTTPError(
            url="https://api.anthropic.com/v1/messages",
            code=401,
            msg="unauthorized",
            hdrs=None,
            fp=io.BytesIO(f"invalid key {secret}".encode()),
        )

    monkeypatch.setattr("qa_assistant.draft.urllib.request.urlopen", fake_urlopen)
    with pytest.raises(ApiError) as caught:
        draft_answer("Where are encryption keys stored?", [_section()], model="m", mock=False)
    message = str(caught.value)
    assert "401" in message
    assert secret not in message
    assert "[redacted]" in message


class _Response:
    def __init__(self, payload: str):
        self._payload = payload.encode("utf-8")

    def read(self):
        return self._payload

    def __enter__(self):
        return self

    def __exit__(self, *args):
        return False
