#!/usr/bin/env python3
"""Fine-tune LFM2-VL-1.6B on document extraction task.

Prerequisites:
    uv add peft datasets bitsandbytes accelerate

Usage:
    .venv/bin/python fine_tuning/train.py
"""

import json
import torch
from pathlib import Path
from datasets import Dataset
from PIL import Image
from transformers import (
    AutoProcessor,
    AutoModelForImageTextToText,
    Trainer,
    TrainingArguments,
    DataCollatorWithPadding,
)
from peft import LoraConfig, get_peft_model, TaskType


def load_jsonl_dataset(jsonl_path: Path):
    """Load dataset from JSONL file."""
    data = []

    if not jsonl_path.exists():
        raise FileNotFoundError(f"{jsonl_path} not found. Run export_dataset.py first.")

    with open(jsonl_path) as f:
        for line in f:
            item = json.loads(line)

            # Load image
            image_path = Path(item["image"])
            if not image_path.exists():
                print(f"WARNING: Image not found: {image_path}")
                continue

            image = Image.open(image_path).convert("RGB")

            data.append({
                "image": image,
                "text": item["text"],
                "image_path": str(image_path)
            })

    return Dataset.from_list(data)


def main():
    """Fine-tune LFM2-VL-1.6B model."""

    print("=" * 80)
    print("LFM2-VL-1.6B Fine-Tuning for Document Extraction")
    print("=" * 80)
    print()

    # Paths
    train_file = Path("fine_tuning/data/train.jsonl")
    val_file = Path("fine_tuning/data/val.jsonl")
    output_dir = Path("fine_tuning/lfm2_finetuned")

    # Load datasets
    print("Loading datasets...")
    train_dataset = load_jsonl_dataset(train_file)
    val_dataset = load_jsonl_dataset(val_file)

    print(f"Train examples: {len(train_dataset)}")
    print(f"Val examples: {len(val_dataset)}")
    print()

    # Load model and processor
    print("Loading LFM2-VL-1.6B model...")
    model_id = "LiquidAI/LFM2-VL-1.6B"

    processor = AutoProcessor.from_pretrained(model_id)
    model = AutoModelForImageTextToText.from_pretrained(
        model_id,
        torch_dtype=torch.bfloat16,
        device_map="mps",  # M4 Pro Metal acceleration
        low_cpu_mem_usage=True,
    )

    print(f"Model loaded on device: mps")
    print()

    # Configure LoRA (efficient fine-tuning)
    print("Configuring LoRA...")
    lora_config = LoraConfig(
        r=16,  # Rank
        lora_alpha=32,  # Scaling factor
        target_modules=["q_proj", "v_proj"],  # Apply to attention layers
        lora_dropout=0.05,
        bias="none",
        task_type=TaskType.CAUSAL_LM,
    )

    model = get_peft_model(model, lora_config)
    model.print_trainable_parameters()
    print()

    # Preprocessing function
    def preprocess_function(examples):
        """Prepare inputs and labels for training."""

        # Build prompt messages
        messages = [{
            "role": "user",
            "content": [
                {"type": "image"},
                {"type": "text", "text": "Extract document data as JSON with this schema:\n\n{\n  \"extracted_fields\": {\n    \"issuer\": \"company name\",\n    \"recipient\": \"customer name\",\n    \"document_number\": \"invoice/DO number\",\n    \"date\": \"YYYY-MM-DD\",\n    \"grand_total\": number,\n    \"items\": [{...}]\n  },\n  \"document_type_hint\": \"invoice|purchase_order|delivery_order\",\n  \"confidence\": 0.9\n}\n\nReturn ONLY valid JSON."}
            ]
        }]

        # Apply chat template
        text = processor.apply_chat_template(messages, add_generation_prompt=True)

        # Process inputs
        inputs = processor(
            text=text,
            images=examples["image"],
            return_tensors="pt",
            padding=True,
        )

        # Process labels (expected output)
        labels = processor.tokenizer(
            examples["text"],
            return_tensors="pt",
            padding=True,
        ).input_ids

        # Replace padding token id with -100 (ignored in loss)
        labels[labels == processor.tokenizer.pad_token_id] = -100

        return {
            "input_ids": inputs.input_ids.squeeze(),
            "attention_mask": inputs.attention_mask.squeeze(),
            "pixel_values": inputs.pixel_values.squeeze(),
            "labels": labels.squeeze(),
        }

    # Preprocess datasets
    print("Preprocessing datasets...")
    train_dataset = train_dataset.map(
        preprocess_function,
        batched=False,
        desc="Preprocessing train data"
    )

    val_dataset = val_dataset.map(
        preprocess_function,
        batched=False,
        desc="Preprocessing val data"
    )
    print()

    # Training arguments
    training_args = TrainingArguments(
        output_dir=str(output_dir),
        num_train_epochs=3,
        per_device_train_batch_size=1,  # Reduce if OOM
        per_device_eval_batch_size=1,
        gradient_accumulation_steps=8,  # Effective batch size = 8
        learning_rate=2e-4,
        weight_decay=0.01,
        warmup_steps=50,
        logging_dir=str(output_dir / "logs"),
        logging_steps=5,
        eval_strategy="steps",
        eval_steps=20,
        save_strategy="steps",
        save_steps=50,
        save_total_limit=3,
        bf16=True,  # bfloat16 precision
        report_to="none",
        remove_unused_columns=False,
        dataloader_pin_memory=False,  # Disable for MPS
    )

    # Trainer
    trainer = Trainer(
        model=model,
        args=training_args,
        train_dataset=train_dataset,
        eval_dataset=val_dataset,
    )

    # Train
    print("=" * 80)
    print("Starting training...")
    print("=" * 80)
    print()

    trainer.train()

    # Save fine-tuned model
    print()
    print("=" * 80)
    print("Saving fine-tuned model...")
    model.save_pretrained(output_dir)
    processor.save_pretrained(output_dir)

    print(f"Model saved to: {output_dir}")
    print()
    print("NEXT STEPS:")
    print("1. Update lfm2_vision_agent.py line 41:")
    print(f"   self._model_id = '{output_dir}'")
    print("2. Test: .venv/bin/python test_all_fixtures.py")
    print()


if __name__ == "__main__":
    main()
