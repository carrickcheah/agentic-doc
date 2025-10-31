"""Test script for verifying extraction skill loading.

This script tests that the extraction skill can be loaded correctly
without running the full agent pipeline.

Usage:
    python test_skill_loading.py
"""

import sys
from pathlib import Path

# Add processing_service to path
processing_service_path = Path(__file__).parent.parent.parent.parent.parent / "processing_service"
sys.path.insert(0, str(processing_service_path))

def test_skill_exists():
    """Test that SKILL.md exists in the correct location."""
    skill_path = Path(__file__).parent.parent / "SKILL.md"

    print(f"Checking skill path: {skill_path}")

    if not skill_path.exists():
        print(f"ERROR: Skill file not found at {skill_path}")
        return False

    print(f"SUCCESS: Skill file exists")
    return True


def test_skill_content():
    """Test that SKILL.md has required YAML frontmatter and content."""
    skill_path = Path(__file__).parent.parent / "SKILL.md"
    content = skill_path.read_text()

    # Check YAML frontmatter
    if not content.startswith("---"):
        print("ERROR: SKILL.md missing YAML frontmatter")
        return False

    # Check required fields
    required_fields = ["name:", "description:"]
    for field in required_fields:
        if field not in content:
            print(f"ERROR: SKILL.md missing required field: {field}")
            return False

    # Check essential sections
    essential_sections = [
        "# Document Data Extraction",
        "## Overview",
        "## Complete Output Schema",
        "## Extraction Rules"
    ]

    for section in essential_sections:
        if section not in content:
            print(f"ERROR: SKILL.md missing essential section: {section}")
            return False

    print(f"SUCCESS: Skill content is valid")
    print(f"  - Length: {len(content)} characters")
    print(f"  - Lines: {len(content.splitlines())} lines")
    return True


def test_skill_loading_from_agent():
    """Test that DocumentAgent can load the skill."""
    try:
        from src.agents.document_agent import DocumentAgent
        from src.config import BACKEND_PATH

        print(f"BACKEND_PATH: {BACKEND_PATH}")

        # Create agent instance
        agent = DocumentAgent()

        # Try to load skill
        skill_content = agent._load_extraction_skill()

        if not skill_content:
            print("ERROR: Skill content is empty")
            return False

        if "extract-document-data" not in skill_content:
            print("ERROR: Skill content doesn't contain expected name")
            return False

        print("SUCCESS: DocumentAgent loaded skill successfully")
        print(f"  - Skill length: {len(skill_content)} characters")
        return True

    except Exception as e:
        print(f"ERROR: Failed to load skill from DocumentAgent: {e}")
        import traceback
        traceback.print_exc()
        return False


def main():
    """Run all tests."""
    print("=" * 60)
    print("TESTING: Extraction Skill Loading")
    print("=" * 60)
    print()

    tests = [
        ("Skill file exists", test_skill_exists),
        ("Skill content valid", test_skill_content),
        ("Agent can load skill", test_skill_loading_from_agent),
    ]

    results = []
    for test_name, test_func in tests:
        print(f"\nTest: {test_name}")
        print("-" * 40)
        result = test_func()
        results.append((test_name, result))
        print()

    print("=" * 60)
    print("RESULTS")
    print("=" * 60)

    for test_name, result in results:
        status = "PASS" if result else "FAIL"
        print(f"  [{status}] {test_name}")

    all_passed = all(result for _, result in results)

    print()
    if all_passed:
        print("All tests PASSED")
        return 0
    else:
        print("Some tests FAILED")
        return 1


if __name__ == "__main__":
    sys.exit(main())
