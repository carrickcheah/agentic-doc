"""FastAPI web server for document processing microservice.

Provides bulk document upload and processing with real-time SSE progress streaming.
"""

import asyncio
import json
import os
import sys
import tempfile
from pathlib import Path
from typing import List

from fastapi import FastAPI, HTTPException, UploadFile, File
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import StreamingResponse
from pydantic import BaseModel

# Add src to path
sys.path.insert(0, str(Path(__file__).parent))

from src.agents.document_agent import DocumentAgent
from src.agents.database_agent import DatabaseAgent
from src.config import settings

# Request model for S3 document processing
class S3DocumentRequest(BaseModel):
    s3_key: str
    bucket: str

# Initialize FastAPI app
app = FastAPI(
    title="Document Processing Microservice",
    description="Bulk document processing with Claude Agent SDK",
    version="1.0.0"
)

# Enable CORS for AI Admin frontend
app.add_middleware(
    CORSMiddleware,
    allow_origins=[
        "http://localhost:3030",  # AI Admin frontend
        "http://localhost:5173",  # Vite default dev port
    ],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


# Removed helper functions - S3 processing happens in endpoint directly


@app.post("/api/process-s3-document")
async def process_s3_document(request: S3DocumentRequest):
    """Process a document from S3 (called by Lambda).

    Args:
        request: S3 document location (bucket and key)

    Returns:
        dict: Processing result with success/error status

    Raises:
        HTTPException: If processing fails
    """
    import boto3
    from botocore.exceptions import ClientError

    print(f"[S3 PROCESSOR] Processing S3 file: {request.s3_key}")

    try:
        # Download from S3
        s3_client = boto3.client('s3', region_name='ap-southeast-2')

        file_ext = Path(request.s3_key).suffix
        with tempfile.NamedTemporaryFile(delete=False, suffix=file_ext) as tmp:
            print(f"[S3 PROCESSOR] Downloading to: {tmp.name}")
            s3_client.download_fileobj(request.bucket, request.s3_key, tmp)
            temp_path = tmp.name

        # Initialize agents
        document_agent = DocumentAgent()
        database_agent = DatabaseAgent()

        await document_agent.connect()
        await database_agent.connect()

        # Extract data
        print(f"[S3 PROCESSOR] Extracting data with Document Agent...")
        import time
        start_time = time.time()

        extracted = await document_agent.extract(temp_path)

        # Process with database agent
        print(f"[S3 PROCESSOR] Extraction complete. Processing with Database Agent...")
        db_result = await database_agent.process_document(extracted)

        # Calculate processing time
        processing_time_ms = int((time.time() - start_time) * 1000)

        # Log processing to database
        filename = Path(request.s3_key).name
        database_agent._log_processing(
            s3_key=request.s3_key,
            filename=filename,
            extracted_data=extracted,
            db_result=db_result,
            processing_time_ms=processing_time_ms,
            tokens_used=extracted.get('tokens_used'),
            cost=extracted.get('cost')
        )

        # Cleanup
        await document_agent.disconnect()
        await database_agent.disconnect()

        try:
            os.unlink(temp_path)
            print(f"[S3 PROCESSOR] Cleaned up temp file")
        except Exception:
            pass

        if not db_result.get("success"):
            raise HTTPException(
                status_code=422,
                detail=f"Database save failed: {db_result.get('error', 'Unknown error')}. Suggestion: {db_result.get('suggestion', 'N/A')}"
            )

        return {
            "success": True,
            "document_type": db_result.get("document_type"),
            "record_id": db_result.get("record_id"),
            "message": db_result.get("message"),
            "status": db_result.get("status"),
            "fuzzy_matches": db_result.get("fuzzy_matches", []),
            "s3_key": request.s3_key
        }

    except ClientError as e:
        print(f"[S3 PROCESSOR] S3 error: {e}")
        raise HTTPException(status_code=500, detail=f"S3 error: {str(e)}")
    except Exception as e:
        print(f"[S3 PROCESSOR] ERROR: {e}")
        raise HTTPException(status_code=500, detail=f"Unexpected error: {str(e)}")


@app.get("/api/processing-logs")
async def get_processing_logs(
    status: str = None,
    limit: int = 50,
    offset: int = 0
):
    """Get document processing audit logs.

    Args:
        status: Filter by status (P/S/W/F) - optional
        limit: Max records to return (default 50, max 200)
        offset: Number of records to skip (default 0)

    Returns:
        List of processing log entries with details
    """
    import pymysql
    from src.config.settings import settings

    try:
        # Connect to database
        conn = pymysql.connect(
            host=settings.db_host,
            port=settings.db_port,
            user=settings.db_user,
            password=settings.db_password,
            database=settings.db_name,
            cursorclass=pymysql.cursors.DictCursor
        )

        try:
            cursor = conn.cursor()

            # Build query with optional status filter
            query = """
                SELECT
                    LogId_i as log_id,
                    S3Key_v as s3_key,
                    Filename_v as filename,
                    UploadedAt_dt as uploaded_at,
                    ProcessedAt_dt as processed_at,
                    Status_c as status,
                    DocumentType_v as document_type,
                    RecordId_v as record_id,
                    Confidence_f as confidence,
                    ErrorMessage_t as error_message,
                    FuzzyMatches_j as fuzzy_matches,
                    ProcessingTime_i as processing_time_ms,
                    TokensUsed_i as tokens_used,
                    Cost_d as cost
                FROM tbl_document_processing_log
            """

            params = []

            if status:
                query += " WHERE Status_c = %s"
                params.append(status)

            query += " ORDER BY LogId_i DESC LIMIT %s OFFSET %s"
            params.extend([min(limit, 200), offset])

            cursor.execute(query, params)
            logs = cursor.fetchall()

            # Parse JSON fields
            for log in logs:
                if log.get('fuzzy_matches'):
                    try:
                        log['fuzzy_matches'] = json.loads(log['fuzzy_matches'])
                    except:
                        log['fuzzy_matches'] = []

            # Get total count
            count_query = "SELECT COUNT(*) as total FROM tbl_document_processing_log"
            if status:
                count_query += " WHERE Status_c = %s"
                cursor.execute(count_query, [status])
            else:
                cursor.execute(count_query)

            total = cursor.fetchone()['total']

            return {
                "success": True,
                "logs": logs,
                "total": total,
                "offset": offset,
                "limit": limit
            }

        finally:
            conn.close()

    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Database error: {str(e)}")


@app.delete("/api/processing-logs")
async def clear_processing_logs():
    """Clear all document processing audit logs.

    Returns:
        dict: Number of deleted records
    """
    import pymysql
    from src.config.settings import settings

    try:
        # Connect to database
        conn = pymysql.connect(
            host=settings.db_host,
            port=settings.db_port,
            user=settings.db_user,
            password=settings.db_password,
            database=settings.db_name,
            cursorclass=pymysql.cursors.DictCursor
        )

        try:
            cursor = conn.cursor()

            # Count records before deletion
            cursor.execute("SELECT COUNT(*) as total FROM tbl_document_processing_log")
            count = cursor.fetchone()['total']

            # Delete all logs
            cursor.execute("DELETE FROM tbl_document_processing_log")
            conn.commit()

            return {
                "success": True,
                "deleted_count": count,
                "message": f"Successfully deleted {count} processing log entries"
            }

        finally:
            conn.close()

    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Database error: {str(e)}")


@app.get("/health")
async def health_check():
    """Health check endpoint.

    Returns:
        dict: Service health status
    """
    return {
        "status": "healthy",
        "service": "document-processing",
        "version": "1.0.0"
    }


@app.get("/")
async def root():
    """Root endpoint with service information.

    Returns:
        dict: Service information
    """
    return {
        "service": "Document Processing Microservice",
        "version": "1.0.0",
        "endpoints": {
            "upload": "POST /upload-documents",
            "health": "GET /health"
        }
    }


if __name__ == "__main__":
    import uvicorn
    uvicorn.run(app, host="0.0.0.0", port=settings.PORT)
