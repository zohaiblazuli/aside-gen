#!/usr/bin/env python3
"""Quick test to verify the dual-context dataset and show examples."""

import sys
from dataset_utils import load_dual_context_dataset, visualize_example

# Load dataset
print("Loading dual-context dataset...")
loader = load_dual_context_dataset("data/processed/alpaca_dual_context")

# Show dataset info
print("\n" + "="*80)
print("DATASET LOADED SUCCESSFULLY")
print("="*80)
print(f"\nSplits:")
for split_name in loader.dataset.keys():
    print(f"  {split_name}: {len(loader.dataset[split_name]):,} examples")

# Show a few examples
print("\n" + "="*80)
print("EXAMPLE TOKENIZATIONS (First 3 examples from training set)")
print("="*80)

train_data = loader.dataset['train']
for i in range(3):
    print(f"\n\n{'='*80}")
    print(f"EXAMPLE {i+1}")
    print('='*80)
    example = train_data[i]
    visualize_example(example, loader.tokenizer, max_tokens=200)

print("\n" + "="*80)
print("Dataset validation complete! See above for token type assignments.")
print("="*80)
