"""Agent configuration options for AI Doc Processing Service.

This module defines ClaudeAgentOptions for document processing agents.

Architecture:
- Document Agent: Vision-based extraction (no tools needed)
- Database Agent: Uses CLI Skills + MCP server for database operations
- All agents share skills/ directory at backend level
"""

import os
import shutil
from pathlib import Path

from claude_agent_sdk import ClaudeAgentOptions

from ..config import MODEL, BACKEND_PATH
from ..prompts import DATABASE_AGENT_PROMPT


# Detect Claude CLI path (Docker vs local)
def get_claude_cli_path() -> str:
    """Get path to Claude CLI executable.

    Checks multiple locations:
    1. /usr/local/bin/claude (Docker global install)
    2. /opt/homebrew/bin/claude (macOS Homebrew)
    3. which claude (system PATH)
    """
    possible_paths = [
        "/usr/local/bin/claude",  # Docker npm global install
        "/opt/homebrew/bin/claude",  # macOS Homebrew
    ]

    for path in possible_paths:
        if os.path.exists(path):
            return path

    # Fallback: check system PATH
    which_result = shutil.which("claude")
    if which_result:
        return which_result

    # Default fallback
    return "claude"


def get_document_agent_options() -> ClaudeAgentOptions:
    """Configuration for the Document Agent (Vision-based extraction).

    Architecture:
    - Uses Claude Vision API to extract data from PDF/PNG/JPEG documents
    - Loads extraction instructions from skills/extract/SKILL.md (Skills pattern)
    - NO database access - pure extraction only
    - Returns structured JSON with all document fields
    - Database Agent handles verification and classification
    """
    return ClaudeAgentOptions(
        model=MODEL,
        system_prompt="You are a document extraction specialist. Load and follow the instructions from skills/extract/SKILL.md for data extraction.",
        allowed_tools=[],  # No tools needed - pure vision extraction
        permission_mode="acceptEdits",
        cwd=str(BACKEND_PATH),  # Enable skill file loading from BACKEND_PATH
        cli_path=get_claude_cli_path(),  # Auto-detect Claude CLI path
    )


def get_database_agent_options() -> ClaudeAgentOptions:
    """Configuration for the Database Agent (verification + database operations).

    Architecture:
    - CLI Skills in backend/skills/documents/ for document creation
    - External MCP server (from ai_admin) for database verification
    - Combines Skills (business logic) with MCP (data access)
    - Verifies suppliers/customers before calling skills

    Tools:
    - MCP Tools: execute_query, transactions (for verification)
    - Bash: Run CLI skills (create-purchase-invoice, etc.)
    - Read: Read SKILL.md files for guidance
    """
    return ClaudeAgentOptions(
        model=MODEL,
        mcp_servers={
            "mariadb": {
                "command": "python",
                # Use local MCP server copy in ai-doc-processing/
                # BACKEND_PATH = /ai_admin/backend/ai-doc-processing/
                # MCP path = /ai_admin/backend/ai-doc-processing/mcp-server-mariadb/server.py
                "args": [str(BACKEND_PATH / "mcp-server-mariadb" / "server.py")]
            }
        },
        allowed_tools=[
            # External MCP database tools (for verification only)
            "mcp__mariadb__execute_query",
            "mcp__mariadb__begin_transaction",
            "mcp__mariadb__commit_transaction",
            "mcp__mariadb__rollback_transaction",
            # Filesystem tools for Skills
            "Read",  # For reading SKILL.md files
            "Bash",  # For running CLI skills
        ],
        cwd=str(BACKEND_PATH),  # Points to ai-doc-processing/backend/
        setting_sources=["project"],  # Loads CLAUDE.md if available
        system_prompt=DATABASE_AGENT_PROMPT,
        permission_mode="acceptEdits",
        cli_path=get_claude_cli_path(),  # Auto-detect Claude CLI path
    )


__all__ = [
    "get_document_agent_options",
    "get_database_agent_options",
]
