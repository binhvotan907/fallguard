import json
import math
from collections.abc import Iterator
from datetime import datetime, timedelta, timezone

from sqlalchemy import DateTime, create_engine, event
from sqlalchemy.orm import DeclarativeBase, Session, sessionmaker
from sqlalchemy.types import TypeDecorator

from .config import get_settings

settings = get_settings()
if settings.is_sqlite:
    db_path = settings.database_url.removeprefix("sqlite:///")
    if db_path and db_path != ":memory:":
        from pathlib import Path

        Path(db_path).parent.mkdir(parents=True, exist_ok=True)

def _finite(o):
    """NaN / vô cực → None: JSON chuẩn (PostgreSQL) không chấp nhận NaN, SQLite thì có - giữ hành vi như nhau."""
    if isinstance(o, float):
        return o if math.isfinite(o) else None
    if isinstance(o, dict):
        return {k: _finite(v) for k, v in o.items()}
    if isinstance(o, (list, tuple)):
        return [_finite(v) for v in o]
    return o


def json_dumps(o) -> str:
    return json.dumps(_finite(o), ensure_ascii=False, default=str)


engine = create_engine(
    settings.database_url,
    connect_args={"check_same_thread": False} if settings.is_sqlite else {},
    pool_pre_ping=True,
    json_serializer=json_dumps,
)

if settings.is_sqlite:
    @event.listens_for(engine, "connect")
    def _sqlite_pragmas(conn, _):
        cur = conn.cursor()
        cur.execute("PRAGMA journal_mode=WAL")
        cur.execute("PRAGMA foreign_keys=ON")
        cur.close()

SessionLocal = sessionmaker(bind=engine, autoflush=False, expire_on_commit=False)


class UTCDateTime(TypeDecorator):
    """Lưu thời gian dạng UTC; SQLite trả về datetime không múi giờ → gắn lại UTC khi đọc."""

    impl = DateTime(timezone=True)
    cache_ok = True

    def process_bind_param(self, value, dialect):
        if value is None:
            return None
        if value.tzinfo is None:
            value = value.replace(tzinfo=timezone.utc)
        return value.astimezone(timezone.utc)

    def process_result_value(self, value, dialect):
        if value is None:
            return None
        return value.replace(tzinfo=timezone.utc) if value.tzinfo is None else value.astimezone(timezone.utc)


def utcnow() -> datetime:
    return datetime.now(timezone.utc)


# giờ Việt Nam (UTC+7, không có giờ mùa hè) cho chuỗi hiển thị cho người dùng; dữ liệu trong DB vẫn lưu UTC
VN = timezone(timedelta(hours=7))


def vnnow() -> datetime:
    return datetime.now(VN)


class Base(DeclarativeBase):
    pass


def get_db() -> Iterator[Session]:
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()


# cột thêm sau khi bảng đã có dữ liệu (create_all không tự thêm cột vào bảng sẵn có)
_ADDED_COLUMNS = {
    "cameras": {"created_by_id": "INTEGER REFERENCES users(id) ON DELETE SET NULL"},
}
# bảng của tính năng đã bỏ: care_profiles (hồ sơ người được chăm sóc - hợp với viện dưỡng lão hơn là gia đình)
_DROPPED_TABLES = ("care_profiles",)


def ensure_columns() -> None:
    from sqlalchemy import inspect, text

    insp = inspect(engine)
    with engine.begin() as conn:
        for table, cols in _ADDED_COLUMNS.items():
            if not insp.has_table(table):
                continue
            have = {c["name"] for c in insp.get_columns(table)}
            for name, ddl in cols.items():
                if name not in have:
                    conn.execute(text(f"ALTER TABLE {table} ADD COLUMN {name} {ddl}"))
        for table in _DROPPED_TABLES:
            if insp.has_table(table):
                conn.execute(text(f"DROP TABLE {table}"))
