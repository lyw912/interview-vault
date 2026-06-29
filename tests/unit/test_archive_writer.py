from pathlib import Path

from sqlmodel import Session

from job_intel.archive.writer import (
    find_orphan_archive_files,
    verify_archive_record,
    write_archive_blob,
)
from job_intel.db.models import ArchiveRecord, ArchiveRecordStatus, content_sha256
from job_intel.db.session import create_db_engine, init_db


def build_session(tmp_path: Path) -> Session:
    engine = create_db_engine(f"sqlite:///{tmp_path / 'archive.db'}")
    init_db(engine)
    return Session(engine)


def test_archive_blob_writes_content_hash_path_and_record(tmp_path: Path) -> None:
    data_dir = tmp_path / "data"
    content = b"<html><body>interview notes</body></html>"

    with build_session(tmp_path) as session:
        archived = write_archive_blob(
            session,
            data_dir=data_dir,
            content=content,
            media_type="text/html",
        )
        record = session.get(ArchiveRecord, archived.record.id)

    expected_hash = content_sha256(content)
    assert record is not None
    assert archived.created_file is True
    assert archived.absolute_path.exists()
    assert archived.absolute_path.read_bytes() == content
    assert record.content_hash == expected_hash
    assert record.relative_path == f"archive/html/{expected_hash[:2]}/{expected_hash}.html"
    assert record.size_bytes == len(content)
    assert record.status == ArchiveRecordStatus.PRESENT


def test_archive_blob_dedupes_same_content(tmp_path: Path) -> None:
    data_dir = tmp_path / "data"
    content = b'{"title":"same"}'

    with build_session(tmp_path) as session:
        first = write_archive_blob(
            session,
            data_dir=data_dir,
            content=content,
            media_type="application/json",
        )
        second = write_archive_blob(
            session,
            data_dir=data_dir,
            content=content,
            media_type="application/json",
        )

    assert first.record.id == second.record.id
    assert first.absolute_path == second.absolute_path
    assert first.created_file is True
    assert second.created_file is False


def test_verify_archive_record_marks_missing_file(tmp_path: Path) -> None:
    data_dir = tmp_path / "data"
    content = b"# archived markdown"

    with build_session(tmp_path) as session:
        archived = write_archive_blob(
            session,
            data_dir=data_dir,
            content=content,
            media_type="text/markdown",
        )
        archived.absolute_path.unlink()

        checked = verify_archive_record(
            session,
            data_dir=data_dir,
            record_id=archived.record.id,
        )

    assert checked is not None
    assert checked.status == ArchiveRecordStatus.ARCHIVE_MISSING
    assert checked.missing_checked_at is not None


def test_verify_archive_record_marks_hash_mismatch_as_missing(tmp_path: Path) -> None:
    data_dir = tmp_path / "data"
    content = b"original"

    with build_session(tmp_path) as session:
        archived = write_archive_blob(
            session,
            data_dir=data_dir,
            content=content,
            media_type="application/octet-stream",
        )
        archived.absolute_path.write_bytes(b"tampered")

        checked = verify_archive_record(
            session,
            data_dir=data_dir,
            record_id=archived.record.id,
        )

    assert checked is not None
    assert checked.status == ArchiveRecordStatus.ARCHIVE_MISSING


def test_find_orphan_archive_files_excludes_known_records(tmp_path: Path) -> None:
    data_dir = tmp_path / "data"

    with build_session(tmp_path) as session:
        archived = write_archive_blob(
            session,
            data_dir=data_dir,
            content=b"known",
            media_type="text/plain",
        )
        orphan = data_dir / "archive" / "raw" / "manual-orphan.bin"
        orphan.parent.mkdir(parents=True, exist_ok=True)
        orphan.write_bytes(b"orphan")

        orphans = find_orphan_archive_files(session, data_dir=data_dir)

    assert archived.absolute_path not in orphans
    assert orphans == [orphan]
