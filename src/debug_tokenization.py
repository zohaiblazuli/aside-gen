#!/usr/bin/env python3
"""Debug tokenization to see actual tokens."""

from dataset_utils import load_dual_context_dataset

# Load dataset
loader = load_dual_context_dataset("data/processed/alpaca_dual_context")

# Get example with input
idx = 6  # Known to have input
example = loader.dataset['train'][idx]

print("Example 6 (has input field)")
print("="*80)
print(f"\nToken IDs: {example['input_ids'][:50]}...")
print(f"\nToken Types: {example['token_type_ids'][:50]}...")
print(f"\nAttention Mask: {example['attention_mask'][:50]}...")

# Decode
print("\n" + "="*80)
print("FULL DECODED TEXT:")
print("="*80)
full_text = loader.tokenizer.decode(example['input_ids'], skip_special_tokens=False)
print(full_text)

# Decode just active tokens
print("\n" + "="*80)
print("ACTIVE TOKENS ONLY:")
print("="*80)
active_ids = [tid for tid, mask in zip(example['input_ids'], example['attention_mask']) if mask == 1]
active_text = loader.tokenizer.decode(active_ids, skip_special_tokens=False)
print(active_text)

# Show token by token
print("\n" + "="*80)
print("TOKEN-BY-TOKEN BREAKDOWN (first 30 active tokens):")
print("="*80)
active_indices = [i for i, mask in enumerate(example['attention_mask']) if mask == 1][:30]
for i in active_indices:
    token_id = example['input_ids'][i]
    token_type = example['token_type_ids'][i]
    token_text = loader.tokenizer.decode([token_id])
    type_str = "INSTRUCTION" if token_type == 0 else "DATA"
    print(f"[{i:3d}] ID={token_id:5d} Type={token_type} ({type_str:11s}) Text={token_text!r}")
