from __future__ import annotations

import os
from contextlib import contextmanager
from datetime import datetime, timezone
from typing import Iterator

from sqlalchemy import DateTime, Integer, String, Text, create_engine
from sqlalchemy.engine import Engine
from sqlalchemy.orm import DeclarativeBase, Mapped, Session, mapped_column, sessionmaker

DEFAULT_DATABASE_URL = "sqlite:///./platform.db"


class Base(DeclarativeBase):
    pass


class Bounty(Base):
    __tablename__ = "bounties"

    request_hash: Mapped[str] = mapped_column(String(66), primary_key=True)
    requester: Mapped[str] = mapped_column(String(42), nullable=False)
    agent: Mapped[str] = mapped_column(String(42), nullable=False)
    reward_wei: Mapped[str] = mapped_column(String(78), nullable=False)
    deadline: Mapped[int] = mapped_column(Integer, nullable=False)
    status: Mapped[str] = mapped_column(String(32), nullable=False, default="PENDING")
    prompt: Mapped[str | None] = mapped_column(Text, nullable=True)
    output_hash: Mapped[str | None] = mapped_column(String(66), nullable=True)
    score: Mapped[int | None] = mapped_column(Integer, nullable=True)
    tx_hash: Mapped[str | None] = mapped_column(String(66), nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        default=lambda: datetime.now(timezone.utc),
    )

    def to_dict(self) -> dict:
        return {
            "request_hash": self.request_hash,
            "requester": self.requester,
            "agent": self.agent,
            "reward_wei": self.reward_wei,
            "deadline": self.deadline,
            "status": self.status,
            "prompt": self.prompt,
            "output_hash": self.output_hash,
            "score": self.score,
            "tx_hash": self.tx_hash,
            "created_at": self.created_at.isoformat() if self.created_at else None,
        }


class CursorState(Base):
    __tablename__ = "cursor_state"

    id: Mapped[str] = mapped_column(String(64), primary_key=True)
    last_block: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        default=lambda: datetime.now(timezone.utc),
    )


_engine_cache: dict[str, Engine] = {}
_sessionmaker_cache: dict[str, sessionmaker[Session]] = {}


def get_database_url() -> str:
    return os.getenv("DATABASE_URL", DEFAULT_DATABASE_URL)


def get_engine(database_url: str | None = None) -> Engine:
    url = database_url or get_database_url()
    if url not in _engine_cache:
        connect_args = {"check_same_thread": False} if url.startswith("sqlite") else {}
        _engine_cache[url] = create_engine(url, connect_args=connect_args, future=True)
    return _engine_cache[url]


def get_session_factory(database_url: str | None = None) -> sessionmaker[Session]:
    url = database_url or get_database_url()
    if url not in _sessionmaker_cache:
        engine = get_engine(url)
        _sessionmaker_cache[url] = sessionmaker(bind=engine, autoflush=False, autocommit=False, expire_on_commit=False)
    return _sessionmaker_cache[url]


def init_db(database_url: str | None = None) -> Engine:
    engine = get_engine(database_url)
    Base.metadata.create_all(bind=engine)
    return engine


@contextmanager
def get_session(database_url: str | None = None) -> Iterator[Session]:
    factory = get_session_factory(database_url)
    session = factory()
    try:
        yield session
        session.commit()
    except Exception:
        session.rollback()
        raise
    finally:
        session.close()
