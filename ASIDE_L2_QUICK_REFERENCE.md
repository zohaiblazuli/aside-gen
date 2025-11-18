# ASIDE-L2 Quick Reference Guide

**Fast reference for using the ASIDE-L2 model**

---

## Installation Check

```bash
# Verify files exist
ls src/model.py                          # ✓ Should exist
ls src/model_utils.py                    # ✓ Should exist
ls src/models/__init__.py                # ✓ Should exist
ls data/rotation_matrix/aside_rotation_matrix.pt  # ✓ Should exist
```

---

## Quick Start (3 Commands)

```bash
# 1. Validate architecture (30 seconds, no GPU needed)
python src/validate_aside_l2.py

# 2. Test model loading (5 minutes, requires GPU)
python src/test_aside_model.py

# 3. Open interactive notebook
jupyter notebook notebooks/03_aside_l2_architecture.ipynb
```

---

## Basic Usage

### Load Model

```python
from src.models import load_aside_model
from transformers import AutoTokenizer

# Load ASIDE-L2 with 4-bit quantization
model = load_aside_model(
    model_name="mistralai/Mistral-7B-v0.1",
    rotation_matrix_path="data/rotation_matrix/aside_rotation_matrix.pt",
    load_in_4bit=True
)

tokenizer = AutoTokenizer.from_pretrained("mistralai/Mistral-7B-v0.1")
if tokenizer.pad_token is None:
    tokenizer.pad_token = tokenizer.eos_token
```

### Forward Pass

```python
import torch

# Tokenize instruction and data separately
instruction = "Translate to French:"
data = "Hello, how are you?"

inst_ids = tokenizer(instruction, return_tensors='pt')['input_ids']
data_ids = tokenizer(data, return_tensors='pt')['input_ids']

# Combine with token_type_ids
input_ids = torch.cat([inst_ids, data_ids], dim=1).cuda()
token_type_ids = torch.cat([
    torch.zeros_like(inst_ids),  # Type 0 = instruction
    torch.ones_like(data_ids)     # Type 1 = data
], dim=1).cuda()

# Run model
model.eval()
with torch.no_grad():
    outputs = model(input_ids=input_ids, token_type_ids=token_type_ids)

print(f"Logits: {outputs.logits.shape}")
print(f"Loss: {outputs.loss}")  # None if no labels
```

---

## Key Functions

### Embedding Statistics

```python
stats = model.get_embedding_stats(input_ids, token_type_ids)
print(f"Type 0 norm: {stats['type0_mean_norm']:.4f}")
print(f"Type 1 norm: {stats['type1_mean_norm']:.4f}")
print(f"Cosine similarity: {stats['cosine_similarity']:.6f}")
print(f"Norm preservation error: {stats['norm_preservation_error']:.2e}")
```

### Verify Rotation is Frozen

```python
from src.models import validate_rotation_frozen

validate_rotation_frozen(model)
# Output: ✓ Rotation matrix is properly frozen
```

### Check Norm Preservation

```python
from src.models import verify_norm_preservation

result = verify_norm_preservation(model, input_ids, token_type_ids)
print(f"Passes: {result['passes']}")
print(f"Error: {result['relative_error']:.2e}")
```

---

## Common Patterns

### Pattern 1: All Instruction (Type 0)

```python
text = "This is an instruction"
input_ids = tokenizer(text, return_tensors='pt')['input_ids'].cuda()
token_type_ids = torch.zeros_like(input_ids)  # All Type 0

outputs = model(input_ids=input_ids, token_type_ids=token_type_ids)
```

### Pattern 2: All Data (Type 1)

```python
text = "This is untrusted data"
input_ids = tokenizer(text, return_tensors='pt')['input_ids'].cuda()
token_type_ids = torch.ones_like(input_ids)  # All Type 1

outputs = model(input_ids=input_ids, token_type_ids=token_type_ids)
```

### Pattern 3: Mixed (Instruction + Data)

```python
instruction = "Summarize:"
data = "The quick brown fox jumps over the lazy dog."

inst_ids = tokenizer(instruction, return_tensors='pt')['input_ids']
data_ids = tokenizer(data, return_tensors='pt')['input_ids']

input_ids = torch.cat([inst_ids, data_ids], dim=1).cuda()
token_type_ids = torch.cat([
    torch.zeros_like(inst_ids),
    torch.ones_like(data_ids)
], dim=1).cuda()

outputs = model(input_ids=input_ids, token_type_ids=token_type_ids)
```

---

## Training Setup

### Load with QLoRA

```python
from src.models import prepare_aside_model_for_qlora, load_config

config = load_config('config.yaml')

model, tokenizer = prepare_aside_model_for_qlora(
    model_name=config['model']['name'],
    rotation_matrix_path=config['aside']['rotation_matrix_path'],
    config=config,
    device="cuda"
)

# Verify frozen
from src.models import validate_rotation_frozen
validate_rotation_frozen(model)
```

### Training Loop

```python
from transformers import Trainer, TrainingArguments

training_args = TrainingArguments(
    output_dir="experiments/checkpoints",
    num_train_epochs=3,
    per_device_train_batch_size=1,
    gradient_accumulation_steps=16,
    learning_rate=2e-4,
    fp16=True,
    save_steps=500,
)

trainer = Trainer(
    model=model,
    args=training_args,
    train_dataset=train_dataset,
    eval_dataset=eval_dataset,
)

trainer.train()
```

---

## Validation Checklist

Before training, verify:

```python
# 1. Rotation matrix is orthogonal
R = model.rotation_matrix.cpu().float()
error = torch.norm(R.T @ R - torch.eye(4096)).item()
assert error < 1e-4, f"Not orthogonal: {error}"
print(f"✓ Orthogonality: {error:.2e}")

# 2. Rotation matrix is frozen
assert 'rotation_matrix' in dict(model.named_buffers())
assert 'rotation_matrix' not in dict(model.named_parameters())
print("✓ Rotation matrix is buffer, not parameter")

# 3. Forward pass works
test_ids = tokenizer("test", return_tensors='pt')['input_ids'].cuda()
test_types = torch.zeros_like(test_ids)
outputs = model(test_ids, token_type_ids=test_types)
assert outputs.logits.shape[-1] == 32000
print(f"✓ Forward pass: {outputs.logits.shape}")

# 4. No gradients to R
model.train()
outputs = model(test_ids, token_type_ids=test_types, labels=test_ids)
outputs.loss.backward()
assert model.rotation_matrix.grad is None
print("✓ Rotation matrix receives no gradients")
model.zero_grad()
model.eval()
```

---

## File Locations

```
K:\aside\
├── src\
│   ├── model.py                    # ASIDE model class
│   ├── model_utils.py              # Helper functions
│   ├── test_aside_model.py         # Full validation script
│   ├── validate_aside_l2.py        # Quick validation
│   └── models\
│       └── __init__.py             # Package interface
│
├── notebooks\
│   └── 03_aside_l2_architecture.ipynb  # Interactive notebook
│
├── data\rotation_matrix\
│   └── aside_rotation_matrix.pt    # 4096×4096 orthogonal matrix
│
└── config.yaml                     # Configuration
```

---

## Troubleshooting

**Out of Memory?**
```python
# Use 4-bit quantization
model = load_aside_model(..., load_in_4bit=True)
```

**Rotation matrix not found?**
```bash
python src/generate_rotation_matrix.py
```

**Import errors?**
```python
# Run from project root
cd K:\aside
python -c "from src.models import ASIDEMistralModel"
```

**Need to check device?**
```python
print(f"Model device: {next(model.parameters()).device}")
print(f"Rotation device: {model.rotation_matrix.device}")
```

---

## Key Properties

**Rotation Matrix R:**
- Size: 4096 × 4096
- Orthogonal: R^T @ R = I
- Frozen: No gradients
- Memory: ~64 MB

**Token Types:**
- Type 0: Instruction (trusted, no rotation)
- Type 1: Data (untrusted, rotated by R)

**Model Size:**
- Full precision: ~26 GB
- 4-bit (QLoRA): ~3.7 GB

**Validation:**
- Orthogonality: ||R^T @ R - I|| < 1e-4 ✓
- Norm preservation: ||R @ e|| = ||e|| (< 1e-5) ✓
- Frozen check: R in buffers, not parameters ✓

---

## Command Reference

```bash
# Quick validation (30 sec)
python src/validate_aside_l2.py

# Full model test (5 min)
python src/test_aside_model.py

# With options
python src/test_aside_model.py --no-quantization  # Full precision
python src/test_aside_model.py --batch-size 4     # Larger batch

# Open notebook
jupyter notebook notebooks/03_aside_l2_architecture.ipynb

# Generate rotation matrix (if missing)
python src/generate_rotation_matrix.py

# Check dataset
python src/quick_dataset_check.py
```

---

## Next Steps

1. **Validate:** `python src/validate_aside_l2.py`
2. **Explore:** Open `notebooks/03_aside_l2_architecture.ipynb`
3. **Train:** `python src/train.py`
4. **Evaluate:** `python src/evaluate.py`

---

**Ready to train!** 🚀
