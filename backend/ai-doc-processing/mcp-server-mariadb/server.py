#!/usr/bin/env python3
"""MariaDB MCP Server for AI Admin system.

Provides database access tools via MCP protocol with connection pooling.
Supports stdio transport for local/single-server deployment.

Usage:
    python server.py --transport stdio
"""

from typing import Any
import uuid
import sys

import anyio
import click
import mcp.types as types
from mcp.server.lowlevel import Server
from dotenv import load_dotenv

from db_pool import create_pool_from_env

# Load environment variables
load_dotenv()

# Global pool and transaction storage
db_pool = create_pool_from_env()
active_transactions = {}  # transaction_id -> connection


async def handle_execute_query(arguments: dict[str, Any]) -> list[types.ContentBlock]:
    """Execute SQL query with parameterized queries for safety.

    Args:
        arguments: {
            "sql": str - SQL query string
            "params": list[Any] - Parameters for parameterized query
        }

    Returns:
        Query results as JSON content blocks.
    """
    sql = arguments.get("sql")
    params = arguments.get("params", [])

    if not sql:
        return [types.TextContent(
            type="text",
            text='{"error": "Missing required argument: sql"}'
        )]

    try:
        results = await db_pool.execute_query(sql, tuple(params) if params else None)
        return [types.TextContent(
            type="text",
            text=f'{{"success": true, "results": {results}, "row_count": {len(results)}}}'
        )]
    except Exception as e:
        return [types.TextContent(
            type="text",
            text=f'{{"success": false, "error": "{str(e)}"}}'
        )]


async def handle_begin_transaction(arguments: dict[str, Any]) -> list[types.ContentBlock]:
    """Begin a new database transaction.

    Returns:
        Transaction ID for use in commit/rollback.
    """
    try:
        conn = await db_pool.begin_transaction()
        transaction_id = str(uuid.uuid4())
        active_transactions[transaction_id] = conn

        return [types.TextContent(
            type="text",
            text=f'{{"success": true, "transaction_id": "{transaction_id}"}}'
        )]
    except Exception as e:
        return [types.TextContent(
            type="text",
            text=f'{{"success": false, "error": "{str(e)}"}}'
        )]


async def handle_commit_transaction(arguments: dict[str, Any]) -> list[types.ContentBlock]:
    """Commit a transaction by ID.

    Args:
        arguments: {
            "transaction_id": str - Transaction ID from begin_transaction
        }

    Returns:
        Success/failure status.
    """
    transaction_id = arguments.get("transaction_id")

    if not transaction_id:
        return [types.TextContent(
            type="text",
            text='{"success": false, "error": "Missing required argument: transaction_id"}'
        )]

    conn = active_transactions.get(transaction_id)
    if not conn:
        return [types.TextContent(
            type="text",
            text=f'{{"success": false, "error": "Invalid transaction_id: {transaction_id}"}}'
        )]

    try:
        await db_pool.commit_transaction(conn)
        del active_transactions[transaction_id]

        return [types.TextContent(
            type="text",
            text='{"success": true, "message": "Transaction committed"}'
        )]
    except Exception as e:
        return [types.TextContent(
            type="text",
            text=f'{{"success": false, "error": "{str(e)}"}}'
        )]


async def handle_rollback_transaction(arguments: dict[str, Any]) -> list[types.ContentBlock]:
    """Rollback a transaction by ID.

    Args:
        arguments: {
            "transaction_id": str - Transaction ID from begin_transaction
        }

    Returns:
        Success/failure status.
    """
    transaction_id = arguments.get("transaction_id")

    if not transaction_id:
        return [types.TextContent(
            type="text",
            text='{"success": false, "error": "Missing required argument: transaction_id"}'
        )]

    conn = active_transactions.get(transaction_id)
    if not conn:
        return [types.TextContent(
            type="text",
            text=f'{{"success": false, "error": "Invalid transaction_id: {transaction_id}"}}'
        )]

    try:
        await db_pool.rollback_transaction(conn)
        del active_transactions[transaction_id]

        return [types.TextContent(
            type="text",
            text='{"success": true, "message": "Transaction rolled back"}'
        )]
    except Exception as e:
        return [types.TextContent(
            type="text",
            text=f'{{"success": false, "error": "{str(e)}"}}'
        )]


@click.command()
@click.option(
    "--transport",
    type=click.Choice(["stdio"]),
    default="stdio",
    help="Transport type (stdio for local deployment)",
)
def main(transport: str) -> int:
    """Run MariaDB MCP server."""
    app = Server("mcp-server-mariadb")

    @app.call_tool()
    async def call_tool(name: str, arguments: dict[str, Any]) -> list[types.ContentBlock]:
        """Handle tool calls from MCP client."""
        if name == "execute_query":
            return await handle_execute_query(arguments)
        elif name == "begin_transaction":
            return await handle_begin_transaction(arguments)
        elif name == "commit_transaction":
            return await handle_commit_transaction(arguments)
        elif name == "rollback_transaction":
            return await handle_rollback_transaction(arguments)
        else:
            return [types.TextContent(
                type="text",
                text=f'{{"error": "Unknown tool: {name}"}}'
            )]

    @app.list_tools()
    async def list_tools() -> list[types.Tool]:
        """List available database tools."""
        return [
            types.Tool(
                name="execute_query",
                description="Execute SQL query with parameterized parameters for safe database access",
                inputSchema={
                    "type": "object",
                    "required": ["sql"],
                    "properties": {
                        "sql": {
                            "type": "string",
                            "description": "SQL query string (use ? placeholders for parameters)"
                        },
                        "params": {
                            "type": "array",
                            "description": "Parameters for parameterized query (optional)",
                            "items": {"type": ["string", "number", "boolean", "null"]}
                        }
                    }
                }
            ),
            types.Tool(
                name="begin_transaction",
                description="Begin a new database transaction and return transaction ID",
                inputSchema={
                    "type": "object",
                    "properties": {}
                }
            ),
            types.Tool(
                name="commit_transaction",
                description="Commit a transaction by its ID",
                inputSchema={
                    "type": "object",
                    "required": ["transaction_id"],
                    "properties": {
                        "transaction_id": {
                            "type": "string",
                            "description": "Transaction ID from begin_transaction"
                        }
                    }
                }
            ),
            types.Tool(
                name="rollback_transaction",
                description="Rollback a transaction by its ID",
                inputSchema={
                    "type": "object",
                    "required": ["transaction_id"],
                    "properties": {
                        "transaction_id": {
                            "type": "string",
                            "description": "Transaction ID from begin_transaction"
                        }
                    }
                }
            )
        ]

    # Stdio transport (for local/single-server deployment)
    if transport == "stdio":
        from mcp.server.stdio import stdio_server

        async def arun():
            # Connect to database pool
            await db_pool.connect()
            print("MariaDB connection pool initialized", file=sys.stderr)

            try:
                async with stdio_server() as streams:
                    await app.run(
                        streams[0],
                        streams[1],
                        app.create_initialization_options()
                    )
            finally:
                # Cleanup
                await db_pool.close()
                print("MariaDB connection pool closed", file=sys.stderr)

        anyio.run(arun)

    return 0


if __name__ == "__main__":
    main()
