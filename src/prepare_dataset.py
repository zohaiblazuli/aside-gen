#!/usr/bin/env python3
"""
ASIDE-Gen Dataset Preparation Script
Phase 1.3: Dual-Context Training Dataset with Token Type Assignments

This script prepares the yahma/alpaca-cleaned dataset with precise token_type_ids:
- Type 0: System prompts/instructions (trusted)
- Type 1: User inputs/data (untrusted)

Critical for ASIDE's security guarantee: Type 1 tokens must be precisely assigned
to untrusted data only.
"""

import os
import sys
from pathlib import Path
from typing import Dict, List, Tuple, Optional
import yaml
import torch
from datasets import load_dataset, Dataset, DatasetDict
from transformers import AutoTokenizer
from tqdm import tqdm
import logging

# Setup logging
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s'
)
logger = logging.getLogger(__name__)


class DualContextDatasetPreparator:
    """
    Prepares datasets with dual-context token type assignments for ASIDE-Gen.

    Token Type Assignment:
    - Type 0: Instructions, system prompts, special tokens, output
    - Type 1: User input data (untrusted content)
    """

    def __init__(self, config_path: str = "config.yaml"):
        """Initialize the dataset preparator with configuration."""
        self.config = self._load_config(config_path)
        self.tokenizer = self._load_tokenizer()

        # Extract config parameters
        self.max_length = self.config['dataset']['max_length']
        self.train_size = self.config['dataset']['train_size']
        self.val_size = self.config['dataset']['val_size']
        self.test_size = self.config['dataset']['test_size']

        # Output directory
        self.output_dir = Path(self.config['paths']['data_dir']) / "processed" / "alpaca_dual_context"
        self.output_dir.mkdir(parents=True, exist_ok=True)

        logger.info(f"Initialized DualContextDatasetPreparator")
        logger.info(f"Model: {self.config['model']['name']}")
        logger.info(f"Max length: {self.max_length}")
        logger.info(f"Output directory: {self.output_dir}")

    def _load_config(self, config_path: str) -> Dict:
        """Load configuration from YAML file."""
        with open(config_path, 'r') as f:
            config = yaml.safe_load(f)
        return config

    def _load_tokenizer(self) -> AutoTokenizer:
        """Load the Mistral tokenizer."""
        model_name = self.config['model']['name']
        logger.info(f"Loading tokenizer: {model_name}")
        tokenizer = AutoTokenizer.from_pretrained(model_name)

        # Ensure pad token is set
        if tokenizer.pad_token is None:
            tokenizer.pad_token = tokenizer.eos_token
            tokenizer.pad_token_id = tokenizer.eos_token_id

        return tokenizer

    def _format_prompt(self, instruction: str, input_text: str, output: str) -> str:
        """
        Format the prompt using Mistral's chat template.

        Template: <s>[INST] {instruction}\n\n{input} [/INST] {output}</s>
        """
        # Handle empty input field
        if input_text.strip():
            full_instruction = f"{instruction}\n\n{input_text}"
        else:
            full_instruction = instruction

        # Mistral format
        prompt = f"<s>[INST] {full_instruction} [/INST] {output}</s>"
        return prompt

    def _create_token_type_ids(
        self,
        instruction: str,
        input_text: str,
        output: str,
        input_ids: List[int],
        attention_mask: List[int]
    ) -> List[int]:
        """
        Create token_type_ids aligned with input_ids.

        Assignment logic:
        - <s>, [INST], [/INST], </s> → Type 0
        - {instruction} tokens → Type 0 (trusted system prompt)
        - {input} tokens → Type 1 (UNTRUSTED USER DATA)
        - {output} tokens → Type 0 (model learns to generate correct output)

        Args:
            instruction: The task description
            input_text: Additional context/data (untrusted)
            output: Expected response
            input_ids: Tokenized input_ids from tokenizer
            attention_mask: Attention mask (1 for active tokens, 0 for padding)

        Returns:
            List of token type IDs (0 or 1) aligned with input_ids
        """
        # Initialize token_type_ids with all zeros
        token_type_ids = [0] * len(input_ids)

        # If no input data, all tokens remain Type 0
        if not input_text.strip():
            return token_type_ids

        # Find where active tokens start (account for left-padding)
        active_start = 0
        for i, mask in enumerate(attention_mask):
            if mask == 1:
                active_start = i
                break

        # Build components to tokenize
        instruction_part = f"{instruction}\n\n"

        # Tokenize the components IN CONTEXT to get accurate token counts
        # This is critical because tokenizer behavior depends on context
        prefix = f"<s>[INST] {instruction_part}"
        full_with_input = f"{prefix}{input_text} [/INST]"

        # Tokenize both versions
        tokens_prefix = self.tokenizer.encode(prefix, add_special_tokens=False)
        tokens_full = self.tokenizer.encode(full_with_input, add_special_tokens=False)

        # The input tokens are the difference
        # tokens_full should be: tokens_prefix + input_tokens + inst_end_tokens
        # We can find where input starts and ends

        # Tokenize the ending to know its length
        tokens_inst_end = self.tokenizer.encode(" [/INST]", add_special_tokens=False)

        # Input section is: tokens_full[len(tokens_prefix) : len(tokens_full) - len(tokens_inst_end)]
        input_start_offset = len(tokens_prefix)
        input_end_offset = len(tokens_full) - len(tokens_inst_end)
        input_length = input_end_offset - input_start_offset

        # Now find this position in the actual input_ids
        # Active tokens start at active_start
        # Skip initial <s> tokens
        idx = active_start
        while idx < len(input_ids) and input_ids[idx] == self.tokenizer.bos_token_id:
            idx += 1

        # Now idx points to the first non-BOS token
        # We need to find where the prefix ends and input begins
        # The prefix tokens are at positions [idx : idx + len(tokens_prefix)]
        # Input tokens are at [idx + input_start_offset : idx + input_end_offset]

        start_pos = idx + input_start_offset
        end_pos = idx + input_end_offset

        # Mark Type 1 tokens
        for i in range(start_pos, end_pos):
            if i < len(token_type_ids):
                token_type_ids[i] = 1

        # Validate length
        assert len(token_type_ids) == len(input_ids), \
            f"Length mismatch: token_type_ids={len(token_type_ids)}, input_ids={len(input_ids)}"

        return token_type_ids

    def _process_example(self, example: Dict) -> Optional[Dict]:
        """
        Process a single example from the dataset.

        Args:
            example: Dict with 'instruction', 'input', 'output' fields

        Returns:
            Processed example with input_ids, attention_mask, token_type_ids, labels
            Returns None if example is invalid or too long
        """
        instruction = example.get('instruction', '').strip()
        input_text = example.get('input', '').strip()
        output = example.get('output', '').strip()

        # Skip invalid examples
        if not instruction or not output:
            return None

        # Format the prompt
        full_prompt = self._format_prompt(instruction, input_text, output)

        # Tokenize
        encoding = self.tokenizer(
            full_prompt,
            max_length=self.max_length,
            truncation=True,
            padding='max_length',
            return_tensors='pt'
        )

        input_ids = encoding['input_ids'][0].tolist()
        attention_mask = encoding['attention_mask'][0].tolist()

        # Create token_type_ids
        token_type_ids = self._create_token_type_ids(
            instruction, input_text, output, input_ids, attention_mask
        )

        # Pad token_type_ids should be Type 0
        for i, (token_id, mask) in enumerate(zip(input_ids, attention_mask)):
            if mask == 0:  # Padding token
                token_type_ids[i] = 0

        # Create labels for language modeling
        # Only compute loss on output tokens
        # Find [/INST] position
        inst_end_tokens = self.tokenizer.encode(" [/INST] ", add_special_tokens=False)
        labels = [-100] * len(input_ids)

        # Find the output section (after [/INST])
        # Simple approach: mark everything after a certain point as labels
        # For now, we'll use a simpler approach: copy input_ids and mask instruction part
        try:
            # Find the [/INST] token sequence
            for i in range(len(input_ids) - len(inst_end_tokens)):
                if input_ids[i:i+len(inst_end_tokens)] == inst_end_tokens:
                    # Found [/INST], labels start after it
                    label_start = i + len(inst_end_tokens)
                    for j in range(label_start, len(input_ids)):
                        if attention_mask[j] == 1:  # Not padding
                            labels[j] = input_ids[j]
                    break
        except Exception as e:
            logger.warning(f"Failed to create labels: {e}")
            # Fallback: no labels
            pass

        return {
            'input_ids': input_ids,
            'attention_mask': attention_mask,
            'token_type_ids': token_type_ids,
            'labels': labels
        }

    def prepare_dataset(self) -> DatasetDict:
        """
        Load and prepare the complete dataset with dual-context annotations.

        Returns:
            DatasetDict with train, validation, and test splits
        """
        logger.info("Loading yahma/alpaca-cleaned dataset...")
        dataset = load_dataset("yahma/alpaca-cleaned")

        # The dataset has a 'train' split
        full_dataset = dataset['train']
        logger.info(f"Loaded {len(full_dataset)} examples")

        # Process all examples
        logger.info("Processing examples with dual-context token types...")
        processed_examples = []

        for example in tqdm(full_dataset, desc="Processing"):
            processed = self._process_example(example)
            if processed is not None:
                processed_examples.append(processed)

        logger.info(f"Successfully processed {len(processed_examples)} examples")

        # Create dataset
        processed_dataset = Dataset.from_dict({
            'input_ids': [ex['input_ids'] for ex in processed_examples],
            'attention_mask': [ex['attention_mask'] for ex in processed_examples],
            'token_type_ids': [ex['token_type_ids'] for ex in processed_examples],
            'labels': [ex['labels'] for ex in processed_examples]
        })

        # Split dataset
        logger.info("Splitting dataset...")
        total_size = len(processed_dataset)

        # Ensure we don't exceed available data
        train_size = min(self.train_size, total_size - self.val_size - self.test_size)
        val_size = self.val_size
        test_size = self.test_size

        # Create splits
        train_dataset = processed_dataset.select(range(train_size))
        val_dataset = processed_dataset.select(range(train_size, train_size + val_size))
        test_dataset = processed_dataset.select(range(
            train_size + val_size,
            train_size + val_size + test_size
        ))

        dataset_dict = DatasetDict({
            'train': train_dataset,
            'validation': val_dataset,
            'test': test_dataset
        })

        logger.info(f"Split sizes - Train: {len(train_dataset)}, "
                   f"Val: {len(val_dataset)}, Test: {len(test_dataset)}")

        return dataset_dict

    def validate_dataset(self, dataset_dict: DatasetDict) -> Dict:
        """
        Validate the processed dataset.

        Checks:
        1. Alignment: len(input_ids) == len(token_type_ids) == len(attention_mask)
        2. Token type values: only 0 or 1
        3. Statistics: Type 0/1 distribution

        Returns:
            Dictionary with validation results and statistics
        """
        logger.info("Validating dataset...")

        results = {
            'alignment_errors': 0,
            'invalid_token_types': 0,
            'total_examples': 0,
            'type_0_count': 0,
            'type_1_count': 0,
            'avg_sequence_length': 0.0,
            'avg_type_1_ratio': 0.0
        }

        total_seq_len = 0
        type_1_ratios = []

        for split_name, split_data in dataset_dict.items():
            logger.info(f"Validating {split_name} split...")

            for idx, example in enumerate(tqdm(split_data, desc=f"Validating {split_name}")):
                results['total_examples'] += 1

                input_ids = example['input_ids']
                attention_mask = example['attention_mask']
                token_type_ids = example['token_type_ids']

                # Check alignment
                if len(input_ids) != len(token_type_ids) or len(input_ids) != len(attention_mask):
                    results['alignment_errors'] += 1
                    logger.error(f"Alignment error in {split_name}[{idx}]: "
                               f"input_ids={len(input_ids)}, "
                               f"token_type_ids={len(token_type_ids)}, "
                               f"attention_mask={len(attention_mask)}")

                # Check token type values
                for tt in token_type_ids:
                    if tt not in [0, 1]:
                        results['invalid_token_types'] += 1
                        break

                # Calculate statistics (only for non-padding tokens)
                active_tokens = [(tt, mask) for tt, mask in zip(token_type_ids, attention_mask) if mask == 1]
                if active_tokens:
                    type_0 = sum(1 for tt, _ in active_tokens if tt == 0)
                    type_1 = sum(1 for tt, _ in active_tokens if tt == 1)
                    results['type_0_count'] += type_0
                    results['type_1_count'] += type_1
                    total_seq_len += len(active_tokens)

                    if len(active_tokens) > 0:
                        type_1_ratios.append(type_1 / len(active_tokens))

        # Calculate averages
        if results['total_examples'] > 0:
            results['avg_sequence_length'] = total_seq_len / results['total_examples']
        if type_1_ratios:
            results['avg_type_1_ratio'] = sum(type_1_ratios) / len(type_1_ratios)

        # Log results
        logger.info("Validation Results:")
        logger.info(f"  Total examples: {results['total_examples']}")
        logger.info(f"  Alignment errors: {results['alignment_errors']}")
        logger.info(f"  Invalid token types: {results['invalid_token_types']}")
        logger.info(f"  Type 0 tokens: {results['type_0_count']}")
        logger.info(f"  Type 1 tokens: {results['type_1_count']}")
        logger.info(f"  Avg sequence length: {results['avg_sequence_length']:.2f}")
        logger.info(f"  Avg Type 1 ratio: {results['avg_type_1_ratio']:.2%}")

        return results

    def save_dataset(self, dataset_dict: DatasetDict):
        """Save the processed dataset to disk."""
        logger.info(f"Saving dataset to {self.output_dir}...")
        dataset_dict.save_to_disk(str(self.output_dir))
        logger.info("Dataset saved successfully!")

        # Save tokenizer for reference
        tokenizer_dir = self.output_dir / "tokenizer"
        self.tokenizer.save_pretrained(str(tokenizer_dir))
        logger.info(f"Tokenizer saved to {tokenizer_dir}")


def main():
    """Main execution function."""
    # Set random seed for reproducibility
    torch.manual_seed(42)

    # Initialize preparator
    preparator = DualContextDatasetPreparator(config_path="config.yaml")

    # Prepare dataset
    dataset_dict = preparator.prepare_dataset()

    # Validate dataset
    validation_results = preparator.validate_dataset(dataset_dict)

    # Save dataset
    preparator.save_dataset(dataset_dict)

    # Print summary
    print("\n" + "="*80)
    print("DATASET PREPARATION COMPLETE")
    print("="*80)
    print(f"\nDataset saved to: {preparator.output_dir}")
    print(f"\nSplits:")
    print(f"  Train: {len(dataset_dict['train'])} examples")
    print(f"  Validation: {len(dataset_dict['validation'])} examples")
    print(f"  Test: {len(dataset_dict['test'])} examples")
    print(f"\nToken Type Distribution:")
    print(f"  Type 0 (Instructions): {validation_results['type_0_count']:,} tokens")
    print(f"  Type 1 (Data): {validation_results['type_1_count']:,} tokens")
    print(f"  Type 1 Ratio: {validation_results['avg_type_1_ratio']:.2%}")
    print(f"\nValidation:")
    print(f"  Alignment errors: {validation_results['alignment_errors']}")
    print(f"  Invalid token types: {validation_results['invalid_token_types']}")
    print(f"  Average sequence length: {validation_results['avg_sequence_length']:.2f}")
    print("\n" + "="*80)


if __name__ == "__main__":
    main()
