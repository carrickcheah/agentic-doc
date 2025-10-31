"""LFM2-Vision Agent - Vision-based document extraction specialist.

This agent uses Liquid AI's LFM2-VL-1.6B vision-language model to extract
structured data directly from document images. No OCR required - the model
processes images natively like Claude Vision.

Purpose-built for extracting invoice details into structured JSON.
"""

import json
import re
import time
from pathlib import Path
from typing import Optional, Dict, Any

import torch
from PIL import Image
from transformers import AutoProcessor, AutoModelForImageTextToText


class LFM2VisionAgent:
    """Agent specialized in extracting structured data from document images.

    Uses LFM2-VL-1.6B vision-language model to process images directly.
    Optimized for M4 Pro Metal acceleration.

    Responsibility: Extract raw data from document images using schema-guided generation.
    The Database Agent will handle verification and final classification.

    Example:
        >>> agent = LFM2VisionAgent()
        >>> await agent.connect()
        >>> result = await agent.extract("/tmp/invoice.pdf")
        >>> print(result['extracted_fields']['issuer'])
        "CUUN SENG"
    """

    def __init__(self, use_finetuned: bool = True):
        """Initialize LFM2-Vision Agent.

        Args:
            use_finetuned: If True, use fine-tuned model. If False, use base model.

        Raises:
            FileNotFoundError: If use_finetuned=True but fine-tuned model not found.
        """
        self.model: Optional[AutoModelForImageTextToText] = None
        self.processor: Optional[AutoProcessor] = None

        # Determine model path based on fine-tuning preference
        if use_finetuned:
            # Fine-tuned model location
            # Path from: processing_service/src/agents/lfm2_vision_agent.py
            # To: fine_tuning/lfm2_finetuned
            finetuned_path = Path(__file__).parent.parent.parent.parent / "fine_tuning" / "lfm2_finetuned"
            if finetuned_path.exists():
                self._model_id = str(finetuned_path)
                print(f"[LFM2-VISION] Using fine-tuned model from: {finetuned_path}")
            else:
                raise FileNotFoundError(
                    f"Fine-tuned model not found at: {finetuned_path}\n"
                    f"Please ensure the model has been downloaded from Modal:\n"
                    f"  cd {Path(__file__).parent.parent.parent.parent.parent / 'fine_tuning'}\n"
                    f"  uv run modal volume get lfm2-training lfm2_finetuned .\n"
                    f"Or use base model: LFM2VisionAgent(use_finetuned=False)"
                )
        else:
            self._model_id = "LiquidAI/LFM2-VL-1.6B"

        self._extraction_skill: Optional[str] = None
        self._device = None

    def _build_extraction_prompt(self) -> str:
        """Build simple extraction prompt.

        LFM2-Vision is a small model (1.6B) that can't handle complex prompts.
        Keep instructions minimal and direct.

        Returns:
            Simple extraction prompt
        """
        prompt = """Extract document data as JSON with this schema:

{
  "extracted_fields": {
    "issuer": "company name at top",
    "recipient": "customer name",
    "document_title": "exact document title",
    "document_number": "invoice/DO number",
    "date": "YYYY-MM-DD",
    "grand_total": number,
    "items": [{"description": "item name", "quantity": 0, "unit_price": 0, "total": 0}]
  },
  "document_type_hint": "invoice|purchase_order|delivery_order",
  "confidence": 0.9
}

Return ONLY valid JSON."""

        return prompt

    async def connect(self):
        """Connect the agent and load model with Metal acceleration."""
        if not self.model:
            print(f"[LFM2-VISION] Loading model: {self._model_id}")
            print("[LFM2-VISION] This will download ~3.5GB on first run...")

            # Detect device (M4 Pro will use MPS - Metal Performance Shaders)
            if torch.backends.mps.is_available():
                self._device = "mps"
                print("[LFM2-VISION] Using Metal (M4 GPU) acceleration")
            elif torch.cuda.is_available():
                self._device = "cuda"
                print("[LFM2-VISION] Using CUDA (NVIDIA GPU) acceleration")
            else:
                self._device = "cpu"
                print("[LFM2-VISION] Using CPU (no GPU acceleration)")

            # Load processor (handles both image and text)
            self.processor = AutoProcessor.from_pretrained(self._model_id)

            # Load model with device map
            self.model = AutoModelForImageTextToText.from_pretrained(
                self._model_id,
                dtype=torch.bfloat16,
                device_map=self._device,
                low_cpu_mem_usage=True
            )

            print(f"[LFM2-VISION] Model loaded on {self._device}")
            print("[LFM2-VISION] Connected successfully")

    async def extract(self, file_path: str) -> Dict[str, Any]:
        """Extract data from document image using LFM2-VL-1.6B.

        Args:
            file_path: Absolute path to PDF/PNG/JPEG file

        Returns:
            SUCCESS:
            {
                "extracted_fields": {
                    "issuer": "CUUN SENG",
                    "recipient": "Carrickc Emart Sdn Bhd",
                    ...
                },
                "document_type_hint": "invoice",
                "confidence": 0.95,
                "metadata": {
                    "model": "LFM2-VL-1.6B",
                    "inference_time_ms": 650,
                    ...
                }
            }

            FAILURE:
            {
                "error": "Error description",
                "extracted_fields": None
            }
        """
        if not self.model:
            await self.connect()

        # Validate file exists
        if not Path(file_path).exists():
            return {
                "error": f"File not found: {file_path}",
                "extracted_fields": None
            }

        overall_start = time.time()

        # Step 1: Load image
        try:
            print(f"[LFM2-VISION] Processing image: {Path(file_path).name}")

            # Convert PDF to image if needed
            file_ext = Path(file_path).suffix.lower()
            if file_ext == '.pdf':
                from pdf2image import convert_from_path
                print("[LFM2-VISION] Converting PDF to image...")
                images = convert_from_path(file_path, dpi=300)
                if not images:
                    return {
                        "error": "Failed to convert PDF to image",
                        "extracted_fields": None
                    }
                image = images[0]  # Process first page only
            else:
                # Load image directly
                image = Image.open(file_path)

            # Convert to RGB if needed
            if image.mode not in ('RGB', 'L'):
                image = image.convert('RGB')

            print(f"[LFM2-VISION] Image loaded: {image.size[0]}x{image.size[1]} pixels")

        except Exception as e:
            return {
                "error": f"Image loading failed: {str(e)}",
                "extracted_fields": None
            }

        # Step 2: Build extraction prompt
        extraction_prompt = self._build_extraction_prompt()

        # Step 3: Generate structured JSON with LFM2-Vision
        extraction_start = time.time()

        try:
            # Prepare messages with image
            messages = [
                {
                    "role": "user",
                    "content": [
                        {"type": "image"},
                        {"type": "text", "text": extraction_prompt}
                    ]
                }
            ]

            # Process inputs
            text = self.processor.apply_chat_template(messages, add_generation_prompt=True)
            inputs = self.processor(
                text=text,
                images=image,
                return_tensors="pt"
            ).to(self._device)

            input_tokens = inputs.input_ids.shape[1]
            print(f"[LFM2-VISION] Input tokens: {input_tokens}")

            # Generate with recommended parameters for extraction
            with torch.no_grad():
                outputs = self.model.generate(
                    **inputs,
                    max_new_tokens=25000,  # Very high limit to eliminate truncation issues
                    do_sample=False,  # Greedy decoding for deterministic extraction
                    pad_token_id=self.processor.tokenizer.eos_token_id,
                    eos_token_id=self.processor.tokenizer.eos_token_id,
                )

            # Decode output
            output_ids = outputs[0][inputs.input_ids.shape[1]:]
            output_text = self.processor.decode(output_ids, skip_special_tokens=True)

            output_tokens = len(output_ids)
            extraction_time_ms = int((time.time() - extraction_start) * 1000)
            total_time_ms = int((time.time() - overall_start) * 1000)

            print(f"[LFM2-VISION] Generation complete ({extraction_time_ms}ms)")
            print(f"[LFM2-VISION] Output tokens: {output_tokens}")
            print(f"[LFM2-VISION] Total time: {total_time_ms}ms")
            print(f"[LFM2-VISION] Raw output preview: {output_text[:500]}")

        except Exception as e:
            return {
                "error": f"Generation failed: {str(e)}",
                "extracted_fields": None
            }

        # Step 4: Parse JSON response
        try:
            parsed_json = self._parse_json_response(output_text)

            # Map to expected structure
            result = {
                "extracted_fields": parsed_json.get("extracted_fields", parsed_json),
                "document_type_hint": parsed_json.get("document_type_hint"),
                "confidence": parsed_json.get("confidence", 0.0),
                "metadata": {
                    "model": "LFM2-VL-1.6B-finetuned" if "lfm2_finetuned" in self._model_id else "LFM2-VL-1.6B",
                    "device": self._device,
                    "inference_time_ms": total_time_ms,
                    "extraction_time_ms": extraction_time_ms,
                    "tokens_input": input_tokens,
                    "tokens_output": output_tokens,
                    "cost": 0.0,
                    "image_size": f"{image.size[0]}x{image.size[1]}"
                }
            }

            confidence = result.get('confidence', 0.0)
            print(f"[LFM2-VISION] Extraction complete. Confidence: {confidence}")

            return result

        except Exception as e:
            print(f"[LFM2-VISION] Parse error: {str(e)}")
            print(f"[LFM2-VISION] Raw response preview: {output_text[:500]}")
            return {
                "error": f"Failed to parse extraction: {str(e)}",
                "raw_response": output_text[:1000],
                "extracted_fields": None
            }

    def _repair_json(self, text: str) -> str:
        """Repair common JSON syntax errors from model output.

        Handles:
        - Missing quotes around values
        - Missing colons between keys and values
        - Truncated JSON (incomplete objects/arrays)
        - Incomplete fields/values
        - Extra text after valid JSON

        Args:
            text: Potentially malformed JSON string

        Returns:
            Repaired JSON string
        """
        # Fix: "grand_total": degeneration_amount: 1557.99 → "grand_total": 1557.99
        text = re.sub(r':\s*[a-zA-Z_]+:\s*(\d+\.?\d*)', r': \1', text)

        # Fix: "grand_total": Bayern 97.00" → "grand_total": 97.00
        text = re.sub(r':\s*[a-zA-Z_]+\s+(\d+\.?\d*)', r': \1', text)

        # Fix: "description fasteners" → "description": "fasteners"
        text = re.sub(r'"([^"]+)"\s+([a-zA-Z][^",}\]]*)', r'"\1": "\2"', text)

        # Fix: Missing opening quote like: deviated_amount": 107.64 → "deviated_amount": 107.64
        text = re.sub(r'(\n\s+)([a-zA-Z_][a-zA-Z0-9_]*)":', r'\1"\2":', text)
        text = re.sub(r'(\{\s+)([a-zA-Z_][a-zA-Z0-9_]*)":', r'\1"\2":', text)

        # Fix: Incomplete field name like "unit_p at end → remove incomplete field
        # Match patterns like: "key incomplete_text$ or "key": incomplete_value$
        text = re.sub(r',?\s*"[^"]*$', '', text)  # Remove incomplete string at end
        text = re.sub(r',?\s*:\s*"[^"]*$', '', text)  # Remove incomplete value at end
        text = re.sub(r',?\s*:\s*[^,}\]\s]*$', '', text)  # Remove incomplete unquoted value at end

        # Fix: Missing quotes around property names like: Christ": → "Christ":
        text = re.sub(r'(\n\s+|,\s*)([A-Z][a-zA-Z]*)":', r'\1"\2":', text)

        # Remove trailing commas before closing brackets/braces
        text = re.sub(r',(\s*[}\]])', r'\1', text)

        # Fix incomplete JSON by closing structures
        open_braces = text.count('{')
        close_braces = text.count('}')
        open_brackets = text.count('[')
        close_brackets = text.count(']')

        # Count quotes to see if we have unmatched quote
        quote_count = text.count('"')
        if quote_count % 2 != 0:
            # Odd number of quotes means one is unclosed - close it
            text += '"'

        # Close arrays first, then objects
        if open_brackets > close_brackets:
            text += ']' * (open_brackets - close_brackets)

        if open_braces > close_braces:
            text += '}' * (open_braces - close_braces)

        return text

    def _parse_json_response(self, response_text: str) -> Dict[str, Any]:
        """Parse JSON from model response with repair logic.

        Handles various formats:
        - Plain JSON
        - JSON wrapped in markdown code blocks
        - JSON with explanation text
        - Malformed JSON (attempts repair)

        Args:
            response_text: Raw response from model

        Returns:
            Parsed JSON dict

        Raises:
            json.JSONDecodeError: If no valid JSON found after repair attempts
        """
        original_text = response_text

        # Remove markdown code blocks if present
        if "```json" in response_text:
            json_start = response_text.index("```json") + 7
            json_end = response_text.index("```", json_start) if "```" in response_text[response_text.index("```json") + 7:] else len(response_text)
            response_text = response_text[json_start:json_end].strip()
        elif "```" in response_text:
            json_start = response_text.index("```") + 3
            json_end = response_text.index("```", json_start) if "```" in response_text[response_text.index("```") + 3:] else len(response_text)
            response_text = response_text[json_start:json_end].strip()

        # Try to find JSON object
        if "{" in response_text and "}" in response_text:
            json_start = response_text.index("{")
            json_end = response_text.rindex("}") + 1
            response_text = response_text[json_start:json_end]

        # First attempt: parse as-is
        try:
            return json.loads(response_text)
        except json.JSONDecodeError as e:
            print(f"[LFM2-VISION] JSON parse failed, attempting repair...")
            print(f"[LFM2-VISION] Error: {str(e)}")

            # Second attempt: repair and parse
            try:
                repaired_text = self._repair_json(response_text)
                result = json.loads(repaired_text)
                print("[LFM2-VISION] JSON repair successful")
                return result
            except json.JSONDecodeError as e2:
                print(f"[LFM2-VISION] Repair failed: {str(e2)}")
                print(f"[LFM2-VISION] Original text preview: {original_text[:500]}")
                print(f"[LFM2-VISION] Repaired text preview: {repaired_text[:500]}")
                raise

    async def disconnect(self):
        """Disconnect the agent and free GPU memory."""
        if self.model:
            del self.model
            del self.processor
            if torch.cuda.is_available():
                torch.cuda.empty_cache()
            elif torch.backends.mps.is_available():
                torch.mps.empty_cache()
            print("[LFM2-VISION] Disconnected and freed GPU memory")


# Module exports
__all__ = ["LFM2VisionAgent"]
