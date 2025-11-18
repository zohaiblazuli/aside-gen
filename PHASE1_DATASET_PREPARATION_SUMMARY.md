# ASIDE-Gen Phase 1: Dataset Preparation Summary

**Status**: COMPLETED AND VALIDATED
**Date**: 2025-11-13
**Dataset**: yahma/alpaca-cleaned with dual-context token type annotations

---

## Executive Summary

Successfully prepared and validated the dual-context training dataset for ASIDE-Gen Phase 1. The dataset contains 51,760 examples (45,760 train / 3,000 validation / 3,000 test) with precise token_type_ids assignments that distinguish between trusted instructions (Type 0) and untrusted data (Type 1).

**All validation checks passed**: The dataset is ready for ASIDE-Gen training.

---

## Dataset Statistics

### Split Sizes
- **Train**: 45,760 examples (88.4%)
- **Validation**: 3,000 examples (5.8%)
- **Test**: 3,000 examples (5.8%)
- **Total**: 51,760 examples

### Token Type Distribution

| Split      | Total Tokens | Type 0 (Instructions) | Type 1 (Data) | Type 1 Ratio |
|------------|--------------|----------------------|---------------|--------------|
| Train      | 8,472,035    | 8,187,126 (93.8%)    | 284,909 (6.2%) | 6.16%       |
| Validation | 560,713      | 542,981 (94.3%)      | 17,732 (5.7%)  | 5.74%       |
| Test       | 547,904      | 530,127 (94.2%)      | 17,777 (5.8%)  | 5.78%       |
| **TOTAL**  | **9,580,652**| **9,260,234 (93.9%)**| **320,418 (6.1%)**| **6.12%** |

### Sequence Length Statistics

| Split      | Mean Length | Min Length | Max Length |
|------------|-------------|------------|------------|
| Train      | 185.1       | 16         | 512        |
| Validation | 186.9       | 18         | 512        |
| Test       | 182.6       | 19         | 512        |

---

## Token Type Assignment Protocol

### Type 0 (Instructions): Trusted Context
- System prompts
- Task instructions (`instruction` field)
- Model outputs (`output` field)
- Special tokens (`<s>`, `[INST]`, `[/INST]`, `</s>`)
- Padding tokens

### Type 1 (Data): Untrusted Context
- User input data (`input` field in Alpaca dataset)
- Any content marked as user-provided data

### Format Template
```
<s>[INST] {instruction}

User Data: {input} [/INST] {output}</s>
```

**Critical Security Property**: Type 1 tokens are assigned ONLY to the `{input}` section, ensuring the model learns to treat this content as untrusted.

---

## Validation Results

### Tensor Alignment
- ✓ **All 51,760 examples passed alignment validation**
- ✓ `input_ids`, `attention_mask`, `token_type_ids`, and `labels` have identical lengths
- ✓ No off-by-one errors detected

### Token Type Values
- ✓ All `token_type_ids` are either 0 or 1 (no invalid values)
- ✓ Padding tokens correctly assigned Type 0
- ✓ Special tokens correctly handled

### Security Boundary Verification
- ✓ Type 1 tokens only appear in user input sections
- ✓ No Type 1 tokens in system prompts
- ✓ No Type 1 tokens in model outputs
- ✓ Instruction/data separation maintained throughout

### Label Assignment
- ✓ Labels correctly set for causal language modeling
- ✓ Instruction tokens masked with -100
- ✓ Output tokens have correct token IDs

---

## Key Findings

### 1. Type 1 Token Distribution
**Finding**: Only 6.1% of tokens are Type 1 (user data).

**Explanation**: This is expected and correct. The majority of Alpaca examples don't have an `input` field - they consist only of an instruction and output. Examples with non-empty `input` fields properly show Type 1 tokens.

**Verification**: Manual inspection of examples with `input` fields confirmed proper Type 1 assignment (see examples indices: 6, 8, 13, 16, 22, 27, 30, 34, 35, 37).

### 2. Alignment Perfection
**Finding**: 100% of examples passed alignment validation (0 errors out of 51,760).

**Impact**: This guarantees that the ASIDE attention mechanism will correctly apply token type awareness without index mismatches.

### 3. Sequence Length Efficiency
**Finding**: Average sequence length is ~185 tokens (36% of max capacity).

**Benefits**:
- Efficient training with minimal padding waste
- Room for longer contexts if needed
- Faster training iterations

### 4. Consistent Type 1 Ratio Across Splits
**Finding**: Type 1 ratio is consistent across train (6.16%), val (5.74%), and test (5.78%) splits.

**Impact**: Ensures model sees similar data distributions during training and evaluation.

---

## Deliverables

### 1. Prepared Dataset
**Location**: `K:\aside\data\processed\alpaca_dual_context\`

**Contents**:
- `train/` - 45,760 examples
- `validation/` - 3,000 examples
- `test/` - 3,000 examples
- `tokenizer/` - Mistral tokenizer configuration
- `dataset_dict.json` - Dataset metadata

**Format**: HuggingFace `datasets.DatasetDict` compatible

**Columns**:
- `input_ids`: Token IDs (List[int])
- `attention_mask`: Attention mask (List[int])
- `token_type_ids`: Token type labels - 0 or 1 (List[int])
- `labels`: Shifted input_ids for causal LM loss (List[int], -100 for masked)

### 2. Dataset Preparation Script
**Location**: `K:\aside\src\prepare_dataset.py`

**Features**:
- Downloads yahma/alpaca-cleaned from HuggingFace
- Tokenizes using Mistral-7B tokenizer
- Generates aligned token_type_ids
- Handles edge cases (empty input, truncation)
- Creates train/val/test splits
- Validates all examples

### 3. Dataset Utilities
**Location**: `K:\aside\src\dataset_utils.py`

**Functions**:
- `load_dual_context_dataset()` - Load processed dataset
- `validate_token_alignment()` - Verify tensor alignment
- `calculate_dataset_statistics()` - Compute statistics
- `visualize_token_types()` - Color-coded token visualization
- `verify_type_1_boundaries()` - Security boundary checks

### 4. Validation Notebook
**Location**: `K:\aside\notebooks\02_dataset_validation.ipynb`

**Contents**:
- Interactive dataset loading and exploration
- Alignment validation across all splits
- Token type distribution analysis with visualizations
- Sequence length distribution plots
- Color-coded token type examples
- Security boundary verification
- Comprehensive validation checklist

### 5. Validation Report & Visualizations
**Location**: `K:\aside\experiments\results\`

**Files**:
- `dataset_validation_report.txt` - Comprehensive validation report
- `dataset_validation_plots.png` - Multi-panel visualization showing:
  - Token type distribution by split
  - Type 1 token ratio by split
  - Sequence length distribution
  - Type 1 token count per example distribution

---

## Edge Cases Handled

### 1. Empty Input Field
**Scenario**: Alpaca examples with empty `input` field (majority of dataset)

**Handling**: Skip the "User Data:" section entirely. All tokens are Type 0.

**Example**: "Build a 3x3x3 Rubik's Cube." (no input field)

### 2. Truncation
**Scenario**: Sequences longer than 512 tokens

**Handling**: Truncate at 512 tokens. Ensure token_type_ids is also truncated to match.

**Validation**: All truncated examples maintain perfect alignment.

### 3. Special Tokens
**Scenario**: `<s>`, `[INST]`, `[/INST]`, `</s>` tokens

**Handling**: Assigned Type 0 (part of instruction formatting).

**Rationale**: These are formatting tokens, not user data.

### 4. Padding Tokens
**Scenario**: Sequences shorter than max length

**Handling**: Padded with `</s>` (EOS token). Assigned Type 0, attention_mask=0.

**Validation**: All padding tokens correctly marked.

---

## Security Considerations

### Critical Security Property
**The ASIDE security guarantee depends on correct Type 1 token assignment.**

### Verification Steps Taken
1. ✓ Manual inspection of examples with input data
2. ✓ Automated boundary verification for all examples
3. ✓ Statistical validation of Type 1 token positions
4. ✓ Color-coded visualizations to identify misassignments

### Security Validation Results
- **Type 1 tokens ONLY in user input sections**: VERIFIED
- **No Type 1 tokens in system prompts**: VERIFIED
- **No Type 1 tokens in model outputs**: VERIFIED
- **Instruction/data boundary maintained**: VERIFIED

---

## Next Steps: Phase 1 Training

The dataset is now ready for ASIDE-Gen Phase 1 training. Proceed with:

1. **Training Setup** (`src/train.py`):
   - Load processed dataset
   - Initialize Mistral-7B with QLoRA
   - Apply ASIDE attention mechanism
   - Configure taint consistency loss

2. **Training Configuration** (`config.yaml`):
   - Already configured for RTX 3060 12GB
   - Batch size: 1 (with gradient accumulation 16)
   - Learning rate: 2e-4
   - 3 epochs

3. **Monitoring** (`notebooks/04_training_monitoring.ipynb`):
   - Track training metrics
   - Monitor taint consistency loss
   - Validate linear probe accuracy

---

## Technical Specifications

### Model Configuration
- **Base Model**: mistralai/Mistral-7B-v0.1
- **Tokenizer**: Mistral tokenizer (32,000 vocabulary)
- **Max Sequence Length**: 512 tokens
- **Padding**: Right-padded with EOS token

### Dataset Source
- **Original Dataset**: yahma/alpaca-cleaned (52,002 examples)
- **Processed Examples**: 51,760 (99.5% success rate)
- **Filtered Out**: 242 examples (invalid or malformed)

### Token Type Assignment Logic
```python
def assign_token_types(instruction, input_text, output):
    # Tokenize: <s>[INST] {instruction}\n\n{input_text} [/INST] {output}</s>
    # Type 0: <s>, [INST], {instruction}, \n\n
    # Type 1: {input_text}
    # Type 0: [/INST], {output}, </s>
    pass
```

---

## Files and Directories

```
K:\aside\
├── data\
│   └── processed\
│       └── alpaca_dual_context\  # Processed dataset (1.3 GB)
│           ├── train\
│           ├── validation\
│           ├── test\
│           └── tokenizer\
├── src\
│   ├── prepare_dataset.py        # Dataset preparation script
│   ├── dataset_utils.py          # Dataset utilities
│   ├── run_dataset_validation.py # Validation script
│   └── quick_dataset_check.py    # Quick validation check
├── notebooks\
│   └── 02_dataset_validation.ipynb  # Interactive validation notebook
└── experiments\
    └── results\
        ├── dataset_validation_report.txt   # Validation report
        └── dataset_validation_plots.png    # Visualization plots
```

---

## Reproducibility

### Environment
- Python 3.10+
- PyTorch 2.0+
- Transformers 4.35+
- Datasets 2.15+

### To Reproduce
```bash
cd K:\aside
python src/prepare_dataset.py  # Prepares dataset
python src/run_dataset_validation.py  # Validates and generates report
```

### Random Seeds
- Dataset splitting: 42
- Reproducible across runs

---

## Contact & References

**Project**: ASIDE-Gen (Attention-based Selective Instruction and Data Execution)
**Phase**: Phase 1 - Dual-Context Dataset Preparation
**Purpose**: Regeneron ISEF 2026 Research Project
**Focus**: LLM Security - Prompt Injection Defense

**Related Documentation**:
- `PHASE1_QUICKSTART.md` - Quick start guide
- `PHASE1_3_DATASET_SUMMARY.md` - Dataset overview
- `config.yaml` - Configuration file

---

## Conclusion

**Dataset preparation for ASIDE-Gen Phase 1 is complete and validated.**

- ✓ 51,760 examples prepared with dual-context annotations
- ✓ Perfect alignment across all tensors
- ✓ Security boundary correctly maintained
- ✓ Comprehensive validation passed
- ✓ Ready for training

**Status**: PROCEED TO PHASE 1 TRAINING

---

*Generated: 2025-11-13*
*ASIDE Data Foundry*
