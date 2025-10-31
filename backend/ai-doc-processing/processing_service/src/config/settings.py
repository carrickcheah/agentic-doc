"""Configuration settings for document processing service using Pydantic Settings."""

from pathlib import Path
from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """Application settings with automatic validation and environment variable loading."""

    # Computed paths (not from environment)
    @property
    def backend_path(self) -> Path:
        """Path to backend directory (for skills and MCP server access).

        Resolves: src/config/settings.py -> src/ -> processing_service/ -> ai-doc-processing/
        """
        return Path(__file__).parent.parent.parent.parent

    # Model Configuration
    anthropic_model: str = Field(
        default="claude-haiku-4-5",
        alias="ANTHROPIC_MODEL",
        description="Claude model to use for document processing"
    )

    # API Keys
    anthropic_api_key: str = Field(
        default="",
        alias="ANTHROPIC_API_KEY",
        description="Anthropic API key for Claude"
    )

    # Database Configuration
    db_host: str = Field(
        default="localhost",
        alias="DB_HOST",
        description="Database host address"
    )

    db_port: int = Field(
        default=3306,
        alias="DB_PORT",
        description="Database port",
        ge=1,
        le=65535
    )

    db_name: str = Field(
        default="carrickc",
        alias="DB_NAME",
        description="Database name"
    )

    db_user: str = Field(
        default="myuser",
        alias="DB_USER",
        description="Database username"
    )

    db_password: str = Field(
        default="mypassword",
        alias="DB_PASSWORD",
        description="Database password"
    )

    # Company Information
    company_name: str = Field(
        default="Carrickc Emart Sdn Bhd",
        alias="COMPANY_NAME",
        description="Company name for document processing"
    )

    # Service Configuration
    port: int = Field(
        default=8003,
        alias="PORT",
        description="Service port number",
        ge=1024,
        le=65535
    )

    max_upload_files: int = Field(
        default=30,
        alias="MAX_UPLOAD_FILES",
        description="Maximum number of files per upload",
        ge=1,
        le=100
    )

    concurrent_processing_limit: int = Field(
        default=5,
        alias="CONCURRENT_PROCESSING_LIMIT",
        description="Maximum concurrent file processing",
        ge=1,
        le=20
    )

    model_config = SettingsConfigDict(
        # Load from .env file in processing_service/
        env_file=str(Path(__file__).parent.parent.parent / ".env"),
        env_file_encoding="utf-8",
        # Case-insensitive environment variable matching
        case_sensitive=False,
        # Allow extra fields in .env file
        extra="ignore",
    )


# Global settings instance
settings = Settings()

# Backward compatibility exports (UPPERCASE constants)
MODEL = settings.anthropic_model
BACKEND_PATH = settings.backend_path
ANTHROPIC_API_KEY = settings.anthropic_api_key
DB_HOST = settings.db_host
DB_PORT = settings.db_port
DB_NAME = settings.db_name
DB_USER = settings.db_user
DB_PASSWORD = settings.db_password
COMPANY_NAME = settings.company_name
PORT = settings.port
MAX_UPLOAD_FILES = settings.max_upload_files
CONCURRENT_PROCESSING_LIMIT = settings.concurrent_processing_limit
