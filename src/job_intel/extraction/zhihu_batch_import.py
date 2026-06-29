import json
from pathlib import Path

from sqlmodel import Session

from job_intel.connectors.zhihu import SOURCE_ID, normalize_search_v3_payload
from job_intel.db.models import AuthMode, GeneratedBy, Level, QueryType, SourceType
from job_intel.extraction.manual_import import (
    SourceBatchImportResult,
    SourceImportSpec,
    import_discovery_results,
)

ZHIHU_IMPORT_SPEC = SourceImportSpec(
    source_id=SOURCE_ID,
    name="Zhihu",
    connector="zhihu",
    source_type=SourceType.PLATFORM,
    auth_mode=AuthMode.COOKIE,
    default_priority=Level.MEDIUM,
    risk_level=Level.HIGH,
    notes="Zhihu manual/fixture imports. Live access requires repo-external cookies/headers.",
)


def import_zhihu_search_json(
    session: Session,
    *,
    data_dir: Path,
    json_path: Path,
    query_text: str,
) -> SourceBatchImportResult:
    payload = json.loads(json_path.read_text(encoding="utf-8"))
    if not isinstance(payload, dict):
        msg = "Zhihu search JSON root must be an object"
        raise ValueError(msg)
    results = normalize_search_v3_payload(payload)
    return import_discovery_results(
        session,
        data_dir=data_dir,
        spec=ZHIHU_IMPORT_SPEC,
        query_text=query_text,
        query_type=QueryType.PLATFORM_INTERNAL,
        generated_by=GeneratedBy.USER,
        results=results,
    )
