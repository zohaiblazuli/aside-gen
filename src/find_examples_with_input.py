#!/usr/bin/env python3
"""Find examples that have the input field populated."""

from datasets import load_from_disk
from dataset_utils import load_dual_context_dataset, visualize_example

# Load raw dataset to check
from datasets import load_dataset
print("Loading raw Alpaca dataset...")
raw_dataset = load_dataset("yahma/alpaca-cleaned")
raw_train = raw_dataset['train']

# Find examples with non-empty input
examples_with_input = []
for i, example in enumerate(raw_train):
    if example.get('input', '').strip():
        examples_with_input.append(i)
        if len(examples_with_input) >= 10:
            break

print(f"\nFound {len(examples_with_input)} examples with input field:")
print(f"Indices: {examples_with_input}")

# Load processed dataset
print("\nLoading processed dual-context dataset...")
loader = load_dual_context_dataset("data/processed/alpaca_dual_context")

# Show these examples
print("\n" + "="*80)
print("EXAMPLES WITH TYPE 1 (DATA) TOKENS")
print("="*80)

for idx in examples_with_input[:3]:
    print(f"\n\n{'='*80}")
    print(f"EXAMPLE {idx} (has input field)")
    print('='*80)

    # Show raw data first
    raw_ex = raw_train[idx]
    print(f"\nRAW DATA:")
    print(f"Instruction: {raw_ex['instruction'][:100]}...")
    print(f"Input: {raw_ex['input'][:100]}...")
    print(f"Output: {raw_ex['output'][:100]}...")

    # Show processed
    example = loader.dataset['train'][idx]
    visualize_example(example, loader.tokenizer, max_tokens=250)
