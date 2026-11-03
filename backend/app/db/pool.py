"""
Raw aiomysql connection pool.

Usage:
    pool = await create_pool(settings)        # call once in lifespan
    async with acquire(pool) as conn:
        rows = await fetch_many(conn, SQL, args)
    await pool.close()
"""
from __future__ import annotations

import asyncio
import aiomysql
from app.config import Settings
from app.core.errors import DatabaseError
from app.core.logging import get_logger

logger = get_logger(__name__)


async def create_pool(
    settings: Settings,
    max_retries: int = 15,
    retry_delay: float = 2.0,
) -> aiomysql.Pool:
    """Create the global connection pool with retry mechanism for container startup."""
    last_err: Exception | None = None
    for attempt in range(1, max_retries + 1):
        try:
            pool = await aiomysql.create_pool(
                minsize=2,
                maxsize=settings.db_pool_size + settings.db_max_overflow,
                **settings.db_dsn,
            )
            logger.info(
                "db.pool.created",
                extra={
                    "host": settings.mysql_host,
                    "port": settings.mysql_port,
                    "db": settings.mysql_database,
                    "attempt": attempt,
                },
            )
            return pool
        except (aiomysql.Error, OSError) as exc:
            last_err = exc
            logger.warning(
                "db.pool.retry",
                extra={"attempt": attempt, "max_retries": max_retries, "error": str(exc)},
            )
            if attempt < max_retries:
                await asyncio.sleep(retry_delay)

    raise DatabaseError(
        f"Failed to connect to MySQL ({settings.mysql_host}:{settings.mysql_port}) after {max_retries} attempts: {last_err}"
    ) from last_err
