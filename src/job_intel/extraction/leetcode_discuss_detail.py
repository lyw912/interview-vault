import re
from dataclasses import dataclass
from typing import Any

from bs4 import BeautifulSoup, Tag


@dataclass(frozen=True)
class LeetCodeDiscussRound:
    name: str
    questions: list[str]


@dataclass(frozen=True)
class LeetCodeDiscussDetailExtraction:
    title: str
    canonical_url: str | None
    author: str | None
    company: str | None
    role: str | None
    clean_text: str
    rounds: list[LeetCodeDiscussRound]
    high_signal_comments: list[str]
    evidence_types: list[str]


ROUND_PATTERN = re.compile(
    r"(Phone Screen|Recruiter Screen|Technical Round|Technical|Onsite|System Design|"
    r"Behavioral|OA|Online Assessment)\s*:",
    re.IGNORECASE,
)
QUESTION_PREFIX_PATTERN = re.compile(r"^\s*(?:\d+[\.\)]|[-*])\s*")
NOISE_COMMENT_KEYWORDS = ("congrats", "following", "thanks", "good luck")
HIGH_SIGNAL_COMMENT_KEYWORDS = (
    "asked",
    "follow-up",
    "follow up",
    "idempotency",
    "exactly-once",
    "prompt injection",
    "permission",
)


def extract_leetcode_discuss_detail_from_json(
    payload: dict[str, Any],
) -> LeetCodeDiscussDetailExtraction:
    content = _string_or_none(payload.get("content") or payload.get("body") or payload.get("text"))
    if content is None:
        msg = "LeetCode Discuss detail extraction requires content"
        raise ValueError(msg)
    comments = payload.get("comments")
    return _build_detail(
        title=_string_or_none(payload.get("title")) or "Untitled LeetCode Discuss topic",
        canonical_url=_string_or_none(payload.get("url")),
        author=_string_or_none(payload.get("author") or payload.get("authorUsername")),
        company=_string_or_none(payload.get("company")),
        role=_string_or_none(payload.get("role")),
        clean_text=content,
        comments=_extract_json_comments(comments if isinstance(comments, list) else []),
    )


def extract_leetcode_discuss_detail_from_html(
    html: str,
    *,
    canonical_url: str | None = None,
) -> LeetCodeDiscussDetailExtraction:
    soup = BeautifulSoup(html, "html.parser")
    article = soup.find("article") or soup
    title = _first_text(article, ["h1", "title"]) or _first_text(soup, ["title"])
    company = _attr_or_none(article, "data-company")
    role = _attr_or_none(article, "data-role")
    author = _first_text(article, [".author", ".username", "[data-author]"])
    content_node = (
        article.select_one(".post-content")
        or article.select_one(".content")
        or article.select_one("[data-content]")
        or article
    )
    clean_text = content_node.get_text("\n", strip=True)
    if not clean_text:
        msg = "LeetCode Discuss detail extraction requires content"
        raise ValueError(msg)
    comments = [
        node.get_text(" ", strip=True)
        for node in article.select(".comment, [data-comment]")
        if node.get_text(" ", strip=True)
    ]
    return _build_detail(
        title=title or "Untitled LeetCode Discuss topic",
        canonical_url=canonical_url,
        author=author,
        company=company,
        role=role,
        clean_text=clean_text,
        comments=comments,
    )


def _build_detail(
    *,
    title: str,
    canonical_url: str | None,
    author: str | None,
    company: str | None,
    role: str | None,
    clean_text: str,
    comments: list[str],
) -> LeetCodeDiscussDetailExtraction:
    rounds = _extract_rounds(clean_text)
    high_signal_comments = _high_signal_comments(comments)
    evidence_types = ["first_hand_interview"]
    if any(round_item.questions for round_item in rounds):
        evidence_types.append("interview_question_chain")
    if any(
        round_item.name == "System Design"
        or any("design" in question.lower() for question in round_item.questions)
        for round_item in rounds
    ):
        evidence_types.append("system_design_prompt")
    if any(round_item.name == "Behavioral" for round_item in rounds):
        evidence_types.append("behavioral_interview")
    if high_signal_comments:
        evidence_types.append("comment_supplement")
    return LeetCodeDiscussDetailExtraction(
        title=title,
        canonical_url=canonical_url,
        author=author,
        company=company,
        role=role,
        clean_text=clean_text,
        rounds=rounds,
        high_signal_comments=high_signal_comments,
        evidence_types=evidence_types,
    )


def _extract_rounds(text: str) -> list[LeetCodeDiscussRound]:
    matches = list(ROUND_PATTERN.finditer(text))
    if not matches:
        questions = _extract_questions(text)
        return [LeetCodeDiscussRound(name="Unsectioned", questions=questions)] if questions else []

    rounds: list[LeetCodeDiscussRound] = []
    for index, match in enumerate(matches):
        start = match.end()
        end = matches[index + 1].start() if index + 1 < len(matches) else len(text)
        questions = _extract_questions(text[start:end])
        if not questions and _round_name(match.group(1)) == "Recruiter Screen":
            segment = text[start:end].strip(" ;")
            questions = [segment] if segment else []
        if questions:
            rounds.append(
                LeetCodeDiscussRound(name=_round_name(match.group(1)), questions=questions)
            )
    return rounds


def _extract_questions(segment: str) -> list[str]:
    normalized = re.sub(r"\s+", " ", segment).strip()
    parts = re.split(r"(?=(?:\d+[\.\)]))", normalized)
    questions: list[str] = []
    for part in parts:
        cleaned = QUESTION_PREFIX_PATTERN.sub("", part).strip(" ;")
        if not cleaned:
            continue
        if "?" in cleaned or _looks_like_prompt(cleaned):
            questions.append(cleaned)
    return questions


def _looks_like_prompt(text: str) -> bool:
    lowered = text.lower()
    return any(
        phrase in lowered
        for phrase in ("design ", "tell me", "describe ", "explain ", "how would", "what happens")
    )


def _round_name(raw_name: str) -> str:
    normalized = raw_name.strip().lower()
    mapping = {
        "phone screen": "Phone Screen",
        "recruiter screen": "Recruiter Screen",
        "technical round": "Technical Round",
        "technical": "Technical Round",
        "onsite": "Onsite",
        "system design": "System Design",
        "behavioral": "Behavioral",
        "oa": "Online Assessment",
        "online assessment": "Online Assessment",
    }
    return mapping.get(normalized, raw_name.strip())


def _extract_json_comments(comments: list[Any]) -> list[str]:
    extracted: list[str] = []
    for comment in comments:
        if isinstance(comment, dict):
            text = _string_or_none(comment.get("content") or comment.get("text"))
            if text:
                extracted.append(text)
        elif isinstance(comment, str):
            extracted.append(comment)
    return extracted


def _high_signal_comments(comments: list[str]) -> list[str]:
    selected: list[str] = []
    for comment in comments:
        lowered = comment.lower()
        if any(keyword in lowered for keyword in NOISE_COMMENT_KEYWORDS):
            continue
        if any(keyword in lowered for keyword in HIGH_SIGNAL_COMMENT_KEYWORDS):
            selected.append(comment)
    return selected


def _first_text(soup: BeautifulSoup | Tag, selectors: list[str]) -> str | None:
    for selector in selectors:
        node = soup.select_one(selector)
        if node is not None:
            text = node.get_text(" ", strip=True)
            if text:
                return text
    return None


def _attr_or_none(node: Any, attr: str) -> str | None:
    value = node.get(attr) if hasattr(node, "get") else None
    return _string_or_none(value)


def _string_or_none(value: object) -> str | None:
    if value is None:
        return None
    text = str(value).strip()
    return text if text else None
