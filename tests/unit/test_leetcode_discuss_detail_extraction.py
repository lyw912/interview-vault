import json
from pathlib import Path

from job_intel.extraction.leetcode_discuss_detail import (
    extract_leetcode_discuss_detail_from_html,
    extract_leetcode_discuss_detail_from_json,
)

JSON_FIXTURE = Path("tests/fixtures/json/leetcode/detail_sample.json")
HTML_FIXTURE = Path("tests/fixtures/html/leetcode_discuss_detail_sample.html")


def test_extract_leetcode_discuss_detail_from_json_finds_rounds_and_comments() -> None:
    payload = json.loads(JSON_FIXTURE.read_text("utf-8"))

    detail = extract_leetcode_discuss_detail_from_json(payload)

    assert detail.title == "TikTok Backend Interview Experience"
    assert detail.company == "TikTok"
    assert detail.role == "Backend Engineer"
    assert [round_item.name for round_item in detail.rounds] == [
        "Phone Screen",
        "Onsite",
        "Behavioral",
    ]
    assert "Explain rate limiting for an API gateway." in detail.rounds[0].questions
    assert "Design a feed ranking service." in detail.rounds[1].questions
    assert "Tell me about a production incident." in detail.rounds[2].questions
    assert "They also asked about idempotency and exactly-once semantics." in (
        detail.high_signal_comments
    )
    assert detail.evidence_types == [
        "first_hand_interview",
        "interview_question_chain",
        "system_design_prompt",
        "behavioral_interview",
        "comment_supplement",
    ]


def test_extract_leetcode_discuss_detail_from_html_finds_system_design_prompt() -> None:
    html = HTML_FIXTURE.read_text("utf-8")

    detail = extract_leetcode_discuss_detail_from_html(
        html,
        canonical_url=(
            "https://leetcode.com/discuss/interview-experience/10002/"
            "openai-applied-ai-engineer-interview"
        ),
    )

    assert detail.title == "OpenAI Applied AI Engineer Interview"
    assert detail.company == "OpenAI"
    assert detail.role == "Applied AI Engineer"
    assert [round_item.name for round_item in detail.rounds] == [
        "Recruiter Screen",
        "Technical Round",
        "System Design",
        "Behavioral",
    ]
    assert "How do you evaluate RAG quality?" in detail.rounds[1].questions
    assert "design an agent monitoring and rollback system." in detail.rounds[2].questions
    assert "Follow-up included prompt injection and permission isolation." in (
        detail.high_signal_comments
    )


def test_extract_leetcode_discuss_detail_raises_for_empty_content() -> None:
    try:
        extract_leetcode_discuss_detail_from_json({"title": "empty", "content": ""})
    except ValueError as exc:
        assert "requires content" in str(exc)
    else:
        raise AssertionError("expected ValueError")
