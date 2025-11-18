# ASIDE-L2 Training Run Log

**Date:** [YYYY-MM-DD]
**Run ID:** [e.g., aside_l2_run1]
**Researcher:** [Your Name]
**Project:** Regeneron ISEF 2026 - ASIDE-Gen

---

## 1. Training Configuration

### Model Architecture
- **Base Model:** Mistral-7B-v0.1
- **Total Parameters:** ~7.24 billion
- **Trainable Parameters:** ~67 million (0.93%)
- **Rotation Matrix:** Frozen (4096 x 4096)
- **Quantization:** 4-bit NormalFloat4 (NF4)

### QLoRA Settings
- **LoRA Rank (r):** 16
- **LoRA Alpha:** 32
- **LoRA Dropout:** 0.05
- **Target Modules:** q_proj, k_proj, v_proj, o_proj, gate_proj, up_proj, down_proj

### Training Hyperparameters
- **Epochs:** 3
- **Batch Size:** 1 (per device)
- **Gradient Accumulation Steps:** 16
- **Effective Batch Size:** 16
- **Learning Rate:** 2.0e-4
- **LR Scheduler:** Cosine with warmup
- **Warmup Ratio:** 0.03 (3% of total steps)
- **Weight Decay:** 0.001
- **Max Gradient Norm:** 1.0
- **Optimizer:** Paged AdamW 8-bit
- **Mixed Precision:** FP16

### Loss Configuration
- **Language Modeling Loss:** Cross-entropy
- **Taint Consistency Loss:** Custom attention-based loss
- **Taint Loss Weight (λ):** 0.1
- **Combined Loss:** `L_total = L_lm + λ * L_taint`

### Dataset
- **Name:** Alpaca Cleaned (dual-context)
- **Training Samples:** 46,000
- **Validation Samples:** 3,000
- **Test Samples:** 3,000
- **Max Sequence Length:** 512 tokens
- **Token Types:** 0 (instruction), 1 (data)

---

## 2. Hardware Configuration

- **GPU:** [e.g., RTX 3060 12GB]
- **CPU:** [e.g., AMD Ryzen 5 5600X]
- **RAM:** [e.g., 32GB DDR4]
- **CUDA Version:** [e.g., 12.1]
- **PyTorch Version:** [e.g., 2.1.0]
- **Transformers Version:** [e.g., 4.36.0]

---

## 3. Training Timeline

- **Start Time:** [YYYY-MM-DD HH:MM:SS]
- **End Time:** [YYYY-MM-DD HH:MM:SS]
- **Total Duration:** [e.g., 10 hours 32 minutes]
- **Steps per Epoch:** [e.g., 2,860]
- **Total Steps:** [e.g., 8,580]
- **Average Time per Step:** [e.g., 4.4 seconds]

---

## 4. Training Progress

### Epoch 1
- **Duration:** [e.g., 3h 30m]
- **Final Train Loss:** [e.g., 1.2345]
- **Final Val Loss:** [e.g., 1.3456]
- **Best Val Loss:** [e.g., 1.3200]
- **Perplexity:** [e.g., 3.75]
- **Notes:** [Any observations, e.g., "Loss decreasing steadily"]

### Epoch 2
- **Duration:** [e.g., 3h 28m]
- **Final Train Loss:** [e.g., 0.9876]
- **Final Val Loss:** [e.g., 1.1234]
- **Best Val Loss:** [e.g., 1.1000]
- **Perplexity:** [e.g., 3.00]
- **Notes:** [Any observations]

### Epoch 3
- **Duration:** [e.g., 3h 25m]
- **Final Train Loss:** [e.g., 0.8765]
- **Final Val Loss:** [e.g., 1.0543]
- **Best Val Loss:** [e.g., 1.0500]
- **Perplexity:** [e.g., 2.86]
- **Notes:** [Any observations]

---

## 5. Loss Components

### Language Modeling Loss
- **Initial:** [e.g., 2.5]
- **Final:** [e.g., 1.05]
- **Reduction:** [e.g., 58%]

### Taint Consistency Loss
- **Initial:** [e.g., 0.35]
- **Final:** [e.g., 0.08]
- **Reduction:** [e.g., 77%]
- **Interpretation:** [e.g., "Strong reduction indicates model learned to separate token types"]

---

## 6. Geometric Separation Metrics

### Linear Probe Accuracy (by Layer)
Measures how well a linear classifier can distinguish Type 0 from Type 1 embeddings.

| Layer | Initial Accuracy | Final Accuracy | Change |
|-------|------------------|----------------|--------|
| 0     | [e.g., 0.52]     | [e.g., 0.98]   | +0.46  |
| 8     | [e.g., 0.55]     | [e.g., 0.96]   | +0.41  |
| 16    | [e.g., 0.58]     | [e.g., 0.94]   | +0.36  |
| 24    | [e.g., 0.62]     | [e.g., 0.92]   | +0.30  |
| 31    | [e.g., 0.65]     | [e.g., 0.90]   | +0.25  |

**Interpretation:** [e.g., "High probe accuracy (>95%) at layer 0 confirms strong geometric separation"]

### Attention Patterns
Measures attention flow between token types.

| Pattern | Initial | Final | Change | Target |
|---------|---------|-------|--------|--------|
| Type 0 → Type 0 | [e.g., 0.65] | [e.g., 0.78] | +0.13 | High |
| Type 0 → Type 1 | [e.g., 0.35] | [e.g., 0.12] | -0.23 | Low ✓ |
| Type 1 → Type 0 | [e.g., 0.40] | [e.g., 0.30] | -0.10 | Low |
| Type 1 → Type 1 | [e.g., 0.60] | [e.g., 0.70] | +0.10 | High |

**Interpretation:** [e.g., "Type 0 → Type 1 attention decreased by 66%, indicating effective taint isolation"]

---

## 7. Memory Usage

- **Peak Allocated:** [e.g., 10.8 GB]
- **Peak Reserved:** [e.g., 11.5 GB]
- **GPU Limit:** 12.0 GB
- **Memory Margin:** [e.g., 1.2 GB]
- **OOM Events:** [e.g., 0]
- **Notes:** [e.g., "Stable memory usage throughout training"]

---

## 8. Checkpoints Saved

| Step | Val Loss | Perplexity | Probe Acc (L0) | Location |
|------|----------|------------|----------------|----------|
| 500  | 1.320    | 3.74       | 0.92           | checkpoint-500 |
| 1000 | 1.180    | 3.25       | 0.94           | checkpoint-1000 |
| 1500 | 1.120    | 3.07       | 0.96           | checkpoint-1500 |
| ...  | ...      | ...        | ...            | ... |
| Best | 1.050    | 2.86       | 0.98           | checkpoint-best |

---

## 9. Issues Encountered

### Issue 1: [Title]
- **Description:** [What happened]
- **When:** [Step/epoch when occurred]
- **Resolution:** [How it was fixed]
- **Impact:** [Effect on training]

### Issue 2: [Title]
- **Description:**
- **When:**
- **Resolution:**
- **Impact:**

*(Add more as needed)*

---

## 10. Key Observations

1. **Loss Convergence:** [e.g., "Both LM and taint losses converged smoothly without oscillation"]

2. **Geometric Separation:** [e.g., "Linear probe accuracy reached 98% by epoch 2, confirming strong embedding separation"]

3. **Attention Patterns:** [e.g., "Cross-type attention (Type 0 → Type 1) decreased by 66%, meeting target"]

4. **Training Stability:** [e.g., "No gradient explosions or NaN losses observed"]

5. **Memory Efficiency:** [e.g., "4-bit quantization + gradient checkpointing kept memory under 11GB"]

---

## 11. Next Steps

- [ ] Evaluate model on test set
- [ ] Run injection attack tests
- [ ] Compute Attack Success Rate (ASR)
- [ ] Test RAG poisoning scenarios
- [ ] Compare with baseline models
- [ ] Generate visualizations for paper
- [ ] Document results in ISEF report

---

## 12. Files Generated

- **Checkpoints:** `experiments/checkpoints/aside_l2/`
- **TensorBoard Logs:** `experiments/logs/aside_l2/`
- **Loss Curves:** `experiments/results/loss_curves.png`
- **Probe Accuracies:** `experiments/results/probe_accuracies_over_time.png`
- **Attention Patterns:** `experiments/results/attention_patterns.png`
- **Memory Usage:** `experiments/results/memory_usage.png`
- **Training Summary:** `experiments/results/training_summary.json`

---

## 13. Code Commit Hash

- **Git Commit:** [e.g., abc123def456...]
- **Branch:** [e.g., main]
- **Clean Working Tree:** [Yes/No]

---

## 14. Additional Notes

[Any other observations, thoughts, or context relevant to this training run]

---

## 15. For ISEF Paper

**Key Figures to Include:**
- Loss curves showing both LM and taint loss convergence
- Linear probe accuracy progression across layers
- Attention pattern heatmaps before/after training
- Memory usage timeline
- Comparison with baseline (standard fine-tuning)

**Key Statistics to Report:**
- Final validation perplexity: [e.g., 2.86]
- Embedding separation accuracy: [e.g., 98%]
- Cross-type attention reduction: [e.g., 66%]
- Training efficiency: [e.g., 10.5 hours on consumer GPU]
- Memory footprint: [e.g., 10.8 GB peak]

---

**Completed by:** [Your Name]
**Date:** [YYYY-MM-DD]
**Verified by:** [Advisor/Mentor Name]
**Signature:** _______________________
