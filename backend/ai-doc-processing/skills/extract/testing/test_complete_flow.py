"""Test complete Document Agent → Database Agent flow.

This script tests the end-to-end document processing pipeline with
real document extraction and database operations.

Prerequisites:
    - ANTHROPIC_API_KEY environment variable set
    - MariaDB running with carrickc database
    - document_metadata and document_processing_status tables created

Usage:
    python test_complete_flow.py <path_to_document>
"""

import asyncio
import json
import sys
from pathlib import Path

# Add processing_service to path
processing_service_path = Path(__file__).parent.parent.parent.parent / "processing_service"
sys.path.insert(0, str(processing_service_path))

from src.agents.document_agent import DocumentAgent
from src.agents.database_agent import DatabaseAgent


async def test_complete_flow(document_path: str):
    """Test complete Document Agent → Database Agent flow.

    Args:
        document_path: Path to document image/PDF
    """
    print("=" * 80)
    print("TESTING: Complete Document Processing Flow")
    print("=" * 80)
    print()

    if not Path(document_path).exists():
        print(f"ERROR: Document not found: {document_path}")
        return 1

    document_name = Path(document_path).name
    print(f"Processing document: {document_name}")
    print("-" * 80)

    # Step 1: Document Agent - Extract data
    print("\n[STEP 1] Document Agent - Extraction")
    print("-" * 80)

    doc_agent = DocumentAgent()
    await doc_agent.connect()

    extraction_result = await doc_agent.extract(document_path)
    await doc_agent.disconnect()

    if "error" in extraction_result:
        print(f"\nERROR: Extraction failed")
        print(f"  Error: {extraction_result['error']}")
        return 1

    print("\nExtraction Result:")
    print(f"  Confidence: {extraction_result.get('confidence', 0)}")
    print(f"  Document Type Hint: {extraction_result.get('document_type_hint', 'unknown')}")
    print(f"  Issuer: {extraction_result['extracted_fields'].get('issuer')}")
    print(f"  Recipient: {extraction_result['extracted_fields'].get('recipient')}")
    print(f"  Total: {extraction_result['extracted_fields'].get('grand_total')}")

    # Step 2: Database Agent - Classification, Metadata, DB Storage
    print("\n[STEP 2] Database Agent - Processing")
    print("-" * 80)

    db_agent = DatabaseAgent()
    await db_agent.connect()

    processing_result = await db_agent.process(
        extraction_result=extraction_result,
        document_name=document_name,
        s3_url=None,  # No S3 for testing
        uploaded_by_user_id=None  # No user for testing
    )

    await db_agent.disconnect()

    # Step 3: Check Results
    print("\n[STEP 3] Processing Result")
    print("-" * 80)

    if processing_result.get("success"):
        print("\nSUCCESS: Document processing completed")
        print(f"  Metadata ID: {processing_result.get('metadata_id')}")
        print(f"  Document Type: {processing_result.get('document_type')}")
        print(f"  Created Record ID: {processing_result.get('created_record_id')}")
        print(f"  Status: {processing_result.get('status')}")
        print(f"  Confidence: {processing_result.get('confidence')}")

        # Show matched entities
        matched = processing_result.get("matched_entities", {})
        print(f"\n  Matched Entities:")
        if matched.get("supplier_name"):
            print(f"    Supplier: {matched['supplier_name']}")
        print(f"    Products: {len(matched.get('products', []))} items")

        return 0
    else:
        print("\nERROR: Document processing failed")
        print(f"  Error: {processing_result.get('error')}")
        print(f"  Metadata ID: {processing_result.get('metadata_id')}")
        print(f"  Status: {processing_result.get('status')}")
        return 1


async def verify_database_records(metadata_id: str):
    """Verify that records were created in database tables.

    Args:
        metadata_id: Metadata UUID to look up
    """
    from src.utils.db_helper import get_db_connection

    print("\n[VERIFICATION] Checking database records")
    print("-" * 80)

    conn = get_db_connection()
    cursor = conn.cursor()

    try:
        # Check document_metadata
        cursor.execute(
            "SELECT document_name, document_type, confidence_score, summary FROM document_metadata WHERE metadata_id = %s",
            (metadata_id,)
        )
        metadata_row = cursor.fetchone()

        if metadata_row:
            print("\nDocument Metadata:")
            print(f"  Document Name: {metadata_row[0]}")
            print(f"  Document Type: {metadata_row[1]}")
            print(f"  Confidence: {metadata_row[2]}")
            print(f"  Summary: {metadata_row[3][:100]}...")
        else:
            print("ERROR: No metadata record found")

        # Check document_processing_status
        cursor.execute(
            "SELECT status, created_record_id, error_message FROM document_processing_status WHERE metadata_id = %s",
            (metadata_id,)
        )
        status_row = cursor.fetchone()

        if status_row:
            print("\nProcessing Status:")
            print(f"  Status: {status_row[0]}")
            print(f"  Created Record ID: {status_row[1]}")
            if status_row[2]:
                print(f"  Error: {status_row[2]}")
        else:
            print("ERROR: No status record found")

    finally:
        cursor.close()
        conn.close()


async def main():
    """Main test runner."""
    if len(sys.argv) < 2:
        print("Usage: python test_complete_flow.py <path_to_document>")
        print()
        print("Example:")
        print("  python test_complete_flow.py fixtures/sample_invoice.pdf")
        return 1

    document_path = sys.argv[1]

    exit_code = await test_complete_flow(document_path)

    print("\n" + "=" * 80)
    if exit_code == 0:
        print("TEST PASSED")
    else:
        print("TEST FAILED")
    print("=" * 80)

    return exit_code


if __name__ == "__main__":
    exit_code = asyncio.run(main())
    sys.exit(exit_code)
