from pathlib import Path

import pytest

from qa_assistant.library import load_policies, load_questionnaire
from qa_assistant.retrieve import COVERAGE_THRESHOLD, rank_sections, select_sections

ROOT = Path(__file__).resolve().parents[1]
POLICIES = ROOT / "policies"
QUESTIONNAIRE = ROOT / "samples" / "questionnaire.csv"

# Top section the sample question should retrieve.
EXPECTED = {
    "AC-1": ("access-control.md", "Multi-factor authentication"),
    "AC-2": ("access-control.md", "Offboarding"),
    "AC-3": ("access-control.md", "Access reviews"),
    "ENC-1": ("encryption.md", "Data in transit"),
    "ENC-2": ("encryption.md", "Key management"),
    "IR-1": ("incident-response.md", "Detection and reporting"),
    "IR-2": ("incident-response.md", "Customer notification"),
    "VEN-1": ("vendor-management.md", "Due diligence"),
    "VEN-2": ("vendor-management.md", "Contract requirements"),
    "BKP-1": ("backup-and-recovery.md", "Backup schedule"),
    "BKP-2": ("backup-and-recovery.md", "Recovery testing"),
}
UNCOVERED = ("GAP-1", "GAP-2")


@pytest.fixture(scope="module")
def library():
    sections = load_policies(POLICIES)
    questions = {item.id: item for item in load_questionnaire(QUESTIONNAIRE)}
    return sections, questions


@pytest.mark.parametrize("qid", list(EXPECTED))
def test_retrieval_picks_the_policy_section(library, qid):
    sections, questions = library
    filename, heading = EXPECTED[qid]
    ranked = rank_sections(questions[qid].text, sections)
    selected = select_sections(ranked)
    assert selected, qid
    assert selected[0].section.filename == filename
    assert selected[0].section.heading == heading
    assert selected[0].score >= COVERAGE_THRESHOLD
    assert {item.section.filename for item in selected} == {filename}


@pytest.mark.parametrize("qid", UNCOVERED)
def test_uncovered_questions_have_no_matching_section(library, qid):
    sections, questions = library
    ranked = rank_sections(questions[qid].text, sections)
    assert ranked[0].score < COVERAGE_THRESHOLD
    assert select_sections(ranked) == []
