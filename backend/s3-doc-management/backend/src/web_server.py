"""FastAPI web server for S3 document management.

Provides REST API endpoints for S3 file operations.
"""

import os
import logging
from pathlib import Path
from typing import List, Literal
from io import BytesIO
import requests

from fastapi import FastAPI, UploadFile, File, HTTPException, Query, BackgroundTasks
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import StreamingResponse, JSONResponse
from pydantic import BaseModel
from dotenv import load_dotenv

from .s3_service import S3Service

# Load environment variables
load_dotenv()

# Configure logging
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s'
)
logger = logging.getLogger(__name__)

# Initialize FastAPI app
app = FastAPI(
    title="S3 Document Management API",
    description="REST API for managing documents in AWS S3",
    version="1.0.0"
)

# CORS configuration
cors_origins = os.getenv("CORS_ORIGINS", "http://localhost:3000,http://localhost:3030").split(",")
app.add_middleware(
    CORSMiddleware,
    allow_origins=cors_origins,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# Initialize S3 service
s3_service = S3Service(
    bucket_name=os.getenv("S3_BUCKET_NAME", "S3_BUCKET_NAME"),
    aws_access_key_id=os.getenv("AWS_ACCESS_KEY_ID"),
    aws_secret_access_key=os.getenv("AWS_SECRET_ACCESS_KEY"),
    region_name=os.getenv("AWS_REGION", "ap-southeast-2")
)


class S3FileMetadata(BaseModel):
    """S3 file metadata model."""
    key: str
    filename: str
    size: int
    lastModified: str
    contentType: str
    etag: str


class FileListResponse(BaseModel):
    """Response for file list endpoint."""
    files: List[S3FileMetadata]
    count: int


class FileUploadResponse(BaseModel):
    """Response for file upload endpoint."""
    success: bool
    file: S3FileMetadata
    message: str = "File uploaded successfully"


class FileDeleteResponse(BaseModel):
    """Response for file delete endpoint."""
    success: bool
    message: str


class PresignedUrlResponse(BaseModel):
    """Response for presigned URL endpoint."""
    url: str
    expires_in: int


# Document processing configuration
DOC_PROCESSING_URL = os.getenv("DOC_PROCESSING_URL", "http://localhost:8090/api/process-s3-document")


def trigger_document_processing(s3_key: str, bucket_name: str):
    """
    Trigger document processing in the background.

    Args:
        s3_key: S3 object key
        bucket_name: S3 bucket name
    """
    try:
        response = requests.post(
            DOC_PROCESSING_URL,
            json={"s3_key": s3_key, "bucket": bucket_name},
            timeout=120.0
        )
        if response.status_code == 200:
            result = response.json()
            logger.info(f"Document processing triggered for {s3_key}: {result.get('record_id', 'Unknown')}")
        else:
            logger.error(f"Document processing failed for {s3_key}: {response.status_code}")
    except Exception as e:
        logger.error(f"Error triggering document processing for {s3_key}: {e}")


@app.get("/health")
async def health_check() -> dict:
    """Health check endpoint."""
    return {
        "status": "healthy",
        "service": "s3-doc-management",
        "bucket": s3_service.bucket_name,
        "region": s3_service.region_name
    }


@app.get("/api/s3/files", response_model=FileListResponse)
async def list_files(
    sort: Literal["name", "date", "size"] = Query("date", description="Sort by field"),
    order: Literal["asc", "desc"] = Query("desc", description="Sort order"),
    prefix: str = Query("", description="Filter by key prefix")
) -> FileListResponse:
    """
    List all files in S3 bucket.

    Args:
        sort: Field to sort by (name, date, size)
        order: Sort order (asc, desc)
        prefix: Filter by key prefix (folder path)

    Returns:
        FileListResponse with list of files
    """
    try:
        files = s3_service.list_files(prefix=prefix)

        # Apply sorting
        if sort == "name":
            files.sort(key=lambda f: f['filename'], reverse=(order == "desc"))
        elif sort == "date":
            files.sort(key=lambda f: f['lastModified'], reverse=(order == "desc"))
        elif sort == "size":
            files.sort(key=lambda f: f['size'], reverse=(order == "desc"))

        return FileListResponse(
            files=[S3FileMetadata(**f) for f in files],
            count=len(files)
        )

    except Exception as e:
        logger.error(f"Error listing files: {e}")
        raise HTTPException(status_code=500, detail=str(e))


@app.post("/api/s3/upload", response_model=FileUploadResponse)
async def upload_file(
    background_tasks: BackgroundTasks,
    file: UploadFile = File(...)
) -> FileUploadResponse:
    """
    Upload file to S3 bucket and trigger document processing.

    Args:
        background_tasks: FastAPI background tasks
        file: File to upload

    Returns:
        FileUploadResponse with uploaded file metadata
    """
    if not file.filename:
        raise HTTPException(status_code=400, detail="No filename provided")

    try:
        # Read file content
        content = await file.read()
        file_obj = BytesIO(content)

        # Generate S3 key (add timestamp to avoid collisions)
        from datetime import datetime
        timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
        key = f"uploads/{timestamp}_{file.filename}"

        # Upload to S3
        file_metadata = s3_service.upload_file(
            file_obj=file_obj,
            key=key,
            content_type=file.content_type or 'application/octet-stream',
            metadata={
                'original_filename': file.filename,
                'upload_timestamp': timestamp
            }
        )

        # Trigger document processing in background (for image/PDF files only)
        if file.content_type and file.content_type.startswith(('image/', 'application/pdf')):
            background_tasks.add_task(
                trigger_document_processing,
                key,
                s3_service.bucket_name
            )
            logger.info(f"Queued document processing for {key}")

        return FileUploadResponse(
            success=True,
            file=S3FileMetadata(**file_metadata)
        )

    except Exception as e:
        logger.error(f"Error uploading file {file.filename}: {e}")
        raise HTTPException(status_code=500, detail=str(e))


@app.get("/api/s3/download/{key:path}")
async def download_file(key: str) -> StreamingResponse:
    """
    Download file from S3 bucket.

    Args:
        key: S3 object key

    Returns:
        StreamingResponse with file content
    """
    try:
        # Check if file exists
        if not s3_service.file_exists(key):
            raise HTTPException(status_code=404, detail=f"File not found: {key}")

        # Get file metadata
        metadata = s3_service.get_file_metadata(key)

        # Download file
        content = s3_service.download_file(key)

        # Return as streaming response
        return StreamingResponse(
            BytesIO(content),
            media_type=metadata['contentType'],
            headers={
                'Content-Disposition': f'attachment; filename="{metadata["filename"]}"',
                'Content-Length': str(len(content))
            }
        )

    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Error downloading file {key}: {e}")
        raise HTTPException(status_code=500, detail=str(e))


@app.delete("/api/s3/delete/{key:path}", response_model=FileDeleteResponse)
async def delete_file(key: str) -> FileDeleteResponse:
    """
    Delete file from S3 bucket.

    Args:
        key: S3 object key

    Returns:
        FileDeleteResponse with success message
    """
    try:
        # Check if file exists
        if not s3_service.file_exists(key):
            raise HTTPException(status_code=404, detail=f"File not found: {key}")

        # Delete file
        s3_service.delete_file(key)

        return FileDeleteResponse(
            success=True,
            message=f"File deleted successfully: {key}"
        )

    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Error deleting file {key}: {e}")
        raise HTTPException(status_code=500, detail=str(e))


@app.get("/api/s3/presigned/{key:path}", response_model=PresignedUrlResponse)
async def get_presigned_url(
    key: str,
    expires: int = Query(3600, description="URL expiration in seconds", ge=60, le=604800)
) -> PresignedUrlResponse:
    """
    Get presigned URL for file.

    Args:
        key: S3 object key
        expires: URL expiration in seconds (60-604800)

    Returns:
        PresignedUrlResponse with presigned URL
    """
    try:
        # Check if file exists
        if not s3_service.file_exists(key):
            raise HTTPException(status_code=404, detail=f"File not found: {key}")

        # Generate presigned URL
        url = s3_service.get_presigned_url(key, expires_in=expires)

        return PresignedUrlResponse(
            url=url,
            expires_in=expires
        )

    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Error generating presigned URL for {key}: {e}")
        raise HTTPException(status_code=500, detail=str(e))


@app.get("/api/s3/metadata/{key:path}", response_model=S3FileMetadata)
async def get_file_metadata(key: str) -> S3FileMetadata:
    """
    Get file metadata from S3.

    Args:
        key: S3 object key

    Returns:
        S3FileMetadata
    """
    try:
        # Check if file exists
        if not s3_service.file_exists(key):
            raise HTTPException(status_code=404, detail=f"File not found: {key}")

        # Get metadata
        metadata = s3_service.get_file_metadata(key)

        return S3FileMetadata(**metadata)

    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Error getting metadata for {key}: {e}")
        raise HTTPException(status_code=500, detail=str(e))


if __name__ == "__main__":
    import uvicorn

    port = int(os.getenv("PORT", 8081))
    uvicorn.run(
        "src.web_server:app",
        host="0.0.0.0",
        port=port,
        reload=True,
        log_level="info"
    )
