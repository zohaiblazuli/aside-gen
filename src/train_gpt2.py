"""
ASIDE-Gen Training Script for GPT-2 Medium
Optimized for fast proof-of-concept with full rotation mechanism

Model: GPT-2 Medium (345M parameters, hidden_size=1024)
Rotation: 1024x1024 orthogonal matrix
Expected training time: 1-2 hours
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
print("ASIDE-GEN GPT-2 MEDIUM TRAINING SCRIPT")
print("="*80)

# Load config
with open('config_gpt2.yaml', 'r') as f:
    config = yaml.safe_load(f)

# Setup
device = torch.device('cuda' if torch.cuda.is_available() else 'cpu')
print(f"\nDevice: {device}")
if torch.cuda.is_available():
    print(f"GPU: {torch.cuda.get_device_name(0)}")
    print(f"GPU Memory: {torch.cuda.get_device_properties(0).total_memory / 1024**3:.1f} GB")

# Load tokenizer
print("\nLoading tokenizer...")
tokenizer = AutoTokenizer.from_pretrained(config['model']['name'])
tokenizer.pad_token = tokenizer.eos_token
tokenizer.padding_side = "right"
print(f"✓ Tokenizer loaded (vocab size: {len(tokenizer)})")

# Load dataset
print("\nLoading dataset...")
dataset = load_from_disk("data/processed/alpaca_dual_context")
print(f"✓ Train: {len(dataset['train'])}, Val: {len(dataset['validation'])}")

# 4-bit quantization config
bnb_config = BitsAndBytesConfig(
    load_in_4bit=True,
    bnb_4bit_quant_type="nf4",
    bnb_4bit_compute_dtype=torch.float16,
    bnb_4bit_use_double_quant=True,
)

# Load model
print(f"\nLoading {config['model']['name']} with 4-bit quantization...")
model = AutoModelForCausalLM.from_pretrained(
    config['model']['name'],
    quantization_config=bnb_config,
    device_map="auto",
    trust_remote_code=True,
)

# Prepare for training
print("Preparing model for training...")
model = prepare_model_for_kbit_training(model)

# LoRA config (adapted for GPT-2)
lora_config = LoraConfig(
    r=config['qlora']['lora_r'],
    lora_alpha=config['qlora']['lora_alpha'],
    target_modules=config['qlora']['target_modules'],  # c_attn, c_proj, c_fc for GPT-2
    lora_dropout=config['qlora']['lora_dropout'],
    bias="none",
    task_type="CAUSAL_LM",
)

# Apply LoRA
print("Applying LoRA...")
model = get_peft_model(model, lora_config)
model.print_trainable_parameters()

# Load rotation matrix
print(f"\nLoading rotation matrix from {config['aside']['rotation_matrix_path']}...")
rotation_matrix = torch.load(config['aside']['rotation_matrix_path'])
rotation_matrix = rotation_matrix.to(device).to(torch.float16)  # Match model dtype
print(f"✓ Rotation matrix: {rotation_matrix.shape}, device: {rotation_matrix.device}, dtype: {rotation_matrix.dtype}")

# Verify orthogonality
identity = torch.eye(rotation_matrix.shape[0], dtype=rotation_matrix.dtype, device=device)
ortho_error = torch.norm(rotation_matrix.T @ rotation_matrix - identity).item()
print(f"✓ Orthogonality error: {ortho_error:.2e}")

# Add rotation matrix to model
model.rotation_matrix = rotation_matrix

# Create custom forward wrapper with OPTIMIZED ASIDE rotation
original_forward = model.forward

def aside_forward(input_ids=None, attention_mask=None, labels=None, token_type_ids=None, **kwargs):
    """
    Optimized ASIDE forward pass with rotation.

    Key optimization: Direct matmul without reshape overhead
    embeddings @ R.T is faster than unsqueeze + batched matmul
    """
    # If no token_type_ids, just call original
    if token_type_ids is None:
        return original_forward(
            input_ids=input_ids,
            attention_mask=attention_mask,
            labels=labels,
            **kwargs
        )

    # Get embeddings
    embedding_layer = model.get_base_model().get_input_embeddings()
    inputs_embeds = embedding_layer(input_ids)

    # Apply rotation to Type 1 tokens (data)
    # Type 1 mask: where token_type_ids == 1
    type1_mask = (token_type_ids == 1).unsqueeze(-1).to(inputs_embeds.dtype)  # [batch, seq, 1]

    # OPTIMIZED: Direct matmul (no reshape)
    # Convert to fp16 for rotation (match rotation matrix dtype)
    inputs_embeds_fp16 = inputs_embeds.to(torch.float16)
    rotated_embeddings = torch.matmul(inputs_embeds_fp16, model.rotation_matrix.T)

    # Convert back to original dtype
    rotated_embeddings = rotated_embeddings.to(inputs_embeds.dtype)

    # Mix: Type 1 gets rotated, Type 0 stays original
    inputs_embeds = type1_mask * rotated_embeddings + (1 - type1_mask) * inputs_embeds

    # Forward with modified embeddings
    return original_forward(
        inputs_embeds=inputs_embeds,
        attention_mask=attention_mask,
        labels=labels,
        **kwargs
    )

# Replace forward
model.forward = aside_forward

print("\n✓ ASIDE forward pass installed (optimized rotation)!")

# Data collator that preserves token_type_ids
class ASIDEDataCollator(DataCollatorForLanguageModeling):
    def __call__(self, features):
        # Extract token_type_ids before collation
        token_type_ids = [f.pop('token_type_ids') for f in features]

        # Standard collation
        batch = super().__call__(features)

        # Add token_type_ids back (pad to match input_ids length)
        batch['token_type_ids'] = torch.tensor([
            ids + [0] * (batch['input_ids'].shape[1] - len(ids))
            for ids in token_type_ids
        ])

        return batch

data_collator = ASIDEDataCollator(
    tokenizer=tokenizer,
    mlm=False,
)

# Training arguments - OPTIMIZED FOR GPT-2
training_args = TrainingArguments(
    output_dir=config['training']['output_dir'],
    num_train_epochs=config['training']['num_epochs'],
    per_device_train_batch_size=config['training']['per_device_train_batch_size'],  # 4 for GPT-2
    per_device_eval_batch_size=config['training']['per_device_eval_batch_size'],    # 4 for GPT-2
    gradient_accumulation_steps=config['training']['gradient_accumulation_steps'],  # 4 (effective=16)
    learning_rate=config['training']['learning_rate'],
    lr_scheduler_type=config['training']['lr_scheduler_type'],
    warmup_ratio=config['training']['warmup_ratio'],
    logging_steps=config['training']['logging_steps'],
    save_steps=config['training']['save_steps'],
    eval_steps=config['training']['eval_steps'],
    save_total_limit=config['training']['save_total_limit'],
    fp16=config['training']['fp16'],
    gradient_checkpointing=config['training']['gradient_checkpointing'],
    optim=config['training']['optim'],
    report_to="tensorboard",
    logging_dir="experiments/logs/aside_gpt2",
    remove_unused_columns=False,  # Important: keep token_type_ids
)

# Trainer
trainer = Trainer(
    model=model,
    args=training_args,
    train_dataset=dataset['train'],
    eval_dataset=dataset['validation'],
    data_collator=data_collator,
)

# Calculate expected training time
total_steps = (len(dataset['train']) // (
    training_args.per_device_train_batch_size *
    training_args.gradient_accumulation_steps
)) * training_args.num_train_epochs

print("\n" + "="*80)
print("STARTING ASIDE-GEN TRAINING ON GPT-2 MEDIUM")
print("="*80)
print(f"Model: GPT-2 Medium (345M parameters)")
print(f"Rotation: 1024x1024 matrix (ACTIVE)")
print(f"Dataset: {len(dataset['train'])} train samples")
print(f"Effective batch size: {training_args.per_device_train_batch_size * training_args.gradient_accumulation_steps}")
print(f"Total training steps: {total_steps}")
print(f"Expected time: 1-2 hours (estimated 5-10s per step)")
print("="*80)

# Train!
trainer.train()

print("\n" + "="*80)
print("TRAINING COMPLETE!")
print("="*80)

# Save
final_path = f"{config['training']['output_dir']}/final"
print(f"\nSaving model to {final_path}...")
model.save_pretrained(final_path)
tokenizer.save_pretrained(final_path)
print("✓ Model and tokenizer saved")

print("\n" + "="*80)
print("ASIDE-GEN GPT-2 TRAINING COMPLETE!")
print("="*80)
print(f"\nModel saved to: {Path(final_path).absolute()}")
print("\nNext steps:")
print("1. Run evaluation: python src/evaluate.py --model_path", final_path)
print("2. Run security tests: python src/security/run_security_evaluation.py")
print("3. Update research paper with results")
