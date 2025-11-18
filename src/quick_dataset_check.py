#!/usr/bin/env python3
"""
Quick check of the prepared dataset
"""
import sys
sys.path.append('K:\\aside\\src')

from dataset_utils import load_dual_context_dataset, print_dataset_summary, calculate_dataset_statistics, visualize_example

# Load dataset
print("Loading dataset...")
loader = load_dual_context_dataset("K:\\aside\\data\\processed\\alpaca_dual_context")

# Print summary
print_dataset_summary(loader.dataset, "K:\\aside\\data\\processed\\alpaca_dual_context")

# Show a few examples
print("\n" + "="*80)
print("EXAMPLE VISUALIZATIONS")
print("="*80)

# Example 1: Should have input data (Type 1 tokens)
print("\n--- Example 1: Train set, index 0 ---")
example = loader.get_example('train', 0)
visualize_example(example, loader.tokenizer, max_tokens=150)

# Example 2: Another example
print("\n--- Example 2: Train set, index 100 ---")
example = loader.get_example('train', 100)
visualize_example(example, loader.tokenizer, max_tokens=150)

# Validation example
print("\n--- Example 3: Validation set, index 0 ---")
example = loader.get_example('validation', 0)
visualize_example(example, loader.tokenizer, max_tokens=150)

print("\n" + "="*80)
print("DATASET CHECK COMPLETE")
print("="*80)
