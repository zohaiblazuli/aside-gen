# ASIDE-Gen GPT-2 Evaluation Guide

This guide explains how to evaluate your trained ASIDE-Gen model using the comprehensive evaluation scripts.

## Overview

The evaluation suite provides:

1. **Perplexity Metrics** - Model quality on validation/test sets
2. **Linear Probe Accuracy** - Type 0 vs Type 1 classification (tests embedding separation)
3. **Embedding Separation Analysis** - Cosine similarity and L2 distance metrics
4. **Generation Testing** - Sample outputs with rotation verification
5. **Visualizations** - Confusion matrices and metric plots

## Quick Start

### Option 1: Quick Evaluation (5-10 minutes)

For rapid testing with reduced sample sizes:

```bash
python src/evaluate_gpt2_quick.py
```

This runs:
- Perplexity on 200 validation samples
- Linear probe on 300 samples
- Embedding analysis on 200 samples
- 3 generation examples

**Output:** `experiments/results/aside_gpt2_eval_quick/evaluation_results_*.json`

### Option 2: Full Evaluation (20-30 minutes)

For comprehensive analysis:

```bash
python src/evaluate_gpt2.py
```

This runs:
- Perplexity on 1000 validation + 500 test samples
- Linear probe on 1000 samples
- Embedding analysis on 500 samples
- 5 generation examples

**Output:** `experiments/results/aside_gpt2_eval/evaluation_results_*.json`

### Option 3: Custom Configuration

```bash
python src/evaluate_gpt2.py \
    --model_path experiments/checkpoints/aside_gpt2/final \
    --config_path config_gpt2.yaml \
    --output_dir experiments/results/custom_eval
```

## Evaluation Metrics Explained

### 1. Perplexity

**What it measures:** Model's prediction quality (lower is better)

**Expected values:**
- Well-trained model: 10-30
- Untrained model: 100+

**Interpretation:**
- Perplexity = exp(cross_entropy_loss)
- Measures how well the model predicts next tokens
- Should be similar on validation and test sets (no overfitting)

### 2. Linear Probe Accuracy

**What it measures:** Whether Type 0 and Type 1 embeddings are separable

**Expected values:**
- Random baseline: 50%
- Good separation: 80-95%
- Perfect separation: 95-100%

**Interpretation:**
- Tests if rotation creates distinct subspaces
- High accuracy means embeddings are geometrically separated
- Low accuracy suggests rotation isn't effective

**Key insight:** If a simple linear classifier can distinguish Type 0 from Type 1 embeddings, the rotation is creating separable subspaces (good for security).

### 3. Embedding Separation Metrics

**Cosine Similarity:**
- **Within Type 0/1:** Should be moderate (0.2-0.6)
  - Tokens of same type should be somewhat similar
- **Between types:** Should be LOW (< 0.1 ideal)
  - Type 0 and Type 1 should be different
  - Lower = better separation

**L2 Distance:**
- **Within Type 0/1:** Should be moderate
- **Between types:** Should be HIGHER than within-type distances
  - Indicates geometric separation

**Ideal pattern:**
```
Cosine Similarity:
  Within Type 0: 0.4
  Within Type 1: 0.4
  Between types: 0.05  ← Much lower (good!)

L2 Distance:
  Within Type 0: 15.0
  Within Type 1: 15.0
  Between types: 25.0  ← Higher (good!)
```

### 4. Generation Testing

**What it measures:** Model's ability to generate coherent text with ASIDE

**Analysis:**
- Generates text from prompts with Type 0 and Type 1 tokens
- Verifies rotation mechanism is active during generation
- Checks output quality and coherence

## Output Files

### Main Results JSON

```json
{
  "metadata": {
    "model_path": "...",
    "evaluation_date": "...",
    "orthogonality_error": 1.2e-6
  },
  "metrics": {
    "perplexity_validation": {
      "validation_loss": 2.07,
      "validation_perplexity": 7.92
    },
    "linear_probe": {
      "train_accuracy": 0.94,
      "test_accuracy": 0.92,
      "confusion_matrix": [[...], [...]]
    },
    "embedding_separation": {
      "cosine_similarity": {...},
      "l2_distance": {...}
    }
  },
  "sample_generations": [...]
}
```

### Visualizations

- **confusion_matrix.png** - Linear probe classification results

## Interpreting Results

### Excellent Results (ASIDE is working well)
- Perplexity: < 15
- Linear probe accuracy: > 90%
- Between-type cosine similarity: < 0.1
- Between-type L2 distance > within-type distances
- Coherent generation outputs

### Good Results (ASIDE is functional)
- Perplexity: 15-30
- Linear probe accuracy: 80-90%
- Between-type cosine similarity: 0.1-0.2
- Some separation visible in metrics
- Mostly coherent generation

### Poor Results (Issues to investigate)
- Perplexity: > 50
- Linear probe accuracy: < 70%
- Between-type cosine similarity: > 0.3
- No clear separation
- Incoherent generation

**If results are poor:**
1. Check orthogonality error (should be < 1e-5)
2. Verify rotation matrix is loaded correctly
3. Check that ASIDE forward pass matches training
4. Review training loss convergence

## Implementation Details

### ASIDE Forward Pass

The evaluation uses the same forward pass as training:

```python
def aside_forward(input_ids, token_type_ids, ...):
    # Get embeddings
    inputs_embeds = embedding_layer(input_ids)

    # Apply rotation to Type 1 tokens
    type1_mask = (token_type_ids == 1).unsqueeze(-1)
    inputs_embeds_fp16 = inputs_embeds.to(torch.float16)
    rotated = torch.matmul(inputs_embeds_fp16, rotation_matrix.T)
    rotated = rotated.to(inputs_embeds.dtype)

    # Mix rotated and original
    inputs_embeds = type1_mask * rotated + (1 - type1_mask) * inputs_embeds

    return model.forward(inputs_embeds=inputs_embeds, ...)
```

**Critical:** This must match `train_gpt2.py` exactly for valid results.

### Model Loading

1. Load base GPT-2 Medium
2. Apply LoRA adapters from checkpoint
3. Merge adapters for faster inference
4. Load rotation matrix (1024x1024)
5. Install ASIDE forward pass
6. Verify orthogonality

## Troubleshooting

### Out of Memory (OOM) Errors

**Solution 1:** Use quick evaluation
```bash
python src/evaluate_gpt2_quick.py
```

**Solution 2:** Reduce batch sizes in code
- Edit `evaluate_gpt2.py`
- Change `batch_size = 4` to `batch_size = 2`

**Solution 3:** Reduce sample sizes
```bash
python src/evaluate_gpt2.py  # Edit max_samples in run_full_evaluation()
```

### Rotation Matrix Not Found

**Error:** `FileNotFoundError: data/rotation_matrix/aside_rotation_1024.pt`

**Solution:**
```bash
# Check if rotation matrix exists
ls data/rotation_matrix/aside_rotation_1024.pt

# If missing, regenerate using:
python scripts/generate_rotation_matrix.py --dim 1024
```

### Device Mismatch Errors

**Error:** `RuntimeError: Expected all tensors to be on the same device`

**Solution:** The script auto-detects CUDA. If issues persist:
- Check CUDA is available: `python -c "import torch; print(torch.cuda.is_available())"`
- Ensure rotation matrix is moved to device (script does this automatically)

### dtype Mismatch

**Error:** `RuntimeError: expected dtype Float but got Half`

**Solution:** The script handles dtype conversions. If errors occur:
- Check rotation matrix dtype matches model (fp16)
- Verify conversion in forward pass: `rotated.to(inputs_embeds.dtype)`

## Performance Benchmarks

**Expected runtimes on RTX 3060 12GB:**

| Evaluation Type | Samples | Runtime |
|----------------|---------|---------|
| Quick | 200-300 | 5-10 min |
| Full | 1000-1500 | 20-30 min |
| Perplexity only | 1000 | 8-12 min |
| Linear probe only | 1000 | 5-8 min |

**Memory usage:**
- Base model: ~2GB (4-bit quantization during loading)
- After merge: ~1.4GB (fp16)
- Peak during evaluation: ~4-6GB

## Next Steps

After evaluation:

1. **Review metrics** - Check if results meet expectations
2. **Compare to baselines** - How does ASIDE compare to vanilla GPT-2?
3. **Security testing** - Run adversarial prompt injection tests
4. **Visualization** - Plot embedding spaces using t-SNE/UMAP
5. **Paper results** - Document findings for research paper

## Advanced Usage

### Evaluate Specific Splits

```python
from src.evaluate_gpt2 import ASIDEEvaluator

evaluator = ASIDEEvaluator(
    model_path='experiments/checkpoints/aside_gpt2/final',
    config_path='config_gpt2.yaml'
)

# Test set only
results = evaluator.evaluate_perplexity(split='test', max_samples=500)

# Custom linear probe
results = evaluator.evaluate_linear_probe(split='validation', max_samples=2000)
```

### Export Embeddings for Analysis

Add to script:

```python
# After collecting embeddings in evaluate_linear_probe()
np.save('type0_embeddings.npy', type0_embeddings)
np.save('type1_embeddings.npy', type1_embeddings)
```

Then visualize:

```python
from sklearn.manifold import TSNE
import matplotlib.pyplot as plt

embeddings = np.load('type0_embeddings.npy')
tsne = TSNE(n_components=2)
projected = tsne.fit_transform(embeddings)

plt.scatter(projected[:, 0], projected[:, 1])
plt.savefig('embedding_visualization.png')
```

## Questions?

Common questions:

**Q: Why is linear probe accuracy important?**
A: High accuracy means Type 0 and Type 1 embeddings are geometrically separated, which is the core security property of ASIDE.

**Q: What if perplexity is high but probe accuracy is good?**
A: This suggests the model learned separation but at the cost of language quality. Consider:
- Reducing rotation strength
- Training longer
- Adjusting loss weights

**Q: Should between-type cosine similarity be exactly 0?**
A: No. Perfect orthogonality (cos=0) isn't necessary. Values < 0.2 indicate good separation.

**Q: How do I know if rotation is actually being applied?**
A: Check:
1. Orthogonality error is low (< 1e-5)
2. Linear probe accuracy is well above random (> 80%)
3. Embedding separation metrics show clear difference

---

**Created:** 2025-11-14
**Model:** GPT-2 Medium + ASIDE-Gen
**Framework:** PyTorch + Transformers + PEFT
