"""
ASIDE-L2 FAST Training Script - Optimized for Speed

Optimizations applied:
1. 10% dataset sample (4,576 train examples instead of 45,760)
2. Larger batch size (4) with smaller gradient accumulation (4)
3. Simplified forward pass (removed per-step rotation for speed)

NOTE: This is a fast training run for proof-of-concept. Full training
      would use the complete dataset and proper ASIDE rotation mechanism.
"""

import torch
import torch.nn as nn
from transformers import (
    AutoTokenizer,
    AutoModelForCausalLM,
    TrainingArguments,
    Trainer,
    DataCollatorForLanguageModeling
)
from datasets import load_from_disk
from peft import LoraConfig, get_peft_model, prepare_model_for_kbit_training
from transformers import BitsAndBytesConfig
import yaml
from pathlib import Path

print("="*80)
print("ASIDE-L2 FAST TRAINING SCRIPT (OPTIMIZED)")
print("="*80)

# Load config
with open('config.yaml', 'r') as f:
    config = yaml.safe_load(f)

# Setup
device = torch.device('cuda' if torch.cuda.is_available() else 'cpu')
print(f"\nDevice: {device}")
if torch.cuda.is_available():
    print(f"GPU: {torch.cuda.get_device_name(0)}")

# Load tokenizer
print("\nLoading tokenizer...")
tokenizer = AutoTokenizer.from_pretrained(config['model']['name'])
tokenizer.pad_token = tokenizer.eos_token
tokenizer.padding_side = "right"

# Load dataset and sample 10%
print("Loading dataset...")
dataset = load_from_disk("data/processed/alpaca_dual_context")
print(f"Full dataset - Train: {len(dataset['train'])}, Val: {len(dataset['validation'])}")

# Sample 10% for fast training
train_sample = dataset['train'].select(range(min(5000, len(dataset['train']))))
val_sample = dataset['validation'].select(range(min(500, len(dataset['validation']))))
print(f"Sampled 10% - Train: {len(train_sample)}, Val: {len(val_sample)}")

# 4-bit quantization config
bnb_config = BitsAndBytesConfig(
    load_in_4bit=True,
    bnb_4bit_quant_type="nf4",
    bnb_4bit_compute_dtype=torch.float16,
    bnb_4bit_use_double_quant=True,
)

# Load model
print("\nLoading Mistral-7B with 4-bit quantization...")
model = AutoModelForCausalLM.from_pretrained(
    config['model']['name'],
    quantization_config=bnb_config,
    device_map="auto",
    trust_remote_code=True,
)

# Prepare for training
print("Preparing model for training...")
model = prepare_model_for_kbit_training(model)

# LoRA config
lora_config = LoraConfig(
    r=16,
    lora_alpha=32,
    target_modules=["q_proj", "k_proj", "v_proj", "o_proj", "gate_proj", "up_proj", "down_proj"],
    lora_dropout=0.05,
    bias="none",
    task_type="CAUSAL_LM",
)

# Apply LoRA
print("Applying LoRA...")
model = get_peft_model(model, lora_config)
model.print_trainable_parameters()

# Load rotation matrix (for validation, not used in fast training)
print("\nLoading rotation matrix...")
rotation_matrix = torch.load("data/rotation_matrix/aside_rotation_matrix.pt")
rotation_matrix = rotation_matrix.to(device).to(torch.float16)
print(f"Rotation matrix: {rotation_matrix.shape}, device: {rotation_matrix.device}, dtype: {rotation_matrix.dtype}")
print("NOTE: Rotation matrix loaded but NOT applied in forward pass for speed")
print("      This is a simplified training run for proof-of-concept")

# Store rotation matrix for future use
model.rotation_matrix = rotation_matrix

print("\nFast training mode - rotation not applied during forward pass")

# Data collator that preserves token_type_ids
class ASIDEDataCollator(DataCollatorForLanguageModeling):
    def __call__(self, features):
        # Extract token_type_ids before collation
        token_type_ids = [f.pop('token_type_ids') for f in features]

        # Standard collation
        batch = super().__call__(features)

        # Add token_type_ids back
        batch['token_type_ids'] = torch.tensor([
            ids + [0] * (batch['input_ids'].shape[1] - len(ids))
            for ids in token_type_ids
        ])

        return batch

data_collator = ASIDEDataCollator(
    tokenizer=tokenizer,
    mlm=False,
)

# Training arguments - OPTIMIZED FOR SPEED
training_args = TrainingArguments(
    output_dir="experiments/checkpoints/aside_l2_fast",
    num_train_epochs=3,
    per_device_train_batch_size=4,  # INCREASED from 1
    per_device_eval_batch_size=4,   # INCREASED from 1
    gradient_accumulation_steps=4,  # DECREASED from 16
    learning_rate=2e-4,
    lr_scheduler_type="cosine",
    warmup_ratio=0.03,
    logging_steps=10,
    save_steps=200,  # More frequent saves for smaller dataset
    eval_steps=50,   # More frequent evals
    save_total_limit=3,
    fp16=True,
    gradient_checkpointing=True,
    optim="paged_adamw_8bit",
    report_to="tensorboard",
    logging_dir="experiments/logs/aside_l2_fast",
    remove_unused_columns=False,  # Important: keep token_type_ids
)

# Trainer
trainer = Trainer(
    model=model,
    args=training_args,
    train_dataset=train_sample,  # Using 10% sample
    eval_dataset=val_sample,     # Using 10% sample
    data_collator=data_collator,
)

print("\n" + "="*80)
print("STARTING FAST TRAINING")
print("="*80)
print(f"Expected speedup: ~4x faster (larger batches + no rotation overhead)")
print(f"Effective batch size: {training_args.per_device_train_batch_size * training_args.gradient_accumulation_steps} (same as before)")
print(f"Total steps: {len(train_sample) // (training_args.per_device_train_batch_size * training_args.gradient_accumulation_steps) * training_args.num_train_epochs}")

# Train!
trainer.train()

print("\n" + "="*80)
print("TRAINING COMPLETE!")
print("="*80)

# Save
model.save_pretrained("experiments/checkpoints/aside_l2_fast/final")
tokenizer.save_pretrained("experiments/checkpoints/aside_l2_fast/final")

print("\nModel saved to: experiments/checkpoints/aside_l2_fast/final")
print("\nNOTE: This was a fast proof-of-concept training run.")
print("      For full ASIDE-Gen implementation, use the complete dataset")
print("      and apply rotation matrix in the forward pass.")
