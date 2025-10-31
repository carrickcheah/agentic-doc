# Extract Skill Testing

This directory contains testing scripts for the document extraction skill.

## Test Scripts

### 1. test_skill_loading.py

Tests that the extraction skill can be loaded correctly.

**Usage:**
```bash
cd /Users/carrickcheah/Project/root_ai/ai_admin/backend/ai-doc-processing/backend/skills/extract/testing
python test_skill_loading.py
```

**Tests:**
- Skill file exists at correct path
- SKILL.md has valid YAML frontmatter
- SKILL.md contains required sections
- DocumentAgent can load skill content

**Expected Output:**
```
==============================================================
TESTING: Extraction Skill Loading
==============================================================

Test: Skill file exists
----------------------------------------
Checking skill path: .../skills/extract/SKILL.md
SUCCESS: Skill file exists

Test: Skill content valid
----------------------------------------
SUCCESS: Skill content is valid
  - Length: 5XXX characters
  - Lines: 2XX lines

Test: Agent can load skill
----------------------------------------
BACKEND_PATH: .../ai-doc-processing/backend
SUCCESS: DocumentAgent loaded skill successfully
  - Skill length: 5XXX characters

==============================================================
RESULTS
==============================================================
  [PASS] Skill file exists
  [PASS] Skill content valid
  [PASS] Agent can load skill

All tests PASSED
```

### 2. test_document_agent.py

Tests the complete extraction pipeline with a real document.

**Prerequisites:**
- ANTHROPIC_API_KEY environment variable set
- (Optional) Test image file in testing/ folder

**Usage:**
```bash
# Without test image (will skip extraction test)
python test_document_agent.py

# With test image
python test_document_agent.py path/to/test_invoice.jpg
```

**Tests:**
- Agent initialization
- Agent connection to Claude API
- Document extraction and JSON parsing
- Field validation

**Expected Output:**
```
==============================================================
TESTING: DocumentAgent Extraction Pipeline
==============================================================

Test: Agent Initialization
----------------------------------------
SUCCESS: Agent created
  - Options model: claude-sonnet-4-5-20250929
  - Has extraction skill cache: True

Test: Agent Connection
----------------------------------------
[DOCUMENT AGENT] Connected successfully
SUCCESS: Agent connected to Claude API
SUCCESS: Agent disconnected cleanly

Test: Document Extraction
----------------------------------------
Using test image: test_invoice.jpg
[DOCUMENT AGENT] Loaded extraction skill from SKILL.md
[DOCUMENT AGENT] Extracting data from: test_invoice.jpg
SUCCESS: Extraction completed

Extraction Result:
{
  "extracted_fields": {
    "issuer": "Dell Malaysia Sdn Bhd",
    "recipient": "Carrickc Emart Sdn Bhd",
    "document_title": "TAX INVOICE",
    ...
  },
  "document_type_hint": "invoice",
  "confidence": 0.95
}

Field Validation:
  - issuer: PRESENT
  - recipient: PRESENT
  - document_title: PRESENT

Confidence: 0.95

==============================================================
RESULTS
==============================================================
  [PASS] Agent initialization
  [PASS] Agent connection
  [PASS] Document extraction

All tests PASSED
```

## Adding Test Images

To test with real documents:

1. Place test images in this directory (testing/)
2. Supported formats: .jpg, .png, .pdf
3. Run: `python test_document_agent.py path/to/image.jpg`

**Recommended test images:**
- Malaysian invoice (with SST tax)
- Purchase order
- Receipt
- Delivery order

## Environment Setup

**Required environment variables:**
```bash
export ANTHROPIC_API_KEY="your-api-key-here"
```

**Check your setup:**
```bash
echo $ANTHROPIC_API_KEY
```

## Troubleshooting

### Error: "ANTHROPIC_API_KEY not found"

**Solution:**
```bash
export ANTHROPIC_API_KEY="sk-ant-..."
```

### Error: "Skill file not found"

**Cause:** Wrong working directory

**Solution:**
```bash
# Run from testing/ directory
cd /Users/carrickcheah/Project/root_ai/ai_admin/backend/ai-doc-processing/backend/skills/extract/testing
python test_skill_loading.py
```

### Error: "No test image found"

**Cause:** No image files in testing/ folder

**Solution:**
```bash
# Add a test image to testing/ folder
cp /path/to/invoice.jpg testing/

# Or specify path explicitly
python test_document_agent.py /path/to/invoice.jpg
```

## Integration with Web Server

To test the full pipeline with web server:

```bash
# Terminal 1: Start document processing service
cd /Users/carrickcheah/Project/root_ai/ai_admin/backend/ai-doc-processing/backend/processing_service
make run

# Terminal 2: Use curl to upload document
curl -X POST http://localhost:8003/upload-documents \
  -F "files=@/path/to/invoice.pdf"
```

## Success Criteria

All tests should PASS before deploying:

- [ ] test_skill_loading.py passes
- [ ] test_document_agent.py initialization passes
- [ ] test_document_agent.py connection passes
- [ ] test_document_agent.py extraction passes with sample document
- [ ] Web server integration test successful

## Next Steps

After testing:

1. Review extraction results for accuracy
2. Add more test images for edge cases
3. Test with low-quality scans (confidence < 0.7)
4. Test with different document types (PO, DN, CN)
5. Test bulk processing via web server
