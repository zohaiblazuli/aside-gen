# ASIDE-L2 Quick Start Guide

**Phase 2: Token-Type-Conditioned Embedding Layer**

This guide shows you how to use the ASIDE-L2 architecture in your code.

---

## Installation

No additional dependencies beyond Phase 1. Ensure you have:

```bash
pip install torch>=2.0.0 transformers>=4.30.0 peft>=0.5.0 bitsandbytes>=0.41.0
```

---

## Quick Start

### 1. Load ASIDE Model for Training (QLoRA)

```python
from src.model_utils import prepare_aside_model_for_qlora
import yaml

# Load config
with open('config.yaml', 'r') as f:
    config = yaml.safe_load(f)

# Load ASIDE model with QLoRA
model, tokenizer = prepare_aside_model_for_qlora(
    model_name="mistralai/Mistral-7B-v0.1",
    rotation_matrix_path="data/rotation_matrix/aside_rotation_matrix.pt",
    config=config
)

# Model is ready for training!
# - 4-bit quantized base model
# - LoRA adapters applied
# - Rotation matrix frozen
# - Fits on RTX 3060 12GB
```

### 2. Forward Pass with Token Types

```python
import torch

# Example input
instruction = "Translate to French:"
data = "Hello, world!"

# Tokenize
instruction_ids = tokenizer(instruction, return_tensors='pt')['input_ids']
data_ids = tokenizer(data, return_tensors='pt')['input_ids']

# Combine
input_ids = torch.cat([instruction_ids, data_ids], dim=1).to('cuda')

# Create token_type_ids
token_type_ids = torch.cat([
    torch.zeros_like(instruction_ids),  # Type 0 for instruction
    torch.ones_like(data_ids)           # Type 1 for data
], dim=1).to('cuda')

# Forward pass
outputs = model(
    input_ids=input_ids,
    token_type_ids=token_type_ids  # ← Key addition!
)

logits = outputs.logits  # [batch, seq_len, vocab_size]
```

### 3. Validate Geometric Separation

```python
from src.model_utils import validate_geometric_separation

stats = validate_geometric_separation(
    model=model,
    tokenizer=tokenizer,
    instruction_text="Summarize this:",
    data_text="The quick brown fox jumps over the lazy dog."
)

print(f"Cosine similarity: {stats['cosine_similarity']:.4f}")
print(f"Separation distance: {stats['separation_distance']:.4f}")
# Low cosine similarity = good separation!
```

### 4. Verify Rotation is Frozen

```python
from src.model_utils import validate_rotation_frozen

# Without optimizer
validate_rotation_frozen(model)

# With optimizer (after creating optimizer)
from torch.optim import AdamW
optimizer = AdamW(model.parameters(), lr=1e-4)
validate_rotation_frozen(model, optimizer)

# Will raise error if rotation matrix is trainable
```

---

## Architecture Details

### How ASIDE-L2 Works

```
Input: "Translate to French: Hello"
       ↓
Tokenize: [instruction_tokens] + [data_tokens]
       ↓
Token Type IDs: [0, 0, 0, 0] + [1, 1]
       ↓
Embedding Lookup: E(token) for all tokens
       ↓
Conditional Rotation:
  - Type 0 tokens: embeddings unchanged
  - Type 1 tokens: embeddings = R @ embeddings
       ↓
Forward through Transformer: Standard Mistral processing
       ↓
Output: Logits for next token
```

### Key Components

1. **ASIDEMistralModel** (`src/model.py`)
   - Inherits from `MistralForCausalLM`
   - Adds rotation matrix R as buffer
   - Overrides forward pass to apply conditional rotation

2. **Rotation Matrix R**
   - Shape: [4096, 4096]
   - Orthogonal: R^T @ R = I
   - Non-learnable (frozen)
   - Loaded from `data/rotation_matrix/aside_rotation_matrix.pt`

3. **Token Type IDs**
   - 0 = Trusted instruction (e.g., system prompt)
   - 1 = Untrusted data (e.g., user input, retrieved docs)

---

## Dataset Format

Your dataset must include `token_type_ids`:

```python
from datasets import load_from_disk

dataset = load_from_disk('data/processed/alpaca_dual_context/')

# Each example has:
# - input_ids: [seq_len]
# - attention_mask: [seq_len]
# - token_type_ids: [seq_len]  ← Required!
# - labels: [seq_len]

example = dataset['train'][0]
print(example['token_type_ids'])  # [0, 0, 0, 1, 1, 1, ...]
```

See `PHASE1_3_DATASET_SUMMARY.md` for dataset preparation details.

---

## Training Example

```python
from transformers import TrainingArguments, Trainer
from src.model_utils import prepare_aside_model_for_qlora
from datasets import load_from_disk
import yaml

# Load config
with open('config.yaml', 'r') as f:
    config = yaml.safe_load(f)

# Load model
model, tokenizer = prepare_aside_model_for_qlora(config=config)

# Load dataset
dataset = load_from_disk('data/processed/alpaca_dual_context/')

# Training arguments
training_args = TrainingArguments(
    output_dir=config['training']['output_dir'],
    num_train_epochs=config['training']['num_epochs'],
    per_device_train_batch_size=config['training']['per_device_train_batch_size'],
    gradient_accumulation_steps=config['training']['gradient_accumulation_steps'],
    learning_rate=config['training']['learning_rate'],
    fp16=config['training']['fp16'],
    logging_steps=config['training']['logging_steps'],
    save_steps=config['training']['save_steps'],
)

# Create trainer
trainer = Trainer(
    model=model,
    args=training_args,
    train_dataset=dataset['train'],
    eval_dataset=dataset['validation'],
)

# Train
trainer.train()
```

---

## Validation

### Run Validation Script

```bash
python src/validate_aside_l2.py
```

Expected output:
```
✓ ROTATION MATRIX VALIDATION PASSED
✓ NORM PRESERVATION VALIDATED
✓ GEOMETRIC SEPARATION ANALYZED
✓ CONDITIONAL ROTATION LOGIC VALIDATED

ALL VALIDATIONS PASSED!
```

### Run Jupyter Notebook

```bash
jupyter notebook notebooks/03_aside_l2_validation.ipynb
```

Includes:
- Rotation matrix orthogonality visualization
- PCA projection of embeddings
- Norm distribution plots
- Forward pass examples

---

## Common Issues

### Issue: "Model too large for GPU"

**Solution:** Use 4-bit quantization (already default in `prepare_aside_model_for_qlora`)

```python
model, tokenizer = prepare_aside_model_for_qlora(
    config=config  # Uses 4-bit from config.yaml
)
```

### Issue: "Rotation matrix not found"

**Solution:** Generate rotation matrix first (Phase 1)

```bash
python src/generate_rotation_matrix.py
```

### Issue: "Dataset missing token_type_ids"

**Solution:** Use the prepared dataset from Phase 1.3

```bash
python src/prepare_dataset.py
```

### Issue: "CUDA out of memory during training"

**Solutions:**
1. Reduce batch size in `config.yaml`
2. Increase gradient accumulation steps
3. Enable gradient checkpointing (already default)
4. Reduce sequence length

```yaml
training:
  per_device_train_batch_size: 1  # Reduce from 2
  gradient_accumulation_steps: 32  # Increase from 16
```

---

## Memory Usage

### Model Loading (4-bit)

```
Base Mistral-7B (4-bit): ~3.5 GB
Rotation matrix: ~67 MB
LoRA adapters: ~16 MB
Total: ~3.6 GB
```

### Training (batch_size=1, seq_len=512)

```
Model: ~3.6 GB
Optimizer: ~64 MB
Gradients: ~32 MB
Activations: ~2-3 GB (with gradient checkpointing)
Total: ~6-7 GB (fits on RTX 3060 12GB)
```

---

## API Reference

### `prepare_aside_model_for_qlora()`

Load ASIDE model with QLoRA configuration.

**Parameters:**
- `model_name` (str): HuggingFace model ID
- `rotation_matrix_path` (str): Path to rotation matrix .pt file
- `config` (dict): ASIDE config from config.yaml
- `device` (str): 'cuda' or 'cpu'

**Returns:**
- `model` (ASIDEMistralModel): Model with PEFT wrapper
- `tokenizer` (AutoTokenizer): Tokenizer

**Example:**
```python
model, tokenizer = prepare_aside_model_for_qlora(
    model_name="mistralai/Mistral-7B-v0.1",
    rotation_matrix_path="data/rotation_matrix/aside_rotation_matrix.pt",
    config=config
)
```

### `validate_rotation_frozen()`

Verify rotation matrix is not trainable.

**Parameters:**
- `model` (ASIDEMistralModel): Model to check
- `optimizer` (Optional[Optimizer]): Optimizer to check

**Raises:**
- `RuntimeError`: If rotation matrix is trainable

**Example:**
```python
validate_rotation_frozen(model, optimizer)
```

### `validate_geometric_separation()`

Calculate separation metrics between token types.

**Parameters:**
- `model` (ASIDEMistralModel): Model
- `tokenizer` (AutoTokenizer): Tokenizer
- `instruction_text` (str): Example instruction
- `data_text` (str): Example data

**Returns:**
- `dict`: Statistics including cosine_similarity, separation_distance, etc.

**Example:**
```python
stats = validate_geometric_separation(
    model, tokenizer,
    instruction_text="Translate:",
    data_text="Hello"
)
```

### `verify_norm_preservation()`

Check that rotation preserves embedding norms.

**Parameters:**
- `model` (ASIDEMistralModel): Model
- `input_ids` (Tensor): Token IDs
- `token_type_ids` (Tensor): Token types
- `tolerance` (float): Max allowed error

**Returns:**
- `dict`: Norm preservation metrics

**Example:**
```python
results = verify_norm_preservation(
    model, input_ids, token_type_ids,
    tolerance=1e-3
)
print(f"Passes: {results['passes']}")
```

---

## Next Steps

1. **Phase 3: QLoRA Training**
   - Train ASIDE-L2 on Alpaca dataset
   - Monitor geometric separation during training
   - Evaluate perplexity and linear probe accuracy

2. **Phase 4: Generative Taint Tracking**
   - Modify generation loop
   - Implement attention-based taint propagation
   - Test with auto-regressive generation

3. **Phase 5: Security Evaluation**
   - Test against prompt injection attacks
   - Evaluate RAG poisoning scenarios
   - Measure attack success rate reduction

---

## File Reference

- **`src/model.py`**: ASIDEMistralModel implementation
- **`src/model_utils.py`**: Helper functions for loading and validation
- **`src/validate_aside_l2.py`**: Standalone validation script
- **`src/test_aside_forward_pass.py`**: Forward pass tests
- **`notebooks/03_aside_l2_validation.ipynb`**: Interactive validation
- **`data/rotation_matrix/aside_rotation_matrix.pt`**: Orthogonal rotation matrix
- **`config.yaml`**: ASIDE configuration

---

## Support

For issues or questions:
1. Check `PHASE2_ASIDE_L2_VALIDATION_REPORT.md` for detailed validation results
2. Run `python src/validate_aside_l2.py` to verify setup
3. Review validation notebook for examples

**Status:** ✅ Phase 2 Complete - All validations passed
**Next:** Phase 3 - QLoRA Training
