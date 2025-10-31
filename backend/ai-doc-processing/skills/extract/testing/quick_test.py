"""Quick test script for document extraction - accepts image path as argument."""

import asyncio
import json
import sys
from pathlib import Path

# Add processing_service to path
processing_service_path = Path(__file__).parent.parent.parent.parent / "processing_service"
sys.path.insert(0, str(processing_service_path))

from src.agents.document_agent import DocumentAgent


async def main():
    if len(sys.argv) < 2:
        print("Usage: python quick_test.py <image_path>")
        sys.exit(1)

    image_path = sys.argv[1]

    if not Path(image_path).exists():
        print(f"ERROR: File not found: {image_path}")
        sys.exit(1)

    print(f"Testing extraction on: {Path(image_path).name}")
    print("-" * 60)

    agent = DocumentAgent()
    await agent.connect()

    result = await agent.extract(image_path)

    await agent.disconnect()

    if "error" in result:
        print(f"\nERROR: {result['error']}")
        if "raw_response" in result:
            print(f"\nRaw response preview:")
            print(result["raw_response"][:500])
        sys.exit(1)

    print("\nExtraction Result:")
    print(json.dumps(result, indent=2, ensure_ascii=False))

    print(f"\nConfidence: {result.get('confidence', 0)}")
    print(f"Document Type: {result.get('document_type_hint', 'unknown')}")


if __name__ == "__main__":
    asyncio.run(main())
