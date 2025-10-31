"""Document Agent - Vision-based document extraction specialist.

This agent uses Claude's Vision API to extract structured data from
document images (PDF, PNG, JPEG). It performs NO classification decisions -
only pure extraction. The Database Agent handles verification and classification.
"""

import base64
import json
from pathlib import Path
from typing import Optional, Dict, Any
from anthropic import Anthropic
from pdf2image import convert_from_path
from PIL import Image
import io


class DocumentAgent:
    """Agent specialized in extracting data from document images.

    Responsibility: Extract raw data only, NO classification decisions.
    The Database Agent will handle verification and final classification.

    Example:
        >>> agent = DocumentAgent()
        >>> await agent.connect()
        >>> result = await agent.extract("/tmp/invoice.pdf")
        >>> print(result['extracted_fields']['issuer'])
        "Dell Malaysia Sdn Bhd"
    """

    def __init__(self):
        """Initialize Document Agent."""
        self.client: Optional[Anthropic] = None
        self._extraction_skill: Optional[str] = None
        self._model = "claude-haiku-4-5"

    def _load_extraction_skill(self) -> str:
        """Load extraction instructions from skills/extract/SKILL.md.

        Uses progressive disclosure pattern - skill content is loaded once
        and cached for the session.

        Returns:
            Skill content as string
        """
        if self._extraction_skill is None:
            from ..config import BACKEND_PATH
            skill_path = Path(BACKEND_PATH) / "skills" / "extract" / "SKILL.md"

            if not skill_path.exists():
                raise FileNotFoundError(
                    f"Extraction skill not found at {skill_path}. "
                    "Please ensure skills/extract/SKILL.md exists."
                )

            self._extraction_skill = skill_path.read_text()
            print(f"[DOCUMENT AGENT] Loaded extraction skill from {skill_path.name}")

        return self._extraction_skill

    async def connect(self):
        """Connect the agent client."""
        if not self.client:
            from ..config.settings import settings
            self.client = Anthropic(api_key=settings.anthropic_api_key)
            print("[DOCUMENT AGENT] Connected successfully")

    async def extract(self, file_path: str) -> Dict[str, Any]:
        """Extract data from document image/PDF using Vision API.

        Args:
            file_path: Absolute path to PDF/PNG/JPEG file

        Returns:
            SUCCESS:
            {
                "extracted_fields": {
                    "issuer": "Dell Malaysia Sdn Bhd",
                    "recipient": "Carrickc Emart Sdn Bhd",
                    ...
                },
                "document_type_hint": "invoice",
                "confidence": 0.95
            }

            FAILURE:
            {
                "error": "Error description",
                "extracted_fields": None
            }
        """
        if not self.client:
            await self.connect()

        # Validate file exists
        if not Path(file_path).exists():
            return {
                "error": f"File not found: {file_path}",
                "extracted_fields": None
            }

        # Handle PDF conversion to image (Claude Vision doesn't support PDF directly)
        file_ext = Path(file_path).suffix.lower()
        if file_ext == '.pdf':
            try:
                # Convert first page of PDF to image
                images = convert_from_path(file_path, first_page=1, last_page=1, dpi=200)
                if not images:
                    return {
                        "error": "PDF has no pages",
                        "extracted_fields": None
                    }

                # Convert PIL Image to base64 JPEG
                img_buffer = io.BytesIO()
                images[0].convert('RGB').save(img_buffer, format='JPEG', quality=95)
                content = base64.b64encode(img_buffer.getvalue()).decode()
                media_type = 'image/jpeg'
                print(f"[DOCUMENT AGENT] Converted PDF to JPEG (page 1)")
            except Exception as e:
                return {
                    "error": f"Failed to convert PDF: {str(e)}",
                    "extracted_fields": None
                }
        else:
            # Read image file and encode to base64
            try:
                with open(file_path, 'rb') as f:
                    content = base64.b64encode(f.read()).decode()
                media_type = self._get_media_type(file_path)
            except Exception as e:
                return {
                    "error": f"Failed to read file: {str(e)}",
                    "extracted_fields": None
                }

        if not media_type:
            return {
                "error": f"Unsupported file type: {Path(file_path).suffix}",
                "extracted_fields": None
            }

        # Load extraction skill instructions
        extraction_prompt = self._load_extraction_skill()

        print(f"[DOCUMENT AGENT] Extracting data from: {Path(file_path).name}")

        # Use Anthropic SDK for vision (Agent SDK doesn't support vision in query() yet)
        message = self.client.messages.create(
            model=self._model,
            max_tokens=4096,
            messages=[
                {
                    "role": "user",
                    "content": [
                        {
                            "type": "image",
                            "source": {
                                "type": "base64",
                                "media_type": media_type,
                                "data": content
                            }
                        },
                        {
                            "type": "text",
                            "text": extraction_prompt
                        }
                    ]
                }
            ]
        )

        # Log token usage and cost
        usage = message.usage
        input_tokens = usage.input_tokens
        output_tokens = usage.output_tokens

        # Calculate cost (Haiku 4.5 pricing: $1/MTok input, $5/MTok output)
        input_cost = (input_tokens / 1_000_000) * 1.00
        output_cost = (output_tokens / 1_000_000) * 5.00
        total_cost = input_cost + output_cost

        print(f"[DOCUMENT AGENT] Token usage:")
        print(f"  Input: {input_tokens:,} tokens (${input_cost:.6f})")
        print(f"  Output: {output_tokens:,} tokens (${output_cost:.6f})")
        print(f"  Total cost: ${total_cost:.6f}")

        # Extract text from response
        response_text = ""
        for block in message.content:
            if block.type == "text":
                response_text += block.text

        # Parse JSON response
        try:
            if not response_text:
                return {
                    "error": "Empty response from Claude",
                    "extracted_fields": None
                }

            extracted_data = self._parse_json_response(response_text)
            print(f"[DOCUMENT AGENT] Extraction complete. Confidence: {extracted_data.get('confidence', 0)}")
            return extracted_data
        except Exception as e:
            print(f"[DOCUMENT AGENT] Parse error: {str(e)}")
            print(f"[DOCUMENT AGENT] Raw response preview: {response_text[:200]}")
            return {
                "error": f"Failed to parse extraction: {str(e)}",
                "raw_response": response_text[:1000],
                "extracted_fields": None
            }

    def _parse_json_response(self, response_text: str) -> Dict[str, Any]:
        """Parse JSON from agent response.

        Handles various formats:
        - Plain JSON
        - JSON wrapped in markdown code blocks
        - JSON with explanation text

        Args:
            response_text: Raw response from agent

        Returns:
            Parsed JSON dict

        Raises:
            json.JSONDecodeError: If no valid JSON found
        """
        # Remove markdown code blocks if present
        if "```json" in response_text:
            json_start = response_text.index("```json") + 7
            json_end = response_text.index("```", json_start)
            response_text = response_text[json_start:json_end].strip()
        elif "```" in response_text:
            json_start = response_text.index("```") + 3
            json_end = response_text.index("```", json_start)
            response_text = response_text[json_start:json_end].strip()

        # Try to find JSON object
        if "{" in response_text and "}" in response_text:
            json_start = response_text.index("{")
            json_end = response_text.rindex("}") + 1
            response_text = response_text[json_start:json_end]

        return json.loads(response_text)

    def _get_media_type(self, file_path: str) -> Optional[str]:
        """Get MIME type from file extension.

        Args:
            file_path: Path to file

        Returns:
            MIME type string or None if unsupported

        Note:
            PDFs are handled separately via conversion to JPEG
        """
        ext = Path(file_path).suffix.lower()
        media_types = {
            '.png': 'image/png',
            '.jpg': 'image/jpeg',
            '.jpeg': 'image/jpeg',
            '.gif': 'image/gif',
            '.webp': 'image/webp'
        }
        return media_types.get(ext)

    async def disconnect(self):
        """Disconnect the agent gracefully."""
        if self.client:
            print("[DOCUMENT AGENT] Disconnected")


# Module exports
__all__ = ["DocumentAgent"]
