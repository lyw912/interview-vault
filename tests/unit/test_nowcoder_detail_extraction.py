import json
from pathlib import Path

from job_intel.extraction.nowcoder_detail import (
    extract_nowcoder_detail_from_html,
    extract_nowcoder_detail_from_json,
)

JSON_FIXTURE = Path("tests/fixtures/json/nowcoder/detail_sample.json")
HTML_FIXTURE = Path("tests/fixtures/html/nowcoder_detail_sample.html")


def test_extract_nowcoder_detail_from_json_finds_rounds_questions_and_comments() -> None:
    payload = json.loads(JSON_FIXTURE.read_text(encoding="utf-8"))

    detail = extract_nowcoder_detail_from_json(payload)

    assert detail.title == "字节后端一面二面面经"
    assert detail.company == "字节跳动"
    assert detail.role == "后端开发"
    assert [round_item.name for round_item in detail.rounds] == ["一面", "二面", "反问"]
    assert "Go GC 触发时机是什么？" in detail.rounds[0].questions
    assert "项目深挖风控链路，如何定位延迟抖动？" in detail.rounds[1].questions
    assert "同组还会追问 pprof 和限流降级。" in detail.high_signal_comments
    assert detail.evidence_types == [
        "first_hand_interview",
        "interview_question_chain",
        "project_deep_dive",
        "comment_supplement",
    ]


def test_extract_nowcoder_detail_from_html_finds_content_and_project_deep_dive() -> None:
    html = HTML_FIXTURE.read_text(encoding="utf-8")

    detail = extract_nowcoder_detail_from_html(
        html,
        canonical_url="https://www.nowcoder.com/discuss/10002",
    )

    assert detail.title == "AI 应用工程面试复盘"
    assert detail.company == "创业公司"
    assert detail.role == "AI 应用工程师"
    assert detail.canonical_url == "https://www.nowcoder.com/discuss/10002"
    assert [round_item.name for round_item in detail.rounds] == ["技术面", "项目深挖"]
    assert "RAG 评测指标怎么设计？" in detail.rounds[0].questions
    assert "讲一次线上回滚，以及如何避免重复事故。" in detail.rounds[1].questions
    assert "面试官还追问了 prompt 注入和权限隔离。" in detail.high_signal_comments


def test_extract_nowcoder_detail_raises_for_empty_content() -> None:
    try:
        extract_nowcoder_detail_from_json({"title": "empty", "content": ""})
    except ValueError as exc:
        assert "requires content" in str(exc)
    else:
        raise AssertionError("expected ValueError")
