import csv
import io
import json
import os
import subprocess
import sys
import urllib.error
from pathlib import Path

from qa_assistant.cli import main
from qa_assistant.library import COLUMNS

ROOT = Path(__file__).resolve().parents[1]
QUESTIONNAIRE = ROOT / "samples" / "questionnaire.csv"
POLICIES = ROOT / "policies"
UNCOVERED = {"GAP-1", "GAP-2"}


def _run(out: Path, extra: list[str], key: str | None = None) -> subprocess.CompletedProcess[str]:
    env = os.environ.copy()
    env.pop("ANTHROPIC_API_KEY", None)
    if key is not None:
        env["ANTHROPIC_API_KEY"] = key
    return subprocess.run(
        [
            sys.executable,
            "-m",
            "qa_assistant",
            "answer",
            "--questionnaire",
            str(QUESTIONNAIRE),
            "--policies",
            str(POLICIES),
            "--out",
            str(out),
            *extra,
        ],
        cwd=ROOT,
        env=env,
        capture_output=True,
        text=True,
        check=False,
    )


def _rows(path: Path) -> list[dict[str, str]]:
    with path.open(encoding="utf-8", newline="") as handle:
        reader = csv.DictReader(handle)
        assert reader.fieldnames == list(COLUMNS)
        return list(reader)


def test_mock_run_writes_the_csv_schema_and_flags_gaps(tmp_path):
    out = tmp_path / "nested" / "answers.csv"
    first = _run(out, ["--mock"])
    assert first.returncode == 0, first.stderr
    assert "Total questions: 13" in first.stdout
    assert "Need review: 2" in first.stdout
    assert "ANTHROPIC_API_KEY" not in first.stdout

    rows = _rows(out)
    assert [row["id"] for row in rows] == [
        "AC-1",
        "AC-2",
        "AC-3",
        "ENC-1",
        "ENC-2",
        "IR-1",
        "IR-2",
        "VEN-1",
        "VEN-2",
        "BKP-1",
        "BKP-2",
        "GAP-1",
        "GAP-2",
    ]
    review = 0
    for row in rows:
        assert row["confidence"] in {"high", "medium", "low"}
        expect_review = "false" if row["confidence"] == "high" else "true"
        assert row["needs_review"] == expect_review
        if row["needs_review"] == "true":
            review += 1
        if row["id"] in UNCOVERED:
            assert row["confidence"] == "low"
            assert row["needs_review"] == "true"
            assert row["citations"] == ""
            assert "does not cover" in row["answer"]
        else:
            assert row["confidence"] == "high"
            assert row["citations"]
            assert row["needs_review"] == "false"
    assert review == 2

    second = _run(out, ["--mock"])
    assert second.returncode == 0, second.stderr
    assert second.stdout == first.stdout
    assert _rows(out) == rows


def test_mock_citation_names_file_and_heading(tmp_path):
    out = tmp_path / "answers.csv"
    result = _run(out, ["--mock"])
    assert result.returncode == 0, result.stderr
    by_id = {row["id"]: row for row in _rows(out)}
    assert (
        by_id["AC-1"]["citations"]
        == "access-control.md: Multi-factor authentication"
    )
    assert "encryption.md: Data in transit" in by_id["ENC-1"]["citations"]
    assert "encryption.md: Data at rest" in by_id["ENC-1"]["citations"]
    assert by_id["IR-2"]["citations"] == "incident-response.md: Customer notification"
    assert "backup-and-recovery.md: Recovery testing" in by_id["BKP-2"]["citations"]


def test_missing_api_key_fails_without_mock(tmp_path):
    out = tmp_path / "answers.csv"
    result = _run(out, [])
    assert result.returncode == 2
    assert not out.exists()
    assert "ANTHROPIC_API_KEY" in result.stderr
    assert "--mock" in result.stderr
    assert result.stdout == ""


def test_blank_api_key_is_treated_as_missing(tmp_path, monkeypatch, capsys):
    monkeypatch.setenv("ANTHROPIC_API_KEY", "   ")
    out = tmp_path / "answers.csv"
    code = main(
        [
            "answer",
            "--questionnaire",
            str(QUESTIONNAIRE),
            "--policies",
            str(POLICIES),
            "--out",
            str(out),
        ]
    )
    assert code == 2
    assert not out.exists()
    assert "ANTHROPIC_API_KEY" in capsys.readouterr().err


def test_live_mode_skips_the_model_when_nothing_matches(tmp_path, monkeypatch, capsys):
    secret = "test-key-not-real"
    calls = {"count": 0}

    def fake_urlopen(request, timeout=0):
        calls["count"] += 1
        raw = request.data.decode("utf-8")
        body = json.loads(raw)
        assert secret not in raw
        assert body["model"] == "claude-sonnet-4-5"
        assert "Policy excerpts:" in body["messages"][0]["content"]
        answer = {
            "answer": "Drafted only from the excerpts.",
            "citations": ["access-control.md: Multi-factor authentication"],
            "confidence": "high",
            "covered": True,
        }
        payload = json.dumps(
            {"content": [{"type": "text", "text": json.dumps(answer)}]}
        )
        return _Response(payload)

    monkeypatch.setenv("ANTHROPIC_API_KEY", secret)
    monkeypatch.setattr("qa_assistant.draft.urllib.request.urlopen", fake_urlopen)
    out = tmp_path / "answers.csv"
    code = main(
        [
            "answer",
            "--questionnaire",
            str(QUESTIONNAIRE),
            "--policies",
            str(POLICIES),
            "--out",
            str(out),
            "--model",
            "claude-sonnet-4-5",
        ]
    )
    captured = capsys.readouterr()
    assert code == 0
    assert calls["count"] == 11
    assert secret not in captured.out
    assert secret not in captured.err
    rows = _rows(out)
    by_id = {row["id"]: row for row in rows}
    assert by_id["GAP-1"]["confidence"] == "low"
    assert by_id["GAP-1"]["needs_review"] == "true"
    assert by_id["GAP-2"]["needs_review"] == "true"
    assert "does not cover" in by_id["GAP-1"]["answer"]
    assert by_id["AC-1"]["answer"] == "Drafted only from the excerpts."
    assert by_id["AC-1"]["confidence"] == "high"
    assert by_id["AC-1"]["needs_review"] == "false"
    assert by_id["AC-1"]["citations"] == "access-control.md: Multi-factor authentication"
    assert secret not in out.read_text(encoding="utf-8")


def test_api_failure_does_not_write_output_or_the_key(tmp_path, monkeypatch, capsys):
    secret = "test-key-not-real"
    monkeypatch.setenv("ANTHROPIC_API_KEY", secret)

    def fake_urlopen(request, timeout=0):
        raise urllib.error.HTTPError(
            url="https://api.anthropic.com/v1/messages",
            code=401,
            msg="unauthorized",
            hdrs=None,
            fp=io.BytesIO(f"rejected {secret}".encode()),
        )

    monkeypatch.setattr("qa_assistant.draft.urllib.request.urlopen", fake_urlopen)
    out = tmp_path / "answers.csv"
    code = main(
        [
            "answer",
            "--questionnaire",
            str(QUESTIONNAIRE),
            "--policies",
            str(POLICIES),
            "--out",
            str(out),
        ]
    )
    err = capsys.readouterr().err
    assert code == 1
    assert not out.exists()
    assert "401" in err
    assert secret not in err


class _Response:
    def __init__(self, payload: str):
        self._payload = payload.encode("utf-8")

    def read(self):
        return self._payload

    def __enter__(self):
        return self

    def __exit__(self, *args):
        return False
