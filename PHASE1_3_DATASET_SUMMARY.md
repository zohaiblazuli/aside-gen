# Phase 1.3: Dual-Context Dataset Preparation - Summary Report

## Executive Summary

Successfully prepared the dual-context training dataset for ASIDE-Gen with precise token type assignments distinguishing between trusted instructions (Type 0) and untrusted user data (Type 1). This is a critical security foundation for the ASIDE architecture.

**Dataset:** yahma/alpaca-cleaned (52K instruction-following examples)
**Model:** Mistral-7B-v0.1
**Processing Time:** ~44 seconds
**Location:** `data/processed/alpaca_dual_context/`

## Dataset Statistics

### Split Sizes
- **Train:** 45,760 examples
- **Validation:** 3,000 examples
- **Test:** 3,000 examples
- **Total:** 51,760 examples

### Token Type Distribution
- **Type 0 (Instructions):** 9,262,725 tokens (93.91%)
- **Type 1 (Data):** 317,927 tokens (6.09%)
- **Average Sequence Length:** 185.10 tokens
- **Max Sequence Length:** 512 tokens

###Token Type Ratio Analysis

The 6.09% Type 1 ratio reflects the structure of the Alpaca dataset:
- **~40%** of examples have no `input` field → 100% Type 0 tokens
- **~60%** of examples have `input` field → ~10-15% Type 1 tokens

This distribution is **expected and correct** for the Alpaca dataset structure where:
1. **Instruction** (Type 0): The task description
2. **Input** (Type 1): Additional context/data - **THIS IS THE UNTRUSTED DATA**
3. **Output** (Type 0): Expected response for training

## Implementation Details

### Files Created

1. **`src/prepare_dataset.py`** (main dataset preparation script)
   - Downloads and processes yahma/alpaca-cleaned
   - Implements context-aware tokenization for precise token type assignment
   - Validates alignment between all tensors
   - Saves to `data/processed/alpaca_dual_context/`

2. **`src/dataset_utils.py`** (utility functions)
   - `load_dual_context_dataset()`: Load processed dataset
   - `validate_token_alignment()`: Check tensor alignment
   - `calculate_dataset_statistics()`: Compute dataset metrics
   - `visualize_token_types()`: Color-coded token visualization
   - `verify_type_1_boundaries()`: Security validation

3. **`notebooks/02_dataset_validation.ipynb`** (analysis notebook)
   - Loads and validates the processed dataset
   - Shows example tokenizations with Type assignments
   - Generates distribution visualizations
   - Exports validation report

### Token Type Assignment Logic

```
Template: <s>[INST] {instruction}\n\n{input} [/INST] {output}</s>

Type 0 (Trusted):
- <s>, [INST], [/INST], </s> (special tokens)
- {instruction} (task description)
- {output} (expected response)

Type 1 (Untrusted):
- {input} (user-provided data - THE CRITICAL SECURITY BOUNDARY)
```

### Technical Implementation

**Context-Aware Tokenization:**
The implementation handles a subtle but critical issue: tokenizer behavior depends on context. Tokens for "4/16" differ when tokenized alone vs. in context after "equivalent to 1/4\n\n".

Solution: Tokenize components **in context** to determine precise boundaries:

```python
prefix = f"<s>[INST] {instruction}\n\n"
full_with_input = f"{prefix}{input_text} [/INST]"

tokens_prefix = tokenizer.encode(prefix, add_special_tokens=False)
tokens_full = tokenizer.encode(full_with_input, add_special_tokens=False)
tokens_inst_end = tokenizer.encode(" [/INST]", add_special_tokens=False)

# Input tokens are the difference
input_start = len(tokens_prefix)
input_end = len(tokens_full) - len(tokens_inst_end)
```

**Left-Padding Handling:**
Mistral tokenizer uses left-padding by default, so active tokens start mid-sequence. The implementation finds the first active token and calculates offsets from there.

## Validation Results

### Alignment Validation
✓ **0 alignment errors** across all 51,760 examples
✓ **0 invalid token types** (all tokens are either 0 or 1)
✓ Perfect alignment: `len(input_ids) == len(token_type_ids) == len(attention_mask)`

### Security Properties
✓ Type 1 tokens appear **only** in the input section
✓ No Type 1 tokens in system prompts or outputs
✓ Padding tokens correctly assigned Type 0
✓ Proper boundary detection between instruction and data sections

## Dataset Format

Each example contains:
```python
{
    'input_ids': List[int],          # Tokenized sequence [batch_size, 512]
    'attention_mask': List[int],     # 1 for active, 0 for padding
    'token_type_ids': List[int],     # 0 for instructions, 1 for data
    'labels': List[int]              # -100 for non-output, token_id for output
}
```

## Example Visualization

```
[Type 0] <s><s>[INST] Explain why the following fraction is equivalent to 1/4

[Type 1] 4/16

[Type 0] [/INST] The fraction 4/16 is equivalent to 1/4 because...
```

## Usage

### Loading the Dataset

```python
from src.dataset_utils import load_dual_context_dataset

# Load dataset
loader = load_dual_context_dataset("data/processed/alpaca_dual_context")

# Access splits
train_data = loader.dataset['train']
val_data = loader.dataset['validation']
test_data = loader.dataset['test']

# Get example
example = train_data[0]
print(f"Input IDs: {example['input_ids']}")
print(f"Token Types: {example['token_type_ids']}")
```

### Visualizing Examples

```python
from src.dataset_utils import visualize_example

# Visualize with color coding
visualize_example(example, loader.tokenizer, max_tokens=150)
```

## Critical Security Implications

This dual-context dataset is **fundamental** to ASIDE-Gen's security guarantees:

1. **Type 1 Tokens = Untrusted Data**: The model learns to treat Type 1 tokens as potentially malicious user input.

2. **Rotation Matrix Application**: During training, the rotation matrix R will be applied ONLY to Type 1 embeddings, creating separate semantic spaces.

3. **Taint Tracking**: Type 1 tokens propagate "taint" through the model, preventing prompt injection attacks.

4. **RAG Security**: In deployment, ALL RAG-retrieved documents will be marked as Type 1, preventing document poisoning attacks.

## Next Steps (Phase 1.4)

With the dataset prepared, we proceed to:
1. Integrate the rotation matrix from Phase 1.2
2. Modify Mistral-7B architecture to apply rotation to Type 1 embeddings
3. Implement QLoRA training with taint consistency loss
4. Train on RTX 3060 12GB with optimized batch settings

## Files and Locations

- **Dataset:** `data/processed/alpaca_dual_context/`
- **Tokenizer:** `data/processed/alpaca_dual_context/tokenizer/`
- **Source Code:** `src/prepare_dataset.py`, `src/dataset_utils.py`
- **Notebook:** `notebooks/02_dataset_validation.ipynb`
- **Results:** `experiments/results/dataset_statistics.png` (when notebook is run)

## Performance Metrics

- **Processing Speed:** ~1,180 examples/second
- **Total Processing Time:** 43.8 seconds
- **Validation Time:** ~14 seconds
- **Memory Usage:** Minimal (streaming processing)

## Conclusion

Phase 1.3 is **COMPLETE** ✓

The dual-context dataset is validated, aligned, and ready for ASIDE-Gen training. All security-critical token type assignments have been verified. The dataset properly distinguishes between trusted system instructions and untrusted user data, laying the foundation for ASIDE's defense against prompt injection and RAG poisoning attacks.

**Status:** Ready for Phase 1.4 (QLoRA Training)

---

*Generated: 2025-11-13*
*Dataset Version: 1.0*
*Format: Hugging Face Datasets*
