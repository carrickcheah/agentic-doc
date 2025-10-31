"""Database connection pool for MariaDB MCP server.

Manages aiomysql connection pool for efficient database access across
multiple concurrent agent operations.
"""

import os
from typing import Optional

import aiomysql
from aiomysql import Pool


class DatabasePool:
    """MariaDB connection pool manager."""

    def __init__(
        self,
        host: str = "localhost",
        port: int = 3306,
        user: str = "user",
        password: str = "your_password",
        db: str = "carrick",
        minsize: int = 5,
        maxsize: int = 10,
    ):
        """Initialize pool configuration.

        Args:
            host: Database host address.
            port: Database port.
            user: Database user.
            password: Database password.
            db: Database name.
            minsize: Minimum pool size.
            maxsize: Maximum pool size.
        """
        self.host = host
        self.port = port
        self.user = user
        self.password = password
        self.db = db
        self.minsize = minsize
        self.maxsize = maxsize
        self._pool: Optional[Pool] = None

    async def connect(self) -> None:
        """Create connection pool."""
        self._pool = await aiomysql.create_pool(
            host=self.host,
            port=self.port,
            user=self.user,
            password=self.password,
            db=self.db,
            minsize=self.minsize,
            maxsize=self.maxsize,
            autocommit=False,
            charset="utf8mb4",
        )

    async def close(self) -> None:
        """Close connection pool."""
        if self._pool:
            self._pool.close()
            await self._pool.wait_closed()

    async def execute_query(
        self, sql: str, params: Optional[tuple] = None
    ) -> list[dict]:
        """Execute SQL query and return results.

        Args:
            sql: SQL query string.
            params: Query parameters for safe parameterized queries.

        Returns:
            List of result rows as dictionaries.
        """
        if not self._pool:
            raise RuntimeError("Pool not connected. Call connect() first.")

        async with self._pool.acquire() as conn:
            async with conn.cursor(aiomysql.DictCursor) as cursor:
                await cursor.execute(sql, params or ())
                if sql.strip().upper().startswith("SELECT"):
                    results = await cursor.fetchall()
                    return list(results)
                else:
                    # INSERT/UPDATE/DELETE
                    await conn.commit()
                    return [{
                        "affected_rows": cursor.rowcount,
                        "last_insert_id": cursor.lastrowid
                    }]

    async def begin_transaction(self) -> aiomysql.Connection:
        """Begin a new transaction.

        Returns:
            Database connection with transaction started.
        """
        if not self._pool:
            raise RuntimeError("Pool not connected. Call connect() first.")

        conn = await self._pool.acquire()
        await conn.begin()
        return conn

    async def commit_transaction(self, conn: aiomysql.Connection) -> None:
        """Commit transaction and release connection.

        Args:
            conn: Connection with active transaction.
        """
        await conn.commit()
        self._pool.release(conn)

    async def rollback_transaction(self, conn: aiomysql.Connection) -> None:
        """Rollback transaction and release connection.

        Args:
            conn: Connection with active transaction.
        """
        await conn.rollback()
        self._pool.release(conn)


def create_pool_from_env() -> DatabasePool:
    """Create database pool from environment variables.

    Returns:
        Configured DatabasePool instance.
    """
    return DatabasePool(
        host=os.getenv("DB_HOST", "localhost"),
        port=int(os.getenv("DB_PORT", "3306")),
        user=os.getenv("DB_USER", "DB_USER"),
        password=os.getenv("DB_PASSWORD", "DB_PASSWORD"),
        db=os.getenv("DB_NAME", "DB_NAME"),
    )
