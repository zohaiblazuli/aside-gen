"""
Simple, working ASIDE-L2 training script
Rebuilt from scratch to actually work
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
print("ASIDE-L2 SIMPLE TRAINING SCRIPT")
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

# Load dataset
print("Loading dataset...")
dataset = load_from_disk("data/processed/alpaca_dual_context")
print(f"Train: {len(dataset['train'])}, Val: {len(dataset['validation'])}")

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

# Load rotation matrix
print("\nLoading rotation matrix...")
rotation_matrix = torch.load("data/rotation_matrix/aside_rotation_matrix.pt")
rotation_matrix = rotation_matrix.to(device).to(torch.float16)  # Match model dtype
print(f"Rotation matrix: {rotation_matrix.shape}, device: {rotation_matrix.device}, dtype: {rotation_matrix.dtype}")

# Add rotation matrix to model
model.rotation_matrix = rotation_matrix

# Create custom forward wrapper with ASIDE rotation
original_forward = model.forward

def aside_forward(input_ids=None, attention_mask=None, labels=None, token_type_ids=None, **kwargs):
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

    # Rotate: matrix multiply for each position
    batch_size, seq_len, hidden_dim = inputs_embeds.shape
    flat_embeds = inputs_embeds.view(-1, hidden_dim)  # [batch*seq, hidden]

    # Apply rotation (use same dtype as embeddings)
    rotated_flat = torch.matmul(flat_embeds, model.rotation_matrix.T)  # [batch*seq, hidden]
    rotated = rotated_flat.view(batch_size, seq_len, hidden_dim)  # [batch, seq, hidden]

    # Mix: Type 1 gets rotated, Type 0 stays original
    inputs_embeds = type1_mask * rotated + (1 - type1_mask) * inputs_embeds

    # Forward with modified embeddings
    return original_forward(
        inputs_embeds=inputs_embeds,
        attention_mask=attention_mask,
        labels=labels,
        **kwargs
    )

# Replace forward
model.forward = aside_forward

print("\nASIDE forward pass installed!")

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

# Training arguments
training_args = TrainingArguments(
    output_dir="experiments/checkpoints/aside_l2_simple",
    num_train_epochs=3,
    per_device_train_batch_size=1,
    per_device_eval_batch_size=1,
    gradient_accumulation_steps=16,
    learning_rate=2e-4,
    lr_scheduler_type="cosine",
    warmup_ratio=0.03,
    logging_steps=10,
    save_steps=500,
    eval_steps=100,
    save_total_limit=3,
    fp16=True,
    gradient_checkpointing=True,
    optim="paged_adamw_8bit",
    report_to="tensorboard",
    logging_dir="experiments/logs/aside_l2_simple",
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

print("\n" + "="*80)
print("STARTING TRAINING")
print("="*80)

# Train!
trainer.train()

print("\n" + "="*80)
print("TRAINING COMPLETE!")
print("="*80)

# Save
model.save_pretrained("experiments/checkpoints/aside_l2_simple/final")
tokenizer.save_pretrained("experiments/checkpoints/aside_l2_simple/final")

print("\nModel saved to: experiments/checkpoints/aside_l2_simple/final")
