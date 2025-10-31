"""Test script for DocumentAgent with real document processing.

This script tests the complete extraction pipeline with a sample document.

Prerequisites:
    - ANTHROPIC_API_KEY environment variable set
    - Sample test image in testing/ folder

Usage:
    python test_document_agent.py [path_to_test_image.jpg]
"""

import asyncio
import json
import sys
from pathlib import Path

# Add processing_service to path
# From: skills/extract/testing/test_document_agent.py
# To: processing_service/
processing_service_path = Path(__file__).parent.parent.parent.parent / "processing_service"
sys.path.insert(0, str(processing_service_path))

# Verify path exists
if not processing_service_path.exists():
    print(f"ERROR: processing_service path not found: {processing_service_path}")
    print(f"Current file: {Path(__file__).resolve()}")
    sys.exit(1)


async def test_agent_initialization():
    """Test that DocumentAgent initializes correctly."""
    print("Test: Agent Initialization")
    print("-" * 40)

    try:
        from src.agents.document_agent import DocumentAgent

        agent = DocumentAgent()

        print(f"SUCCESS: Agent created")
        print(f"  - Model: {agent._model}")
        print(f"  - Has extraction skill cache: {agent._extraction_skill is None}")

        return True

    except Exception as e:
        print(f"ERROR: Failed to initialize agent: {e}")
        import traceback
        traceback.print_exc()
        return False


async def test_agent_connection():
    """Test that DocumentAgent can connect to Claude API."""
    print("\nTest: Agent Connection")
    print("-" * 40)

    try:
        from src.agents.document_agent import DocumentAgent

        agent = DocumentAgent()
        await agent.connect()

        print("SUCCESS: Agent connected to Claude API")

        await agent.disconnect()
        print("SUCCESS: Agent disconnected cleanly")

        return True

    except Exception as e:
        print(f"ERROR: Failed to connect: {e}")
        import traceback
        traceback.print_exc()
        return False


async def test_extraction(image_path: str = None):
    """Test extraction with a sample document image.

    Args:
        image_path: Path to test image (optional)
    """
    print("\nTest: Document Extraction")
    print("-" * 40)

    # Use provided path or look for test image in testing folder
    if image_path:
        test_image = Path(image_path)
    else:
        # Look for any image in testing folder
        testing_dir = Path(__file__).parent
        test_images = list(testing_dir.glob("*.jpg")) + list(testing_dir.glob("*.png")) + list(testing_dir.glob("*.pdf"))

        if not test_images:
            print("SKIP: No test image found in testing/ folder")
            print("  To test extraction, provide a test image:")
            print("  python test_document_agent.py path/to/invoice.jpg")
            return None

        test_image = test_images[0]

    if not test_image.exists():
        print(f"ERROR: Test image not found: {test_image}")
        return False

    print(f"Using test image: {test_image.name}")

    try:
        from src.agents.document_agent import DocumentAgent

        agent = DocumentAgent()
        await agent.connect()

        print("Extracting data from document...")
        result = await agent.extract(str(test_image))

        await agent.disconnect()

        # Check result structure
        if "error" in result:
            print(f"ERROR: Extraction failed: {result['error']}")
            return False

        if "extracted_fields" not in result:
            print("ERROR: Result missing 'extracted_fields'")
            return False

        print("SUCCESS: Extraction completed")
        print("\nExtraction Result:")
        print(json.dumps(result, indent=2))

        # Validate key fields
        fields = result.get("extracted_fields", {})
        required_fields = ["issuer", "recipient", "document_title"]

        print("\nField Validation:")
        for field in required_fields:
            value = fields.get(field)
            status = "PRESENT" if value else "MISSING"
            print(f"  - {field}: {status}")

        confidence = result.get("confidence", 0)
        print(f"\nConfidence: {confidence}")

        return True

    except Exception as e:
        print(f"ERROR: Extraction test failed: {e}")
        import traceback
        traceback.print_exc()
        return False


async def main():
    """Run all tests."""
    print("=" * 60)
    print("TESTING: DocumentAgent Extraction Pipeline")
    print("=" * 60)
    print()

    # Get test image path from command line if provided
    test_image = sys.argv[1] if len(sys.argv) > 1 else None

    tests = [
        ("Agent initialization", test_agent_initialization()),
        ("Agent connection", test_agent_connection()),
        ("Document extraction", test_extraction(test_image)),
    ]

    results = []
    for test_name, test_coro in tests:
        result = await test_coro
        results.append((test_name, result))

    print("\n" + "=" * 60)
    print("RESULTS")
    print("=" * 60)

    for test_name, result in results:
        if result is None:
            status = "SKIP"
        elif result:
            status = "PASS"
        else:
            status = "FAIL"
        print(f"  [{status}] {test_name}")

    # Filter out skipped tests
    non_skipped = [(name, res) for name, res in results if res is not None]
    all_passed = all(result for _, result in non_skipped) if non_skipped else False

    print()
    if all_passed:
        print("All tests PASSED")
        return 0
    else:
        print("Some tests FAILED")
        return 1


if __name__ == "__main__":
    exit_code = asyncio.run(main())
    sys.exit(exit_code)
