# ASIDE-L2 Training Quick Start Guide

This guide provides step-by-step instructions to train the ASIDE-L2 model with QLoRA and taint consistency loss.

---

## Prerequisites

### Required
- Python 3.9+
- PyTorch 2.0+ with CUDA support
- NVIDIA GPU with 12GB+ VRAM (tested on RTX 3060)
- ~50GB free disk space

### Python Dependencies
All dependencies should already be installed. Verify with:
```bash
python -c "import torch, transformers, peft, datasets; print('All dependencies available')"
```

---

## Training Pipeline Overview

The ASIDE-L2 training pipeline consists of:

1. **Model Initialization**
   - Load Mistral-7B base model with 4-bit quantization
   - Load frozen rotation matrix R
   - Apply LoRA adapters (QLoRA)

2. **Data Loading**
   - Load dual-context Alpaca dataset
   - Each sample has token_type_ids (0=instruction, 1=data)

3. **Training Loop**
   - Forward pass with conditional rotation
   - Compute combined loss: `L_total = L_lm + 0.1 * L_taint`
   - Backward pass (rotation matrix R stays frozen)
   - Optimizer step (only LoRA parameters updated)

4. **Evaluation**
   - Language modeling metrics (perplexity)
   - Geometric separation metrics (linear probe accuracy)
   - Attention pattern analysis

---

## Quick Start: Run Full Training

### Option 1: Using Launch Script (Recommended)

**Windows:**
```cmd
scripts\launch_training.bat
```

**Linux/Mac:**
```bash
bash scripts/launch_training.sh
```

### Option 2: Direct Python Command

```bash
python src/train.py --config config.yaml --output_dir experiments/checkpoints/aside_l2
```

### Training Parameters (from config.yaml)

| Parameter | Value | Description |
|-----------|-------|-------------|
| Epochs | 3 | Full passes through dataset |
| Batch size | 1 | Per-device batch size |
| Gradient accumulation | 16 | Effective batch size = 16 |
| Learning rate | 2e-4 | Initial LR (with warmup) |
| LoRA rank | 16 | Low-rank adapter dimension |
| Taint loss weight | 0.1 | Weight for geometric separation loss |
| Quantization | 4-bit | NF4 quantization |
| FP16 | Enabled | Mixed precision training |

---

## Expected Training Time

**Hardware:** RTX 3060 12GB

- **Steps per epoch:** ~2,860 (46,000 samples / 16 effective batch)
- **Total steps:** ~8,580 (3 epochs)
- **Time per step:** ~4-5 seconds
- **Total time:** **10-12 hours**

**Breakdown:**
- Epoch 1: ~3.5 hours
- Epoch 2: ~3.5 hours
- Epoch 3: ~3.5 hours
- Evaluation: ~0.5 hours

---

## Memory Usage

**Expected peak memory:** ~10.8 GB

**Memory breakdown:**
- Base model (4-bit): ~3.7 GB
- LoRA adapters: ~0.5 GB
- Rotation matrix: ~0.1 GB
- Activations (with checkpointing): ~4 GB
- Optimizer states: ~2 GB
- Attention tensors: ~0.5 GB

**Safety margin:** ~1.2 GB (10%)

---

## Monitoring Training

### Option 1: TensorBoard (Recommended)

```bash
tensorboard --logdir experiments/logs/aside_l2
```

Then open http://localhost:6006 in your browser.

**Available metrics:**
- `train/lm_loss` - Language modeling loss
- `train/taint_loss` - Taint consistency loss
- `train/total_loss` - Combined loss
- `train/learning_rate` - LR schedule
- `val/perplexity` - Validation perplexity
- `val/probe_accuracy_layer_*` - Embedding separation
- `attention/*` - Cross-type attention patterns
- `train/gpu_memory_*` - Memory usage

### Option 2: Jupyter Notebook

```bash
jupyter notebook notebooks/04_training_monitoring.ipynb
```

This provides interactive visualizations and analysis.

---

## Validating Setup Before Training

**IMPORTANT:** Run validation test first to ensure everything works:

```bash
python src/test_training_step.py
```

This test will:
1. Load model with QLoRA (4-bit)
2. Load a small batch of data
3. Run one forward pass
4. Calculate combined loss
5. Run backward pass
6. Verify rotation matrix R receives NO gradients
7. Measure memory usage

**Expected output:**
```
SUCCESS: All validation checks passed!
Peak GPU memory: 10.8 GB
Memory margin: 1.2 GB
```

**If validation fails:**
- Check CUDA availability
- Verify dataset exists at `data/processed/alpaca_dual_context/`
- Verify rotation matrix exists at `data/rotation_matrix/aside_rotation_matrix.pt`
- Reduce batch size if OOM

---

## Resuming Training

If training is interrupted, resume from the latest checkpoint:

**Windows:**
```cmd
scripts\launch_training.bat --resume_from_checkpoint experiments\checkpoints\aside_l2\checkpoint-2000
```

**Linux/Mac:**
```bash
bash scripts/launch_training.sh --resume_from_checkpoint experiments/checkpoints/aside_l2/checkpoint-2000
```

**Or directly:**
```bash
python src/train.py \
  --config config.yaml \
  --resume_from_checkpoint experiments/checkpoints/aside_l2/checkpoint-2000
```

---

## Checkpoints

Checkpoints are saved every 500 steps to:
```
experiments/checkpoints/aside_l2/
├── checkpoint-500/
├── checkpoint-1000/
├── checkpoint-1500/
├── ...
└── checkpoint-best/  (best validation loss)
```

Each checkpoint contains:
- `adapter_model.bin` - LoRA adapter weights
- `adapter_config.json` - LoRA configuration
- `training_state.pt` - Optimizer, scheduler, step info
- `config.json` - Full training configuration

---

## Understanding the Losses

### Language Modeling Loss (LM Loss)
Standard cross-entropy loss for next-token prediction.

- **Initial:** ~2.5 (random guessing on 32K vocab)
- **Target:** <1.5 (good language modeling)
- **Interpretation:** Lower = better text generation

### Taint Consistency Loss (Taint Loss)
Custom loss that penalizes attention from instruction tokens (Type 0) to data tokens (Type 1).

- **Initial:** ~0.35 (random attention patterns)
- **Target:** <0.10 (strong separation)
- **Interpretation:** Lower = better geometric isolation

**Formula:**
```
taint_loss = mean(attention[type0_query, type1_key])
```

Where we sum attention weights from Type 0 queries to Type 1 keys.

### Combined Loss
```
total_loss = lm_loss + 0.1 * taint_loss
```

The weight 0.1 balances language quality with geometric separation.

---

## Key Metrics to Monitor

### 1. Validation Perplexity
- **Target:** <3.0 (comparable to baseline)
- **Monitoring:** Should decrease steadily
- **Warning:** If increasing, model is overfitting

### 2. Linear Probe Accuracy (Layer 0)
- **Target:** >95% (strong separation)
- **Monitoring:** Should increase to >0.95 by epoch 2
- **Warning:** If <90%, increase taint loss weight

### 3. Cross-Type Attention (Type 0 → Type 1)
- **Target:** <0.15 (minimal cross-contamination)
- **Monitoring:** Should decrease by 50%+
- **Warning:** If not decreasing, taint loss may not be working

### 4. GPU Memory
- **Target:** <11.5 GB (safe margin)
- **Monitoring:** Should be stable throughout training
- **Warning:** If >11.8 GB, reduce batch size

---

## Troubleshooting

### Out of Memory (OOM)

**Symptoms:** Training crashes with CUDA out of memory error

**Solutions:**
1. Reduce batch size (already at 1, so increase gradient accumulation):
   ```yaml
   gradient_accumulation_steps: 32  # instead of 16
   ```

2. Reduce LoRA rank:
   ```yaml
   lora_r: 8  # instead of 16
   ```

3. Reduce max sequence length:
   ```yaml
   max_length: 384  # instead of 512
   ```

### Loss Not Decreasing

**Symptoms:** Loss plateaus or increases

**Solutions:**
1. Check learning rate schedule (may need warmup)
2. Reduce learning rate:
   ```yaml
   learning_rate: 1.0e-4  # instead of 2e-4
   ```
3. Check for gradient clipping (may be too aggressive)

### Taint Loss Not Decreasing

**Symptoms:** LM loss decreases but taint loss stays high

**Solutions:**
1. Increase taint loss weight:
   ```yaml
   taint_consistency_weight: 0.2  # instead of 0.1
   ```

2. Verify token_type_ids are correct in dataset:
   ```bash
   python src/show_examples.py
   ```

### Low Probe Accuracy

**Symptoms:** Linear probe accuracy <90% after epoch 1

**Solutions:**
1. Increase taint loss weight (see above)
2. Check rotation matrix orthogonality:
   ```bash
   python src/validate_aside_l2.py
   ```

---

## After Training

### 1. Evaluate on Test Set

```bash
python src/evaluate.py --checkpoint experiments/checkpoints/aside_l2/checkpoint-best
```

### 2. Run Security Tests

```bash
python src/test_injection_attacks.py --checkpoint experiments/checkpoints/aside_l2/checkpoint-best
```

### 3. Generate Visualizations

```bash
jupyter notebook notebooks/04_training_monitoring.ipynb
```

### 4. Document Training Run

Copy and fill out:
```bash
cp experiments/training_log_template.md experiments/training_run_[date].md
```

---

## Training Configuration Details

### QLoRA (Quantized LoRA)

**Why QLoRA?**
- Reduces memory footprint by 4x (4-bit quantization)
- Maintains model quality (NF4 quantization)
- Enables training 7B model on 12GB GPU

**LoRA Settings:**
- **Rank (r):** 16 - Low-rank decomposition dimension
- **Alpha:** 32 - Scaling factor (typically 2*r)
- **Dropout:** 0.05 - Regularization
- **Target modules:** All attention and FFN projections

### Gradient Checkpointing

**Enabled** - Trades compute for memory
- Saves ~40% memory on activations
- Adds ~20% time per step
- Essential for 12GB GPU

### Mixed Precision (FP16)

**Enabled** - Uses 16-bit floats for speed
- 2x faster training
- 2x less memory for activations
- Minimal quality loss with proper scaling

---

## Expected Final Metrics

Based on similar experiments:

| Metric | Expected Value | Acceptable Range |
|--------|----------------|------------------|
| Val Perplexity | 2.8 - 3.2 | <4.0 |
| Probe Accuracy (L0) | 96% - 99% | >93% |
| Cross-Type Attention | 0.08 - 0.15 | <0.20 |
| Training Time | 10-12 hours | - |
| Peak Memory | 10.5 - 11.5 GB | <11.8 GB |

---

## FAQ

**Q: Can I train on a smaller GPU?**
A: Possible with 8GB+ if you:
- Reduce LoRA rank to 8
- Increase gradient accumulation to 32
- Reduce max_length to 384

**Q: Can I train faster?**
A: Yes, with a larger GPU:
- Increase batch size (e.g., 4 on A100 40GB)
- Reduce gradient accumulation proportionally
- Training time: ~3-4 hours on A100

**Q: Should I change the taint loss weight?**
A: Start with 0.1. Increase to 0.2 if:
- Probe accuracy <92% after epoch 1
- Cross-type attention not decreasing

**Q: How do I know if rotation matrix R is frozen?**
A: The validation test checks this. You'll see:
```
SUCCESS: Rotation matrix is properly frozen (no gradients)
```

**Q: What if training is too slow?**
A: Reduce logging frequency:
```yaml
logging_steps: 50  # instead of 10
eval_steps: 500    # instead of 100
```

---

## Directory Structure

```
aside/
├── config.yaml                    # Main configuration
├── src/
│   ├── train.py                   # Main training script
│   ├── train_utils.py             # Training utilities
│   ├── taint_loss.py              # Taint consistency loss
│   ├── model.py                   # ASIDE model definition
│   └── test_training_step.py      # Validation test
├── scripts/
│   ├── launch_training.bat        # Windows launcher
│   └── launch_training.sh         # Linux/Mac launcher
├── data/
│   ├── processed/
│   │   └── alpaca_dual_context/   # Training data
│   └── rotation_matrix/
│       └── aside_rotation_matrix.pt  # Frozen rotation
├── experiments/
│   ├── checkpoints/               # Model checkpoints
│   ├── logs/                      # TensorBoard logs
│   └── results/                   # Plots and metrics
└── notebooks/
    └── 04_training_monitoring.ipynb  # Live monitoring
```

---

## Support

If you encounter issues:

1. **Check validation test:**
   ```bash
   python src/test_training_step.py
   ```

2. **Review config:**
   ```bash
   cat config.yaml
   ```

3. **Check logs:**
   ```bash
   tail -n 50 experiments/logs/aside_l2/events.out.tfevents.*
   ```

4. **Verify dataset:**
   ```bash
   python src/show_examples.py
   ```

---

**Ready to train?** Run the validation test first, then launch training!

```bash
# Step 1: Validate setup
python src/test_training_step.py

# Step 2: Start training
scripts\launch_training.bat  # Windows
# OR
bash scripts/launch_training.sh  # Linux/Mac
```

Good luck with your ISEF project!
