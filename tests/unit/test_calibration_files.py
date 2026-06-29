from datetime import datetime
from pathlib import Path

import yaml
from sqlmodel import Session, select

from job_intel.calibration.files import (
    CalibrationBatchItem,
    export_calibration_batch,
    import_decision_file,
    load_calibration_batch,
)
from job_intel.db.models import (
    CalibrationSession,
    FeedbackRule,
    FeedbackRuleScope,
    FeedbackRuleStatus,
    FeedbackRuleType,
    PreferenceEvent,
)
from job_intel.db.session import create_db_engine, init_db

NOW = datetime(2026, 6, 30, 3, 30)


def build_session(tmp_path: Path) -> Session:
    engine = create_db_engine(f"sqlite:///{tmp_path / 'calibration.db'}")
    init_db(engine)
    return Session(engine)


def test_export_and_load_calibration_batch(tmp_path: Path) -> None:
    batch_path = export_calibration_batch(
        batches_dir=tmp_path / "batches",
        topic="Agent Eval Candidates",
        reason="uncertain evidence quality",
        now=NOW,
        items=[
            CalibrationBatchItem(
                candidate_id="cand-1",
                title="Agent eval interview",
                source="manual",
                url="https://example.com/a",
                snippet="eval failures",
                current_rating={"relevance": "high", "evidence_quality": "medium"},
                proposed_question="Treat as weak signal?",
                recommended_answer="yes",
            )
        ],
    )

    loaded = load_calibration_batch(batch_path)

    assert batch_path.name == "20260630-0330-agent-eval-candidates.yaml"
    assert loaded.topic == "Agent Eval Candidates"
    assert loaded.items[0].candidate_id == "cand-1"


def test_import_decision_file_creates_feedback_rule_and_preference_event(tmp_path: Path) -> None:
    decision_path = tmp_path / "decisions" / "decision.yaml"
    decision_path.parent.mkdir(parents=True)
    decision_path.write_text(
        yaml.safe_dump(
            {
                "batch_id": "20260630-agent-eval",
                "decisions": [
                    {
                        "candidate_id": "cand-1",
                        "user_decision": "treat_as_weak_signal_lead",
                        "reason": "Direction is useful but evidence is thin.",
                        "rule_proposal": {
                            "rule_type": "create_expansion",
                            "scope": "keyword",
                            "condition": "Agent eval + evidence_quality <= medium",
                            "action": "create weak_signal_lead and search stronger evidence",
                            "status": "proposed",
                        },
                    }
                ],
            },
            sort_keys=False,
        ),
        encoding="utf-8",
    )

    with build_session(tmp_path) as session:
        rules = import_decision_file(session, decision_path=decision_path)
        stored_rules = session.exec(select(FeedbackRule)).all()
        events = session.exec(select(PreferenceEvent)).all()
        calibration_session = session.get(CalibrationSession, "20260630-agent-eval")

    assert len(rules) == 1
    assert len(stored_rules) == 1
    assert stored_rules[0].rule_type == FeedbackRuleType.CREATE_EXPANSION
    assert stored_rules[0].scope == FeedbackRuleScope.KEYWORD
    assert stored_rules[0].status == FeedbackRuleStatus.PROPOSED
    assert stored_rules[0].min_supporting_examples == 2
    assert len(events) == 1
    assert events[0].event_type == "create_rule"
    assert calibration_session is not None
    assert calibration_session.status == "imported"


def test_import_decision_file_is_idempotent_for_same_rule(tmp_path: Path) -> None:
    decision_path = tmp_path / "decision.yaml"
    decision_path.write_text(
        yaml.safe_dump(
            {
                "batch_id": "batch-1",
                "decisions": [
                    {
                        "candidate_id": "cand-1",
                        "user_decision": "promote",
                        "reason": "Useful",
                        "rule_proposal": {
                            "rule_type": "promote",
                            "scope": "source",
                            "condition": "source == manual",
                            "action": "promote manual fixtures",
                            "status": "proposed",
                        },
                    }
                ],
            },
            sort_keys=False,
        ),
        encoding="utf-8",
    )

    with build_session(tmp_path) as session:
        first = import_decision_file(session, decision_path=decision_path)
        second = import_decision_file(session, decision_path=decision_path)
        rules = session.exec(select(FeedbackRule)).all()

    assert first[0].id == second[0].id
    assert len(rules) == 1
