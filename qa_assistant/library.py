"""Load a questionnaire CSV and split policy markdown into sections."""

from __future__ import annotations

import csv
import re
from dataclasses import dataclass
from pathlib import Path

from qa_assistant.errors import ConfigError

HEADING = re.compile(r"^(#{1,6})\s+(.+?)\s*$", re.MULTILINE)
COLUMNS = ("id", "question", "answer", "citations", "confidence", "needs_review")


@dataclass(frozen=True)
class Question:
    id: str
    text: str


@dataclass(frozen=True)
class Section:
    filename: str
    heading: str
    body: str


def citation_for(section: Section) -> str:
    return f"{section.filename}: {section.heading}"


def load_questionnaire(path: Path) -> list[Question]:
    if not path.is_file():
        raise ConfigError(f"questionnaire not found: {path}")
    with path.open(encoding="utf-8", newline="") as handle:
        reader = csv.DictReader(handle)
        fieldnames = reader.fieldnames or []
        if "id" not in fieldnames or "question" not in fieldnames:
            raise ConfigError("questionnaire CSV must have columns: id, question")
        questions: list[Question] = []
        for row in reader:
            qid = (row.get("id") or "").strip()
            text = (row.get("question") or "").strip()
            if not qid and not text:
                continue
            if not qid or not text:
                raise ConfigError("each questionnaire row needs an id and a question")
            questions.append(Question(qid, text))
    if not questions:
        raise ConfigError(f"questionnaire has no questions: {path}")
    return questions


def parse_policy(path: Path) -> list[Section]:
    text = path.read_text(encoding="utf-8")
    matches = list(HEADING.finditer(text))
    if not matches:
        body = text.strip()
        if not body:
            return []
        heading = path.stem.replace("-", " ")
        return [Section(path.name, heading, body)]

    sections: list[Section] = []
    for index, match in enumerate(matches):
        start = match.end()
        end = matches[index + 1].start() if index + 1 < len(matches) else len(text)
        heading = match.group(2).strip()
        body = text[start:end].strip()
        if not body:
            continue
        sections.append(Section(path.name, heading, body))
    return sections


def load_policies(directory: Path) -> list[Section]:
    if not directory.is_dir():
        raise ConfigError(f"policies directory not found: {directory}")
    files = sorted(path for path in directory.glob("*.md") if path.is_file())
    if not files:
        raise ConfigError(f"no policy markdown files in {directory}")
    sections: list[Section] = []
    for path in files:
        sections.extend(parse_policy(path))
    if not sections:
        raise ConfigError(f"no headed sections found in {directory}")
    return sections


def write_answers(path: Path, rows: list[dict[str, str]]) -> None:
    if path.exists() and path.is_dir():
        raise ConfigError(f"output path is a directory: {path}")
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=list(COLUMNS), lineterminator="\n")
        writer.writeheader()
        for row in rows:
            writer.writerow({column: row[column] for column in COLUMNS})
