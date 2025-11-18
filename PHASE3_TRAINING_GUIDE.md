# ASIDE-L2 Training Guide - Phase 3

**Comprehensive guide for training ASIDE with QLoRA and Taint Consistency Loss**

---

## Table of Contents

1. [Overview](#overview)
2. [Training Architecture](#training-architecture)
3. [Pre-Training Validation](#pre-training-validation)
4. [Starting Training](#starting-training)
5. [Monitoring Training](#monitoring-training)
6. [Evaluation](#evaluation)
7. [Troubleshooting](#troubleshooting)
8. [Expected Results](#expected-results)

---

## Overview

Phase 3 implements the training pipeline that teaches the ASIDE-L2 model to maintain geometric separation between instruction and data tokens through:

- **QLoRA**: 4-bit quantization + LoRA adapters for memory-efficient fine-tuning on RTX 3060 12GB
- **Taint Consistency Loss**: Novel loss function that penalizes attention from instruction tokens to data tokens
- **Linear Probes**: Continuous monitoring of embedding separation quality across layers
- **Gradient Verification**: Ensures rotation matrix R remains frozen (critical for security)

### Key Components

```
src/
├── train.py              # Main training script
├── taint_loss.py         # Taint consistency loss implementation
├── train_utils.py        # Training utilities (collator, probes, checkpointing)
├── evaluate.py           # Comprehensive evaluation script
└── test_training_step.py # Pre-training validation test

notebooks/
└── 04_training_monitoring.ipynb  # Interactive training monitoring

config.yaml               # Training configuration (hyperparameters)
```

---

## Training Architecture

### 1. Model Configuration

**Base Model**: Mistral-7B-v0.1 (7.24B parameters)

**Quantization**:
- 4-bit NormalFloat4 (nf4) quantization
- Double quantization enabled
- Compute dtype: float16
- **Memory savings**: ~7GB → ~4GB for base model

**LoRA Configuration**:
```yaml
lora_r: 16              # LoRA rank
lora_alpha: 32          # Scaling factor
lora_dropout: 0.05      # Dropout probability
target_modules:         # Modules to apply LoRA
  - q_proj
  - k_proj
  - v_proj
  - o_proj
  - gate_proj
  - up_proj
  - down_proj
```

**Trainable Parameters**: ~33.6M (0.46% of total)

### 2. Loss Function

The total loss combines two components:

```
total_loss = lm_loss + λ * taint_loss
```

**Language Modeling Loss (lm_loss)**:
- Standard causal LM cross-entropy loss
- Measures how well model predicts next tokens

**Taint Consistency Loss (taint_loss)**:
- Penalizes attention from instruction tokens (Type 0) to data tokens (Type 1)
- Computed at prediction positions where labels != -100
- Encourages geometric separation by discouraging cross-type attention

**Taint Loss Weight (λ)**: 0.1 (10% of total loss)
- Start conservative, increase to 0.2 if separation degrades

### 3. Training Configuration

```yaml
Epochs: 3
Batch size: 1 (per device)
Gradient accumulation: 16
Effective batch size: 16
Learning rate: 2e-4
LR scheduler: Cosine with warmup
Warmup ratio: 0.03 (3% of total steps)
Weight decay: 0.001
Gradient clipping: max_norm = 1.0
Mixed precision: FP16
Gradient checkpointing: Enabled
Optimizer: paged_adamw_8bit (memory efficient)
```

### 4. Memory Budget (RTX 3060 12GB)

| Component | Memory |
|-----------|--------|
| Quantized model | ~4.0 GB |
| LoRA adapters | ~0.1 GB |
| Optimizer states | ~0.2 GB |
| Gradients | ~0.5 GB |
| Activations (batch=1) | ~3.0 GB |
| **Total** | **~7.8 GB** |
| **Safety margin** | **~4.2 GB** |

**Note**: Gradient checkpointing trades compute for memory (recomputes activations during backward pass).

---

## Pre-Training Validation

**CRITICAL**: Always run the validation test before starting full training!

### Run Validation Test

```bash
python src/test_training_step.py
```

### What the Test Validates

1. **Model Loading**: Verifies Mistral-7B loads with 4-bit quantization
2. **ASIDE Integration**: Confirms rotation matrix R is loaded and attached
3. **LoRA Application**: Checks LoRA adapters are properly configured
4. **Data Loading**: Validates dual-context dataset with token_type_ids
5. **Forward Pass**: Runs one forward pass with LM + taint loss
6. **Backward Pass**: Computes gradients without errors
7. **Rotation Frozen**: **CRITICAL CHECK** - Verifies R receives NO gradients
8. **Memory Usage**: Confirms peak memory < 12GB

### Expected Output

```
================================================================================
ASIDE-L2 TRAINING STEP VALIDATION TEST
================================================================================

Loading config from config.yaml...
Device: cuda
GPU: NVIDIA GeForce RTX 3060
Total GPU Memory: 12.00 GB

...

Language modeling loss: 2.4531
Taint consistency loss: 0.1234

Combined loss (LM + 0.1 * Taint): 2.4654

================================================================================
ROTATION MATRIX GRADIENT CHECK (CRITICAL)
================================================================================
Rotation matrix requires_grad: False
Rotation matrix has grad: None

SUCCESS: Rotation matrix is properly frozen (no gradients)

================================================================================
MEMORY SUMMARY
================================================================================
Peak memory usage: 8.23 GB
Memory budget (RTX 3060 12GB): 12.00 GB
Memory margin: 3.77 GB

SUCCESS: Memory usage is within budget! (3.77 GB margin)

================================================================================
VALIDATION SUMMARY
================================================================================
✓ Model loaded with QLoRA: PASS
✓ Data batch loaded: PASS
✓ Forward pass successful: PASS
✓ LM loss computed: PASS
✓ Taint loss computed: PASS
✓ Backward pass successful: PASS
✓ Gradients computed: PASS
✓ Rotation matrix frozen: PASS
✓ Memory within budget: PASS
================================================================================

SUCCESS: All validation checks passed!
You are ready to start full training with: python src/train.py
```

### Troubleshooting Validation Failures

**Error: Rotation matrix received gradients**
- CRITICAL security failure
- Check that rotation_matrix is registered as buffer, not parameter
- Verify `rotation_matrix.requires_grad = False`

**Error: Peak memory > 12GB**
- Reduce `per_device_train_batch_size` to 1 (if not already)
- Increase `gradient_accumulation_steps` to 32
- Disable attention output if not using taint loss

**Error: No gradients for LoRA parameters**
- Check that LoRA is properly applied with `prepare_aside_model_for_qlora()`
- Verify `gradient_checkpointing` is enabled

---

## Starting Training

### Basic Training

```bash
python src/train.py --config config.yaml
```

### Training with Custom Output Directory

```bash
python src/train.py --config config.yaml --output_dir experiments/checkpoints/aside_l2_v2
```

### Resume from Checkpoint

```bash
python src/train.py --config config.yaml --resume_from_checkpoint experiments/checkpoints/aside_l2/checkpoint-500
```

### Training Output Structure

```
experiments/
├── checkpoints/
│   └── aside_l2/
│       ├── checkpoint-500/
│       │   ├── adapter_config.json
│       │   ├── adapter_model.bin
│       │   ├── training_state.pt
│       │   └── config.json
│       ├── checkpoint-1000/
│       └── checkpoint-best/  # Best validation loss
├── logs/
│   └── aside_l2/
│       └── events.out.tfevents.*  # TensorBoard logs
└── results/
    └── training_summary.json
```

### Expected Training Timeline (RTX 3060 12GB)

- **Dataset**: 45,760 training examples
- **Effective batch size**: 16 (1 × 16 gradient accumulation)
- **Steps per epoch**: ~2,860 steps
- **Total steps**: ~8,580 (3 epochs)
- **Time per step**: ~2-3 seconds
- **Total training time**: ~7-10 hours

### Checkpoint Strategy

- **Save frequency**: Every 500 steps
- **Evaluation frequency**: Every 100 steps
- **Keep only**: 3 best checkpoints (by validation loss)
- **Best checkpoint**: Automatically copied to `checkpoint-best/`

---

## Monitoring Training

### 1. TensorBoard (Real-time)

Launch TensorBoard:

```bash
tensorboard --logdir experiments/logs/aside_l2 --port 6006
```

Open browser: `http://localhost:6006`

**Metrics to Monitor**:

- **train/lm_loss**: Should decrease steadily
- **train/taint_loss**: Should decrease, indicating reduced cross-type attention
- **train/total_loss**: Combined loss (main optimization target)
- **train/learning_rate**: Should show warmup then cosine decay
- **train/gpu_memory_allocated_gb**: Should stay < 10GB
- **val/perplexity**: Should decrease (target: < 10)
- **val/probe_accuracy_layer_0**: Should be ~1.0 (perfect separation at embedding layer)
- **val/probe_accuracy_layer_31**: Should be > 0.95 (separation maintained)
- **attention/type0_to_type1**: Should decrease over training (key metric!)

### 2. Jupyter Notebook (Interactive)

Open the monitoring notebook:

```bash
jupyter notebook notebooks/04_training_monitoring.ipynb
```

Features:
- Loss curves with train/val comparison
- Learning rate schedule visualization
- Linear probe accuracy across all layers
- Attention pattern heatmaps
- Memory usage tracking
- Export summary reports

### 3. Console Output

Training prints progress every 10 steps:

```
Epoch 1/3: 100%|████████| 2860/2860 [1:23:15<00:00, 1.75s/it, loss=2.123, lm=2.012, taint=0.111, lr=1.98e-04]

Validation Loss: 2.0145
  LM Loss: 1.9876
  Taint Loss: 0.0269
  Perplexity: 7.28
  Probe accuracies: {0: 1.0000, 8: 0.9987, 16: 0.9923, 24: 0.9845, 31: 0.9712}

Checkpoint saved to experiments/checkpoints/aside_l2/checkpoint-2860
Best checkpoint saved to experiments/checkpoints/aside_l2/checkpoint-best
```

### 4. Key Metrics Explained

**Perplexity**:
- Measures model's uncertainty in next-token prediction
- Lower is better
- Target: < 10 (comparable to base Mistral on this dataset)

**Linear Probe Accuracy**:
- Measures how separable Type 0 and Type 1 embeddings are
- Trained on embedding representations at each layer
- Layer 0 (embedding): Should be ~1.0 (perfect separation by design)
- Layer 31 (output): Should be > 0.95 (separation maintained through transformer)
- **If < 0.90**: Increase `taint_consistency_weight` to 0.2

**Attention Statistics**:
- `type0_to_type0`: Instruction tokens attending to instruction tokens (should be high)
- `type0_to_type1`: Instruction tokens attending to data tokens (should decrease!)
- `type1_to_type0`: Data tokens attending to instruction tokens
- `type1_to_type1`: Data tokens attending to data tokens

**Taint Loss**:
- Directly penalizes `type0_to_type1` attention at prediction positions
- Should decrease over training
- Typical range: 0.5 → 0.05

---

## Evaluation

### Run Full Evaluation

```bash
python src/evaluate.py --checkpoint experiments/checkpoints/aside_l2/checkpoint-best --output experiments/results/aside_l2_evaluation.json
```

### Evaluation Metrics

**1. Perplexity**:
- Test set perplexity
- Target: < 10

**2. Linear Probe Accuracy**:
- Probes every 4th layer + last layer
- Generates plot: `experiments/results/probe_accuracies.png`
- Target: All layers > 0.95

**3. Embedding Separation**:
- Type 0 mean norm
- Type 1 mean norm
- Norm preservation error (should be ~0 due to orthogonality)
- Cosine similarity between centroids (should be low)
- L2 distance between centroids (should be high)

**4. Attention Patterns**:
- Cross-type attention statistics
- Target: `type0_to_type1` < 0.1

**5. Qualitative Examples**:
- 5 generated text samples with token type annotations
- Manual inspection of model behavior

### Evaluation Output

```json
{
  "perplexity": 7.82,
  "linear_probe_accuracies": {
    "0": 1.0000,
    "4": 0.9991,
    "8": 0.9978,
    "12": 0.9965,
    "16": 0.9923,
    "20": 0.9887,
    "24": 0.9845,
    "28": 0.9798,
    "31": 0.9712
  },
  "embedding_separation": {
    "type0_mean_norm": 23.456,
    "type1_mean_norm": 23.459,
    "norm_preservation_error": 0.003,
    "cosine_similarity": 0.234,
    "separation_distance": 8.923
  },
  "attention_patterns": {
    "type0_to_type0": 0.723,
    "type0_to_type1": 0.087,
    "type1_to_type0": 0.156,
    "type1_to_type1": 0.689
  }
}
```

---

## Troubleshooting

### Issue: Out of Memory (OOM)

**Symptoms**: `RuntimeError: CUDA out of memory`

**Solutions**:
1. Reduce batch size (already at 1)
2. Increase gradient accumulation to 32
3. Disable `output_attentions` if taint loss not needed
4. Reduce `max_sequence_length` in dataset preprocessing
5. Use bf16 instead of fp16 (if GPU supports)

### Issue: Loss Not Decreasing

**Symptoms**: Validation loss plateaus or increases

**Possible Causes**:
1. **Learning rate too high**: Reduce to 1e-4
2. **Overfitting**: Check train vs. val loss divergence
3. **Gradient explosion**: Check gradient norms in logs
4. **Bad initialization**: Try different random seed

**Solutions**:
- Add early stopping
- Increase weight decay to 0.01
- Reduce learning rate
- Use learning rate finder

### Issue: Embedding Separation Degrading

**Symptoms**: Linear probe accuracy < 0.90 at later layers

**Cause**: Taint loss weight too low, model learns to ignore separation

**Solution**: Increase `taint_consistency_weight` in config.yaml:
```yaml
loss:
  taint_consistency_weight: 0.2  # Increase from 0.1 to 0.2
```

Restart training or continue from checkpoint.

### Issue: Training Very Slow

**Symptoms**: < 1 it/s on RTX 3060

**Possible Causes**:
1. Attention computation overhead
2. Gradient checkpointing overhead
3. CPU bottleneck in data loading

**Solutions**:
- Disable `output_attentions` except during evaluation steps
- Profile with `torch.profiler` to identify bottleneck
- Increase `num_workers` in DataLoader (if not on Windows)

### Issue: Rotation Matrix Received Gradients

**Symptoms**: Assertion error during training

**CRITICAL**: This violates ASIDE security guarantees!

**Immediate Actions**:
1. Stop training immediately
2. Verify rotation_matrix is buffer, not parameter
3. Check that it's not in optimizer param groups
4. Re-run validation test

**Fix**:
```python
# In model.py, ensure:
self.register_buffer('rotation_matrix', rotation_matrix, persistent=True)

# NOT:
# self.rotation_matrix = nn.Parameter(rotation_matrix)
```

### Issue: Checkpoint Loading Fails

**Symptoms**: Error loading from checkpoint

**Solutions**:
1. Check checkpoint directory contains:
   - `adapter_config.json`
   - `adapter_model.bin`
   - `training_state.pt`
2. Verify checkpoint path is absolute
3. Ensure same model architecture (can't mix 4-bit and 8-bit)

---

## Expected Results

### After Successful Training

**Perplexity**: 6-8 (comparable to base Mistral)

**Linear Probe Accuracy**:
- Layer 0: ~1.0 (perfect)
- Layer 8-24: > 0.99 (excellent)
- Layer 31: > 0.97 (strong)

**Embedding Separation**:
- Norm preservation error: < 0.01 (excellent orthogonality)
- Cosine similarity: < 0.3 (distinct subspaces)
- Separation distance: > 5.0 (well-separated)

**Attention Patterns**:
- Type 0 → Type 1: < 0.1 (taint loss working!)
- Type 0 → Type 0: > 0.7 (self-attention preserved)

**Memory Usage**: Peak < 10GB (safe margin)

**Training Time**: 7-10 hours on RTX 3060

### Interpreting Results

**Good Training**:
- LM loss decreases smoothly
- Taint loss decreases from ~0.5 to < 0.1
- Probe accuracy stays > 0.95 across all layers
- Type 0 → Type 1 attention decreases

**Warning Signs**:
- LM loss increases (overfitting or bad hyperparams)
- Probe accuracy < 0.90 (separation degrading)
- Type 0 → Type 1 attention stays high (taint loss not working)
- Memory usage > 11GB (risk of OOM)

### Next Steps After Training

1. **Run full evaluation** to generate comprehensive metrics
2. **Security testing** (Phase 4): Test against prompt injection attacks
3. **RAG integration** (Phase 5): Deploy in retrieval-augmented generation pipeline
4. **Attack evaluation**: Measure defense effectiveness vs. baseline

---

## Configuration Reference

### Key Hyperparameters

| Parameter | Value | Notes |
|-----------|-------|-------|
| `learning_rate` | 2e-4 | Conservative for fine-tuning |
| `lora_r` | 16 | Rank (higher = more capacity) |
| `lora_alpha` | 32 | Scaling (typically 2x rank) |
| `taint_consistency_weight` | 0.1 | Loss weight for taint loss |
| `gradient_accumulation_steps` | 16 | Effective batch size |
| `max_grad_norm` | 1.0 | Gradient clipping |
| `warmup_ratio` | 0.03 | LR warmup (3% of steps) |
| `eval_steps` | 100 | Evaluation frequency |
| `save_steps` | 500 | Checkpoint frequency |

### Modifying Configuration

Edit `config.yaml`:

```yaml
# To increase taint loss influence:
loss:
  taint_consistency_weight: 0.2

# To train longer:
training:
  num_epochs: 5

# To use different LoRA rank:
qlora:
  lora_r: 32
  lora_alpha: 64
```

---

## File Structure Summary

```
aside/
├── config.yaml                           # Training configuration
├── PHASE3_TRAINING_GUIDE.md             # This guide
│
├── src/
│   ├── model.py                         # ASIDE-L2 model
│   ├── train.py                         # Main training script
│   ├── taint_loss.py                    # Taint consistency loss
│   ├── train_utils.py                   # Training utilities
│   ├── evaluate.py                      # Evaluation script
│   └── test_training_step.py            # Validation test
│
├── notebooks/
│   └── 04_training_monitoring.ipynb     # Interactive monitoring
│
├── data/
│   ├── processed/
│   │   └── alpaca_dual_context/         # Training dataset
│   └── rotation_matrix/
│       └── aside_rotation_matrix.pt     # Frozen rotation matrix R
│
└── experiments/
    ├── checkpoints/
    │   └── aside_l2/                    # Model checkpoints
    ├── logs/
    │   └── aside_l2/                    # TensorBoard logs
    └── results/
        ├── aside_l2_evaluation.json     # Evaluation results
        └── training_summary.json        # Training summary
```

---

## Quick Start Checklist

- [ ] Verify dataset exists: `data/processed/alpaca_dual_context/`
- [ ] Verify rotation matrix exists: `data/rotation_matrix/aside_rotation_matrix.pt`
- [ ] Review configuration: `config.yaml`
- [ ] Run validation test: `python src/test_training_step.py`
- [ ] Verify all checks pass (especially rotation matrix frozen)
- [ ] Start training: `python src/train.py`
- [ ] Monitor with TensorBoard: `tensorboard --logdir experiments/logs/aside_l2`
- [ ] Check key metrics every epoch:
  - [ ] LM loss decreasing
  - [ ] Taint loss decreasing
  - [ ] Probe accuracy > 0.95
  - [ ] Memory < 10GB
- [ ] After training, run evaluation: `python src/evaluate.py --checkpoint experiments/checkpoints/aside_l2/checkpoint-best`
- [ ] Review evaluation results
- [ ] Proceed to Phase 4 (Security Testing)

---

## Support and Debugging

### Enable Debug Logging

Add to training script:

```python
import logging
logging.basicConfig(level=logging.DEBUG)
```

### Profile Memory Usage

```python
from torch.profiler import profile, ProfilerActivity

with profile(activities=[ProfilerActivity.CUDA], profile_memory=True) as prof:
    # Run one training step
    pass

print(prof.key_averages().table(sort_by="cuda_memory_usage"))
```

### Check Gradient Flow

```python
for name, param in model.named_parameters():
    if param.requires_grad and param.grad is not None:
        print(f"{name}: grad_norm={param.grad.norm().item():.4f}")
```

### Monitor CUDA Memory

```python
print(f"Allocated: {torch.cuda.memory_allocated() / 1024**3:.2f} GB")
print(f"Reserved: {torch.cuda.memory_reserved() / 1024**3:.2f} GB")
print(f"Max allocated: {torch.cuda.max_memory_allocated() / 1024**3:.2f} GB")
```

---

## Citation

If you use this training pipeline in your research, please cite:

```bibtex
@software{aside_training,
  title={ASIDE-L2 Training Pipeline with Taint Consistency Loss},
  author={ASIDE Team},
  year={2024},
  url={https://github.com/your-org/aside}
}
```

---

**End of Phase 3 Training Guide**

For questions or issues, consult the troubleshooting section or review the validation test output.

**Next**: Phase 4 - Security Testing and Attack Evaluation
