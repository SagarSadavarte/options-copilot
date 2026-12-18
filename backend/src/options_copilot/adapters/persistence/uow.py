"""Async SQLAlchemy Unit of Work implementation (core.ports.persistence.UnitOfWork)."""

from __future__ import annotations

from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker


class AsyncSqlAlchemyUnitOfWork:
    """Manages a single async SQLAlchemy session and transaction boundary."""

    def __init__(self, session_factory: async_sessionmaker[AsyncSession]) -> None:
        self._session_factory = session_factory
        self._session: AsyncSession | None = None

    @property
    def session(self) -> AsyncSession:
        if self._session is None:
            raise RuntimeError("UnitOfWork session accessed outside an 'async with' block.")
        return self._session

    async def __aenter__(self) -> AsyncSqlAlchemyUnitOfWork:
        self._session = self._session_factory()
        await self._session.begin()
        return self

    async def __aexit__(self, exc_type: object, exc: object, tb: object) -> None:
        if self._session is None:
            return
        try:
            if exc_type is not None or self._session.in_transaction():
                await self._session.rollback()
        finally:
            await self._session.close()
            self._session = None

    async def commit(self) -> None:
        await self.session.commit()

    async def rollback(self) -> None:
        await self.session.rollback()
