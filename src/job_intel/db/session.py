from collections.abc import Iterator
from pathlib import Path
from typing import Any

from sqlalchemy import Engine, event, text
from sqlmodel import Session, SQLModel, create_engine

from job_intel.config.settings import Settings, get_settings


def _is_sqlite_url(database_url: str) -> bool:
    return database_url.startswith("sqlite:")


def create_db_engine(database_url: str, *, echo: bool = False) -> Engine:
    connect_args = {"check_same_thread": False} if _is_sqlite_url(database_url) else {}
    engine = create_engine(database_url, echo=echo, connect_args=connect_args)

    if _is_sqlite_url(database_url):

        @event.listens_for(engine, "connect")
        def _set_sqlite_pragmas(dbapi_connection: Any, _connection_record: object) -> None:
            cursor = dbapi_connection.cursor()
            cursor.execute("PRAGMA journal_mode=WAL")
            cursor.execute("PRAGMA busy_timeout=5000")
            cursor.close()

    return engine


def ensure_sqlite_parent_dir(database_url: str) -> None:
    prefix = "sqlite:///"
    if not database_url.startswith(prefix):
        return

    raw_path = database_url.removeprefix(prefix)
    if raw_path in {":memory:", ""}:
        return

    Path(raw_path).expanduser().parent.mkdir(parents=True, exist_ok=True)


def init_db(engine: Engine) -> None:
    SQLModel.metadata.create_all(engine)


def get_engine(settings: Settings | None = None) -> Engine:
    resolved_settings = settings or get_settings()
    ensure_sqlite_parent_dir(resolved_settings.database_url)
    return create_db_engine(resolved_settings.database_url)


def get_session(engine: Engine | None = None) -> Iterator[Session]:
    resolved_engine = engine or get_engine()
    with Session(resolved_engine) as session:
        yield session


def sqlite_pragma_value(engine: Engine, pragma_name: str) -> str:
    with engine.connect() as connection:
        return str(connection.execute(text(f"PRAGMA {pragma_name}")).scalar_one())
