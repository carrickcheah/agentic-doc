#!/usr/bin/env python3
"""Test script to debug Document Agent extraction issue."""

import asyncio
import sys
from pathlib import Path

# Add src to path
sys.path.insert(0, str(Path(__file__).parent))

from src.agents.document_agent import DocumentAgent


async def test_extraction():
    """Test extraction on the problematic PDF."""
    pdf_path = "/Users/carrickcheah/Desktop/testing/invoice_1_ABC_Superstore_corrected.pdf"

    print("=" * 80)
    print("DOCUMENT AGENT EXTRACTION TEST")
    print("=" * 80)
    print(f"\nTesting file: {pdf_path}\n")

    # Initialize agent
    agent = DocumentAgent()
    await agent.connect()

    # Extract data
    print("Starting extraction...")
    result = await agent.extract(pdf_path)

    # Display results
    print("\n" + "=" * 80)
    print("EXTRACTION RESULT")
    print("=" * 80)

    import json
    print(json.dumps(result, indent=2))

    # Check for issues
    print("\n" + "=" * 80)
    print("DIAGNOSTIC CHECKS")
    print("=" * 80)

    if result.get("error"):
        print(f"ERROR: {result['error']}")
        if result.get("raw_response"):
            print(f"\nRaw Response Preview:\n{result['raw_response'][:500]}")

    if result.get("extracted_fields"):
        fields = result["extracted_fields"]
        print(f"SUCCESS: Extracted {len(fields)} fields")
        print(f"  - Issuer: {fields.get('issuer')}")
        print(f"  - Recipient: {fields.get('recipient')}")
        print(f"  - Document Type Hint: {result.get('document_type_hint')}")
        print(f"  - Confidence: {result.get('confidence')}")
    else:
        print("FAILURE: No extracted_fields found")

    await agent.disconnect()


if __name__ == "__main__":
    asyncio.run(test_extraction())
