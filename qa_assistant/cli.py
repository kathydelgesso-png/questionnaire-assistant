"""Command line for questionnaire-assistant."""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

from qa_assistant.draft import DEFAULT_MODEL, draft_answer, require_api_key
from qa_assistant.errors import ApiError, ConfigError
from qa_assistant.library import load_policies, load_questionnaire, write_answers
from qa_assistant.retrieve import rank_sections, select_sections


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="python -m qa_assistant",
        description="Draft security questionnaire answers from a policy library.",
    )
    sub = parser.add_subparsers(dest="command", required=True)
    answer = sub.add_parser("answer", help="Draft an answer for each question.")
    answer.add_argument("--questionnaire", required=True, type=Path)
    answer.add_argument("--policies", required=True, type=Path)
    answer.add_argument("--out", required=True, type=Path)
    answer.add_argument(
        "--model",
        default=DEFAULT_MODEL,
        help=f"Anthropic model id (default: {DEFAULT_MODEL}).",
    )
    answer.add_argument(
        "--mock",
        action="store_true",
        help="Use a deterministic local drafter instead of the Anthropic API.",
    )
    return parser


def needs_review(confidence: str) -> str:
    return "false" if confidence == "high" else "true"


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    if args.command != "answer":
        parser.error(f"unknown command {args.command}")
    try:
        return answer_command(args)
    except ConfigError as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 2
    except ApiError as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 1


def answer_command(args: argparse.Namespace) -> int:
    questions = load_questionnaire(args.questionnaire)
    sections = load_policies(args.policies)
    if not args.mock:
        require_api_key()

    rows: list[dict[str, str]] = []
    for question in questions:
        selected = select_sections(rank_sections(question.text, sections))
        draft = draft_answer(
            question.text,
            selected,
            model=args.model,
            mock=args.mock,
        )
        rows.append(
            {
                "id": question.id,
                "question": question.text,
                "answer": draft.answer,
                "citations": draft.citations,
                "confidence": draft.confidence,
                "needs_review": needs_review(draft.confidence),
            }
        )

    write_answers(args.out, rows)
    review_count = sum(1 for row in rows if row["needs_review"] == "true")
    print(f"Total questions: {len(rows)}")
    print(f"Need review: {review_count}")
    return 0
