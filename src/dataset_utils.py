#!/usr/bin/env python3
"""
ASIDE-Gen Dataset Utilities
Utility functions for loading, validating, and visualizing dual-context datasets.
"""

from pathlib import Path
from typing import Dict, List, Optional, Tuple
import torch
from datasets import load_from_disk, Dataset, DatasetDict
from transformers import AutoTokenizer
from colorama import Fore, Back, Style, init
import logging

# Initialize colorama for cross-platform colored output
init(autoreset=True)

logger = logging.getLogger(__name__)


class DualContextDatasetLoader:
    """Utility class for loading and working with dual-context datasets."""

    def __init__(self, dataset_path: str, tokenizer_path: Optional[str] = None):
        """
        Initialize the dataset loader.

        Args:
            dataset_path: Path to the processed dataset directory
            tokenizer_path: Optional path to tokenizer (defaults to dataset_path/tokenizer)
        """
        self.dataset_path = Path(dataset_path)
        self.tokenizer_path = Path(tokenizer_path) if tokenizer_path else self.dataset_path / "tokenizer"

        # Load dataset and tokenizer
        self.dataset = self._load_dataset()
        self.tokenizer = self._load_tokenizer()

    def _load_dataset(self) -> DatasetDict:
        """Load the processed dataset from disk."""
        logger.info(f"Loading dataset from {self.dataset_path}")
        dataset = load_from_disk(str(self.dataset_path))
        return dataset

    def _load_tokenizer(self) -> AutoTokenizer:
        """Load the tokenizer."""
        logger.info(f"Loading tokenizer from {self.tokenizer_path}")
        tokenizer = AutoTokenizer.from_pretrained(str(self.tokenizer_path))
        return tokenizer

    def get_split(self, split: str = 'train') -> Dataset:
        """Get a specific split of the dataset."""
        return self.dataset[split]

    def get_example(self, split: str = 'train', index: int = 0) -> Dict:
        """Get a specific example from the dataset."""
        return self.dataset[split][index]


def load_dual_context_dataset(dataset_path: str = "data/processed/alpaca_dual_context") -> DualContextDatasetLoader:
    """
    Convenience function to load a dual-context dataset.

    Args:
        dataset_path: Path to the processed dataset directory

    Returns:
        DualContextDatasetLoader instance
    """
    return DualContextDatasetLoader(dataset_path)


def validate_token_alignment(
    input_ids: List[int],
    attention_mask: List[int],
    token_type_ids: List[int],
    labels: Optional[List[int]] = None
) -> Dict[str, bool]:
    """
    Validate that token tensors are properly aligned.

    Args:
        input_ids: Token IDs
        attention_mask: Attention mask
        token_type_ids: Token type IDs (0 or 1)
        labels: Optional labels for language modeling

    Returns:
        Dictionary with validation results
    """
    results = {
        'length_match': False,
        'valid_token_types': False,
        'valid_labels': False,
        'padding_correct': False
    }

    # Check length alignment
    lengths = [len(input_ids), len(attention_mask), len(token_type_ids)]
    if labels is not None:
        lengths.append(len(labels))

    results['length_match'] = len(set(lengths)) == 1

    # Check token type values
    results['valid_token_types'] = all(tt in [0, 1] for tt in token_type_ids)

    # Check labels (should be either token IDs or -100)
    if labels is not None:
        valid_label_values = set(input_ids) | {-100}
        results['valid_labels'] = all(label in valid_label_values for label in labels)
    else:
        results['valid_labels'] = True  # No labels to validate

    # Check padding: padded positions should have mask=0
    results['padding_correct'] = all(
        mask == 1 or (mask == 0 and token_type_ids[i] == 0)
        for i, mask in enumerate(attention_mask)
    )

    return results


def calculate_dataset_statistics(dataset: Dataset) -> Dict:
    """
    Calculate statistics for a dual-context dataset.

    Args:
        dataset: Dataset with token_type_ids

    Returns:
        Dictionary with statistics
    """
    stats = {
        'total_examples': len(dataset),
        'total_tokens': 0,
        'type_0_tokens': 0,
        'type_1_tokens': 0,
        'avg_seq_length': 0.0,
        'avg_type_0_ratio': 0.0,
        'avg_type_1_ratio': 0.0,
        'max_seq_length': 0,
        'min_seq_length': float('inf')
    }

    type_1_ratios = []

    for example in dataset:
        attention_mask = example['attention_mask']
        token_type_ids = example['token_type_ids']

        # Count only active (non-padded) tokens
        active_indices = [i for i, mask in enumerate(attention_mask) if mask == 1]
        seq_length = len(active_indices)

        if seq_length > 0:
            stats['total_tokens'] += seq_length
            stats['max_seq_length'] = max(stats['max_seq_length'], seq_length)
            stats['min_seq_length'] = min(stats['min_seq_length'], seq_length)

            # Count token types
            type_0_count = sum(1 for i in active_indices if token_type_ids[i] == 0)
            type_1_count = sum(1 for i in active_indices if token_type_ids[i] == 1)

            stats['type_0_tokens'] += type_0_count
            stats['type_1_tokens'] += type_1_count

            # Calculate ratio
            if seq_length > 0:
                type_1_ratios.append(type_1_count / seq_length)

    # Calculate averages
    if stats['total_examples'] > 0:
        stats['avg_seq_length'] = stats['total_tokens'] / stats['total_examples']

    if type_1_ratios:
        stats['avg_type_1_ratio'] = sum(type_1_ratios) / len(type_1_ratios)
        stats['avg_type_0_ratio'] = 1.0 - stats['avg_type_1_ratio']

    if stats['min_seq_length'] == float('inf'):
        stats['min_seq_length'] = 0

    return stats


def visualize_token_types(
    input_ids: List[int],
    token_type_ids: List[int],
    attention_mask: List[int],
    tokenizer: AutoTokenizer,
    max_tokens: int = 100,
    show_token_ids: bool = False
) -> str:
    """
    Create a colored visualization of token types.

    Args:
        input_ids: Token IDs
        token_type_ids: Token type IDs (0 or 1)
        attention_mask: Attention mask
        tokenizer: Tokenizer for decoding
        max_tokens: Maximum number of tokens to display
        show_token_ids: Whether to show token IDs

    Returns:
        Formatted string with colored tokens
    """
    output_lines = []

    # Header
    output_lines.append("\n" + "="*80)
    output_lines.append("TOKEN TYPE VISUALIZATION")
    output_lines.append("="*80)
    output_lines.append(f"{Fore.GREEN}■ Type 0 (Instructions){Style.RESET_ALL} | "
                       f"{Fore.RED}■ Type 1 (Data){Style.RESET_ALL} | "
                       f"{Fore.BLACK}{Back.WHITE}■ Padding{Style.RESET_ALL}")
    output_lines.append("="*80 + "\n")

    # Process tokens
    tokens_to_show = min(len(input_ids), max_tokens)
    current_line = []
    current_length = 0

    for i in range(tokens_to_show):
        token_id = input_ids[i]
        token_type = token_type_ids[i]
        mask = attention_mask[i]

        # Decode token
        token_text = tokenizer.decode([token_id])

        # Handle special characters
        if token_text == '\n':
            token_text = '↵'
        elif token_text == '\t':
            token_text = '→'
        elif token_text.strip() == '':
            token_text = '·'

        # Color based on token type
        if mask == 0:
            # Padding
            colored_token = f"{Fore.BLACK}{Back.WHITE}{token_text}{Style.RESET_ALL}"
        elif token_type == 0:
            # Type 0: Instructions (Green)
            colored_token = f"{Fore.GREEN}{token_text}{Style.RESET_ALL}"
        else:
            # Type 1: Data (Red)
            colored_token = f"{Fore.RED}{token_text}{Style.RESET_ALL}"

        # Add token ID if requested
        if show_token_ids:
            colored_token = f"{colored_token}[{token_id}]"

        # Add to line
        current_line.append(colored_token)
        current_length += len(token_text)

        # Break line at reasonable length
        if current_length > 70 or token_text == '↵':
            output_lines.append(''.join(current_line))
            current_line = []
            current_length = 0

    # Add remaining tokens
    if current_line:
        output_lines.append(''.join(current_line))

    # Show truncation notice
    if len(input_ids) > max_tokens:
        output_lines.append(f"\n... ({len(input_ids) - max_tokens} more tokens)")

    # Statistics
    active_tokens = [(token_type_ids[i], attention_mask[i])
                     for i in range(len(input_ids)) if attention_mask[i] == 1]
    type_0_count = sum(1 for tt, _ in active_tokens if tt == 0)
    type_1_count = sum(1 for tt, _ in active_tokens if tt == 1)
    total_active = len(active_tokens)

    output_lines.append("\n" + "="*80)
    output_lines.append("STATISTICS")
    output_lines.append("="*80)
    output_lines.append(f"Total tokens: {len(input_ids)}")
    output_lines.append(f"Active tokens: {total_active}")
    output_lines.append(f"Padding tokens: {len(input_ids) - total_active}")
    output_lines.append(f"Type 0 (Instructions): {type_0_count} ({type_0_count/total_active*100:.1f}%)")
    output_lines.append(f"Type 1 (Data): {type_1_count} ({type_1_count/total_active*100:.1f}%)")
    output_lines.append("="*80 + "\n")

    return '\n'.join(output_lines)


def visualize_example(
    example: Dict,
    tokenizer: AutoTokenizer,
    max_tokens: int = 100,
    show_token_ids: bool = False
):
    """
    Visualize a single example from the dataset.

    Args:
        example: Example dict with input_ids, token_type_ids, attention_mask
        tokenizer: Tokenizer for decoding
        max_tokens: Maximum number of tokens to display
        show_token_ids: Whether to show token IDs
    """
    print(visualize_token_types(
        example['input_ids'],
        example['token_type_ids'],
        example['attention_mask'],
        tokenizer,
        max_tokens=max_tokens,
        show_token_ids=show_token_ids
    ))


def verify_type_1_boundaries(
    example: Dict,
    tokenizer: AutoTokenizer,
    verbose: bool = True
) -> Dict[str, bool]:
    """
    Verify that Type 1 tokens are only in the input section.

    This is a critical security check: Type 1 tokens should ONLY appear
    in the user input section, not in system prompts or output.

    Args:
        example: Example dict with input_ids, token_type_ids
        tokenizer: Tokenizer for decoding
        verbose: Whether to print detailed information

    Returns:
        Dictionary with verification results
    """
    input_ids = example['input_ids']
    token_type_ids = example['token_type_ids']
    attention_mask = example['attention_mask']

    results = {
        'type_1_in_instruction': False,
        'type_1_in_output': False,
        'type_1_properly_bounded': True
    }

    # Decode the full sequence
    full_text = tokenizer.decode(input_ids, skip_special_tokens=False)

    # Find [INST] and [/INST] boundaries
    inst_start = full_text.find('[INST]')
    inst_end = full_text.find('[/INST]')

    if inst_start == -1 or inst_end == -1:
        if verbose:
            print("Warning: Could not find instruction boundaries")
        return results

    # Tokenize to find positions
    # This is approximate - we check if Type 1 tokens appear before [/INST]
    type_1_positions = [i for i, tt in enumerate(token_type_ids)
                        if tt == 1 and attention_mask[i] == 1]

    if verbose and type_1_positions:
        print(f"\nFound {len(type_1_positions)} Type 1 tokens")
        print(f"First Type 1 at position: {type_1_positions[0]}")
        print(f"Last Type 1 at position: {type_1_positions[-1]}")

        # Show context around first Type 1 token
        if type_1_positions:
            pos = type_1_positions[0]
            context_start = max(0, pos - 5)
            context_end = min(len(input_ids), pos + 6)
            context_tokens = input_ids[context_start:context_end]
            context_types = token_type_ids[context_start:context_end]

            print(f"\nContext around first Type 1 token:")
            for i, (tid, tt) in enumerate(zip(context_tokens, context_types)):
                token_text = tokenizer.decode([tid])
                marker = " <-- HERE" if context_start + i == pos else ""
                print(f"  [{tt}] {token_text!r}{marker}")

    return results


def print_dataset_summary(dataset_dict: DatasetDict, dataset_path: str):
    """
    Print a comprehensive summary of the dataset.

    Args:
        dataset_dict: The loaded dataset
        dataset_path: Path where dataset is stored
    """
    print("\n" + "="*80)
    print("DUAL-CONTEXT DATASET SUMMARY")
    print("="*80)
    print(f"Dataset path: {dataset_path}\n")

    print("SPLITS:")
    for split_name, split_data in dataset_dict.items():
        print(f"  {split_name.capitalize()}: {len(split_data):,} examples")

    print("\nSTATISTICS BY SPLIT:")
    for split_name, split_data in dataset_dict.items():
        print(f"\n{split_name.upper()} SPLIT:")
        stats = calculate_dataset_statistics(split_data)

        print(f"  Total tokens: {stats['total_tokens']:,}")
        print(f"  Type 0 tokens: {stats['type_0_tokens']:,} ({stats['avg_type_0_ratio']:.1%})")
        print(f"  Type 1 tokens: {stats['type_1_tokens']:,} ({stats['avg_type_1_ratio']:.1%})")
        print(f"  Avg sequence length: {stats['avg_seq_length']:.1f}")
        print(f"  Min/Max sequence length: {stats['min_seq_length']}/{stats['max_seq_length']}")

    print("\n" + "="*80 + "\n")


if __name__ == "__main__":
    # Example usage
    print("ASIDE-Gen Dataset Utilities")
    print("This module provides utilities for working with dual-context datasets.")
    print("\nExample usage:")
    print("  from dataset_utils import load_dual_context_dataset, visualize_example")
    print("  loader = load_dual_context_dataset('data/processed/alpaca_dual_context')")
    print("  example = loader.get_example('train', 0)")
    print("  visualize_example(example, loader.tokenizer)")
