"""
Fine-tune LFM2-VL-1.6B on Modal T4 GPU for Malaysian document extraction.

Training Configuration:
- GPU: T4 (16GB VRAM, $0.59/hour)
- Model: LiquidAI/LFM2-VL-1.6B
- Method: LoRA (r=8, alpha=16) with TRL SFTTrainer
- Training Data: 153 examples (train.jsonl)
- Validation Data: 50 examples (val.jsonl)
- Estimated Cost: ~$3.54 (6 hours)
"""

import modal
import os
from pathlib import Path

# Modal app configuration
app = modal.App("lfm2-doc-vlm")

# Create Modal volume for storing checkpoints
volume = modal.Volume.from_name("lfm2-training", create_if_missing=True)

# Build Docker image with all dependencies and copy training data
# CACHE BUST v5: Switched to A100-80GB for 6x faster training
image = (
    modal.Image.debian_slim()
    .apt_install("git")  # Required for installing transformers from GitHub
    .pip_install(
        "git+https://github.com/huggingface/transformers.git@93671b4444414b01ea034bd64614856644297a66",
        "datasets>=2.19.0",
        "trl>=0.8.0",
        "peft>=0.11.0",
        "bitsandbytes>=0.43.0",
        "accelerate>=0.30.0",
        "pillow>=10.0.0",
        "torch>=2.3.0",
        "torchvision>=0.15.0",
        "torchao>=0.4.0",  # Required for adamw_torch_8bit optimizer
    )
    .add_local_file("data/train_base64.jsonl", "/root/data/train.jsonl")
    .add_local_file("data/val_base64.jsonl", "/root/data/val.jsonl")
)


@app.function(
    gpu="A100-80GB",  # 6x faster than T4: $2.50/hour (completes in ~25 mins)
    image=image,
    volumes={"/data": volume},  # Volume for checkpoints
    timeout=36000,  # 10 hours max
    memory=32768,  # 32GB RAM
)
def train():
    """Fine-tune LFM2-VL-1.6B with LoRA on document extraction task."""
    import torch
    from datasets import load_dataset
    from transformers import AutoModelForImageTextToText, AutoProcessor
    from peft import LoraConfig, get_peft_model
    from trl import SFTConfig, SFTTrainer

    print("=" * 80)
    print("Starting LFM2-VL-1.6B Fine-tuning on Modal T4 GPU")
    print("=" * 80)

    # Model configuration
    model_id = "LiquidAI/LFM2-VL-1.6B"

    # Load processor
    print("\n[1/6] Loading processor...")
    processor = AutoProcessor.from_pretrained(
        model_id,
        max_image_tokens=256,
    )
    print(f"Vocab size: {len(processor.tokenizer)}")

    # Load base model
    print("\n[2/6] Loading base model...")
    model = AutoModelForImageTextToText.from_pretrained(
        model_id,
        torch_dtype=torch.bfloat16,
        device_map="auto",
    )
    print(f"Parameters: {model.num_parameters():,}")
    print(f"Model size: ~{model.num_parameters() * 2 / 1e9:.1f} GB (bfloat16)")

    # Load datasets
    print("\n[3/6] Loading training datasets...")
    train_dataset = load_dataset("json", data_files="/root/data/train.jsonl", split="train")
    eval_dataset = load_dataset("json", data_files="/root/data/val.jsonl", split="train")
    print(f"Train samples: {len(train_dataset)}")
    print(f"Eval samples: {len(eval_dataset)}")

    # System prompt for Malaysian document extraction
    system_message = (
        "You are an expert document extraction AI specialized in Malaysian business documents. "
        "Extract structured JSON data from invoices, purchase orders, delivery orders, and other business documents. "
        "Pay attention to Malaysian formats: RM currency, company names (Sdn Bhd, Berhad), "
        "Malaysian addresses, and local business practices."
    )

    # Format dataset for chat template
    def format_document_sample(sample):
        """Format JSONL sample into chat template format."""
        return [
            {"role": "system", "content": [{"type": "text", "text": system_message}]},
            {
                "role": "user",
                "content": [
                    {"type": "image", "image": sample["image"]},
                    {"type": "text", "text": "Extract structured data from this document."},
                ],
            },
            {"role": "assistant", "content": [{"type": "text", "text": sample["text"]}]},
        ]

    train_dataset = [format_document_sample(s) for s in train_dataset]
    eval_dataset = [format_document_sample(s) for s in eval_dataset]

    # Create collate function
    def create_collate_fn(processor):
        """Batch chat text and images into model-ready tensors."""
        def collate_fn(sample):
            batch = processor.apply_chat_template(
                sample, tokenize=True, return_dict=True, return_tensors="pt"
            )
            labels = batch["input_ids"].clone()
            labels[labels == processor.tokenizer.pad_token_id] = -100
            batch["labels"] = labels
            return batch
        return collate_fn

    collate_fn = create_collate_fn(processor)

    # Configure LoRA
    print("\n[4/6] Applying LoRA configuration...")
    target_modules = [
        "q_proj", "v_proj", "fc1", "fc2", "linear",
        "gate_proj", "up_proj", "down_proj",
    ]

    peft_config = LoraConfig(
        lora_alpha=16,
        lora_dropout=0.05,
        r=8,  # LoRA rank
        bias="none",
        target_modules=target_modules,
        task_type="CAUSAL_LM",
    )

    model = get_peft_model(model, peft_config)
    model.print_trainable_parameters()

    # Training configuration (optimized for T4)
    print("\n[5/6] Configuring trainer...")
    sft_config = SFTConfig(
        output_dir="/data/lfm2_finetuned",
        num_train_epochs=3,
        per_device_train_batch_size=1,  # T4 constraint
        gradient_accumulation_steps=16,  # Effective batch size = 16
        learning_rate=5e-4,
        warmup_ratio=0.1,
        weight_decay=0.01,
        logging_steps=10,
        eval_strategy="steps",
        eval_steps=50,
        save_strategy="steps",
        save_steps=50,
        save_total_limit=3,
        optim="adamw_torch_8bit",  # Memory-efficient optimizer
        gradient_checkpointing=True,  # Reduce memory usage
        max_length=512,
        bf16=True,  # Use bfloat16 precision
        dataset_kwargs={"skip_prepare_dataset": True},
    )

    # Create trainer
    sft_trainer = SFTTrainer(
        model=model,
        args=sft_config,
        train_dataset=train_dataset,
        eval_dataset=eval_dataset,
        data_collator=collate_fn,
        processing_class=processor.tokenizer,
    )

    # Start training
    print("\n[6/6] Starting training...")
    print("=" * 80)
    sft_trainer.train()

    # Save final model
    print("\n" + "=" * 80)
    print("Training completed! Saving model...")
    sft_trainer.save_model()

    # Merge LoRA weights
    print("Merging LoRA weights into base model...")
    if hasattr(model, 'peft_config'):
        model = model.merge_and_unload()

    model.save_pretrained("/data/lfm2_finetuned")
    processor.save_pretrained("/data/lfm2_finetuned")

    print("Model saved to: /data/lfm2_finetuned")
    print("=" * 80)

    # Commit volume to persist changes
    volume.commit()


@app.local_entrypoint()
def main():
    """Start fine-tuning job on Modal."""
    print("Starting LFM2-VL-1.6B fine-tuning on T4 GPU...")
    print("Training data: 153 examples (train.jsonl)")
    print("Validation data: 50 examples (val.jsonl)")
    print("=" * 80)
    train.remote()
    print("\nTraining job submitted to Modal!")
    print("Monitor progress at: https://modal.com/apps")
