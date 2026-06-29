from dataclasses import dataclass
from pathlib import Path
from uuid import uuid4

from sqlmodel import Session, select

from job_intel.db.models import ArchiveRecord, ArchiveRecordStatus, content_sha256


@dataclass(frozen=True)
class ArchivedBlob:
    record: ArchiveRecord
    absolute_path: Path
    created_file: bool


def _extension_for_media_type(media_type: str) -> str:
    mapping = {
        "text/html": ".html",
        "text/markdown": ".md",
        "text/plain": ".txt",
        "application/json": ".json",
        "application/pdf": ".pdf",
    }
    return mapping.get(media_type, ".bin")


def _archive_subdir(media_type: str) -> str:
    if media_type == "text/html":
        return "html"
    if media_type == "text/markdown":
        return "markdown"
    if media_type == "application/json":
        return "json"
    if media_type == "application/pdf":
        return "pdf"
    if media_type.startswith("image/"):
        return "images"
    return "raw"


def archive_relative_path(content_hash: str, media_type: str) -> Path:
    digest_prefix = content_hash[:2]
    return (
        Path("archive")
        / _archive_subdir(media_type)
        / digest_prefix
        / f"{content_hash}{_extension_for_media_type(media_type)}"
    )


def write_archive_blob(
    session: Session,
    *,
    data_dir: Path,
    content: bytes,
    media_type: str,
) -> ArchivedBlob:
    content_hash = content_sha256(content)
    existing = session.exec(
        select(ArchiveRecord).where(ArchiveRecord.content_hash == content_hash)
    ).one_or_none()
    if existing is not None:
        return ArchivedBlob(
            record=existing,
            absolute_path=data_dir / existing.relative_path,
            created_file=False,
        )

    relative_path = archive_relative_path(content_hash, media_type)
    absolute_path = data_dir / relative_path
    temp_path = absolute_path.with_name(f".{absolute_path.name}.{uuid4().hex}.tmp")
    absolute_path.parent.mkdir(parents=True, exist_ok=True)

    with temp_path.open("wb") as handle:
        handle.write(content)
        handle.flush()

    if absolute_path.exists():
        temp_path.unlink()
        created_file = False
    else:
        temp_path.replace(absolute_path)
        created_file = True

    record = ArchiveRecord(
        id=uuid4().hex,
        content_hash=content_hash,
        relative_path=relative_path.as_posix(),
        media_type=media_type,
        size_bytes=len(content),
        status=ArchiveRecordStatus.PRESENT,
    )
    session.add(record)
    session.commit()
    session.refresh(record)
    return ArchivedBlob(record=record, absolute_path=absolute_path, created_file=created_file)


def verify_archive_record(
    session: Session,
    *,
    data_dir: Path,
    record_id: str,
) -> ArchiveRecord | None:
    record = session.get(ArchiveRecord, record_id)
    if record is None:
        return None

    absolute_path = data_dir / record.relative_path
    if not absolute_path.exists():
        record.status = ArchiveRecordStatus.ARCHIVE_MISSING
    else:
        actual_content = absolute_path.read_bytes()
        hash_mismatch = content_sha256(actual_content) != record.content_hash
        size_mismatch = len(actual_content) != record.size_bytes
        if hash_mismatch or size_mismatch:
            record.status = ArchiveRecordStatus.ARCHIVE_MISSING
        else:
            record.status = ArchiveRecordStatus.PRESENT

    from job_intel.db.models import utc_now

    record.missing_checked_at = utc_now()
    session.add(record)
    session.commit()
    session.refresh(record)
    return record


def find_orphan_archive_files(session: Session, *, data_dir: Path) -> list[Path]:
    archive_root = data_dir / "archive"
    if not archive_root.exists():
        return []

    known_paths = {
        data_dir / record.relative_path
        for record in session.exec(select(ArchiveRecord)).all()
        if record.relative_path
    }
    return sorted(
        path
        for path in archive_root.rglob("*")
        if path.is_file() and path.suffix != ".tmp" and path not in known_paths
    )
