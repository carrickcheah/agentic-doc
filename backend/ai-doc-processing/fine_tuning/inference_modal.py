"""
Deploy fine-tuned LFM2-VL-1.6B as Modal HTTP endpoint for document extraction.

Usage:
    modal deploy inference_modal.py

Endpoint:
    POST https://your-username--lfm2-inference-extract.modal.run
    Body: multipart/form-data with 'image' field (JPEG/PNG)
"""

import modal
import io
from pathlib import Path

# Reference the training volume where model is stored
volume = modal.Volume.from_name("lfm2-training")

# Create image with inference dependencies
image = (
    modal.Image.debian_slim()
    .pip_install(
        "transformers>=4.40.0",
        "torch>=2.3.0",
        "pillow>=10.0.0",
        "accelerate>=0.30.0",
        "fastapi[standard]>=0.115.0",  # Required for web endpoints
    )
)

app = modal.App("lfm2-inference")


@app.cls(
    gpu="T4",  # T4 sufficient for inference ($0.59/hour, only charged when called)
    image=image,
    volumes={"/models": volume},
    scaledown_window=300,  # Keep warm for 5 minutes
)
class DocumentExtractor:
    """Fine-tuned LFM2-VL-1.6B model for Malaysian document extraction."""

    @modal.enter()
    def load_model(self):
        """Load model once when container starts (cached)."""
        from transformers import AutoModelForImageTextToText, AutoProcessor
        import torch

        print("Loading fine-tuned model from volume...")
        model_path = "/models/lfm2_finetuned"

        self.processor = AutoProcessor.from_pretrained(model_path)
        self.model = AutoModelForImageTextToText.from_pretrained(
            model_path,
            torch_dtype=torch.bfloat16,
            device_map="auto",
        )
        print("Model loaded successfully!")

    @modal.method()
    def extract(self, image_bytes: bytes, prompt: str = None) -> dict:
        """
        Extract structured data from document image.

        Args:
            image_bytes: Image file bytes (JPEG/PNG)
            prompt: Optional custom prompt (default: Malaysian document extraction)

        Returns:
            {
                "success": true,
                "extracted_text": "...",
                "parsed_json": {...},
                "error": null
            }
        """
        from PIL import Image
        import json

        try:
            # Load image
            image = Image.open(io.BytesIO(image_bytes))
            if image.mode in ('RGBA', 'LA', 'P'):
                image = image.convert('RGB')

            # Default prompt for Malaysian documents
            if prompt is None:
                prompt = "Extract structured data from this Malaysian business document."

            # Process image
            inputs = self.processor(
                images=image,
                text=prompt,
                return_tensors="pt"
            ).to(self.model.device)

            # Generate extraction
            outputs = self.model.generate(
                **inputs,
                max_new_tokens=512,
                temperature=0.1,  # Low temperature for consistent extraction
                do_sample=False,  # Greedy decoding
            )

            # Decode output
            extracted_text = self.processor.decode(outputs[0], skip_special_tokens=True)

            # Try to parse as JSON
            parsed_json = None
            try:
                parsed_json = json.loads(extracted_text)
            except json.JSONDecodeError:
                pass  # Return raw text if not valid JSON

            return {
                "success": True,
                "extracted_text": extracted_text,
                "parsed_json": parsed_json,
                "error": None,
            }

        except Exception as e:
            return {
                "success": False,
                "extracted_text": None,
                "parsed_json": None,
                "error": str(e),
            }


@app.function()
@modal.fastapi_endpoint(method="POST")
def extract(image: bytes, prompt: str = None):
    """
    HTTP endpoint for document extraction.

    Usage:
        curl -X POST https://your-username--lfm2-inference-extract.modal.run \
          -F "image=@invoice.jpg" \
          -F "prompt=Extract data from this invoice"

    Args:
        image: Image file (multipart/form-data)
        prompt: Optional extraction prompt

    Returns:
        JSON response with extracted data
    """
    extractor = DocumentExtractor()
    return extractor.extract.remote(image, prompt)


@app.local_entrypoint()
def test():
    """Test the endpoint locally before deploying."""
    from pathlib import Path

    # Find a test image
    fixtures_dir = Path(__file__).parent.parent / "skills" / "purchasing" / "fixtures"
    test_images = list(fixtures_dir.glob("*.jpg"))[:3]

    if not test_images:
        print("No test images found in fixtures directory")
        return

    print(f"Testing with {len(test_images)} images...")
    extractor = DocumentExtractor()

    for img_path in test_images:
        print(f"\nTesting: {img_path.name}")
        with open(img_path, "rb") as f:
            result = extractor.extract.remote(f.read())

        if result["success"]:
            print(f"  Success: {len(result['extracted_text'])} chars extracted")
            if result["parsed_json"]:
                print(f"  Valid JSON with {len(result['parsed_json'])} fields")
        else:
            print(f"  Error: {result['error']}")
