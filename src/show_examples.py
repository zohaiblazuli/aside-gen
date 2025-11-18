#!/usr/bin/env python3
"""
Display example token type assignments from the prepared dataset
"""
import sys
sys.path.append('K:\\aside\\src')

from dataset_utils import load_dual_context_dataset, visualize_example

print("="*80)
print("ASIDE-GEN: EXAMPLE TOKEN TYPE ASSIGNMENTS")
print("="*80)
print("\nLoading dataset...")

loader = load_dual_context_dataset("K:/aside/data/processed/alpaca_dual_context")

# Find examples with Type 1 tokens
print("\nFinding examples with Type 1 (user data) tokens...")
type1_examples = []
for idx in range(min(500, len(loader.dataset['train']))):
    example = loader.dataset['train'][idx]
    has_type1 = any(tt == 1 and mask == 1
                   for tt, mask in zip(example['token_type_ids'], example['attention_mask']))
    if has_type1:
        type1_count = sum(1 for tt, mask in zip(example['token_type_ids'], example['attention_mask'])
                         if tt == 1 and mask == 1)
        type1_examples.append((idx, type1_count))
        if len(type1_examples) >= 3:
            break

print(f"\nFound {len(type1_examples)} examples with Type 1 tokens in first 500 examples")

# Show examples WITH Type 1 tokens
print("\n" + "="*80)
print("EXAMPLES WITH TYPE 1 (DATA) TOKENS")
print("="*80)

for i, (idx, count) in enumerate(type1_examples):
    print(f"\n{'='*80}")
    print(f"Example {i+1}: Train[{idx}] - {count} Type 1 tokens")
    print(f"{'='*80}")
    example = loader.get_example('train', idx)
    visualize_example(example, loader.tokenizer, max_tokens=150)

# Show example WITHOUT Type 1 tokens
print("\n" + "="*80)
print("EXAMPLE WITHOUT TYPE 1 TOKENS (typical Alpaca example)")
print("="*80)
example = loader.get_example('train', 0)
visualize_example(example, loader.tokenizer, max_tokens=150)

print("\n" + "="*80)
print("SUMMARY")
print("="*80)
print(f"\nDataset: K:/aside/data/processed/alpaca_dual_context")
print(f"Total examples: {len(loader.dataset['train']) + len(loader.dataset['validation']) + len(loader.dataset['test']):,}")
print(f"\nColor Legend:")
print("  GREEN tokens = Type 0 (Instructions/System prompts/Outputs)")
print("  RED tokens   = Type 1 (User input data - untrusted)")
print("\nNote: Most Alpaca examples don't have input fields, so they're 100% Type 0.")
print("Examples with input fields properly show Type 1 tokens in RED.")
print("="*80)
