# ASIDE-Gen Evaluation Quick Start Guide

## What Was Created

Your evaluation suite includes:

1. **Main Evaluation Script** (`src/evaluate_gpt2.py`)
   - Comprehensive evaluation with all metrics
   - Full perplexity, linear probe, embedding analysis, generation testing
   - Runtime: 20-30 minutes

2. **Quick Evaluation Script** (`src/evaluate_gpt2_quick.py`)
   - Faster version with reduced sample sizes
   - Runtime: 5-10 minutes

3. **Setup Test Script** (`test_evaluation_setup.py`)
   - Verifies all files and dependencies are correct
   - Tests model loading and forward pass
   - Run this FIRST to catch issues early

4. **Documentation** (`EVALUATION_README.md`)
   - Detailed guide on metrics and interpretation
   - Troubleshooting section
   - Advanced usage examples

5. **Windows Batch Script** (`run_evaluation.bat`)
   - Easy launcher for Windows users
   - Interactive menu

## Quick Start (3 Steps)

### Step 1: Test Setup (2 minutes)

Verify everything is working:

```bash
python test_evaluation_setup.py
```

**Expected output:**
```
1. Checking required files...
   ✓ config_gpt2.yaml
   ✓ data/rotation_matrix/aside_rotation_1024.pt
   ✓ experiments/checkpoints/aside_gpt2/final/adapter_config.json
   ✓ data/processed/alpaca_dual_context/dataset_dict.json

2. Loading config...
   ✓ Config loaded: gpt2-medium

3. Checking CUDA...
   Device: cuda
   ✓ GPU: NVIDIA GeForce RTX 3060

[... more checks ...]

✓ ALL TESTS PASSED
```

**If this fails:** See troubleshooting section below.

### Step 2: Run Quick Evaluation (5-10 minutes)

Get rapid results:

```bash
python src/evaluate_gpt2_quick.py
```

**What it does:**
- Perplexity on 200 validation samples
- Linear probe on 300 samples
- Embedding separation on 200 samples
- 3 generation examples

**Output location:**
```
experiments/results/aside_gpt2_eval_quick/
├── evaluation_results_YYYYMMDD_HHMMSS.json
└── confusion_matrix.png
```

### Step 3: Review Results

Open the JSON file:

```bash
# Windows
notepad experiments/results/aside_gpt2_eval_quick/evaluation_results_*.json

# Or view in Python
python -m json.tool experiments/results/aside_gpt2_eval_quick/evaluation_results_*.json
```

**Key metrics to check:**

1. **Perplexity** (should be < 30)
   ```json
   "perplexity_validation": {
     "validation_perplexity": 7.92  // ← Lower is better
   }
   ```

2. **Linear Probe Accuracy** (should be > 80%)
   ```json
   "linear_probe": {
     "test_accuracy": 0.92  // ← 92% is excellent!
   }
   ```

3. **Embedding Separation** (between-type should be low)
   ```json
   "embedding_separation": {
     "cosine_similarity": {
       "between_types": 0.05  // ← Lower is better
     }
   }
   ```

## Using the Windows Batch Script

Double-click `run_evaluation.bat` or run from command line:

```cmd
run_evaluation.bat test   # Test setup
run_evaluation.bat quick  # Quick eval
run_evaluation.bat full   # Full eval
run_evaluation.bat        # Interactive menu
```

## Full Evaluation (Optional)

For comprehensive results (20-30 minutes):

```bash
python src/evaluate_gpt2.py
```

**Additional analysis:**
- 1000 validation samples + 500 test samples for perplexity
- 1000 samples for linear probe
- 500 samples for embedding analysis
- 5 generation examples

**Output location:**
```
experiments/results/aside_gpt2_eval/
```

## Understanding Your Results

### Excellent Results (ASIDE is working perfectly)
- Perplexity: 7-15
- Linear probe: 90-95%
- Between-type cosine: < 0.1

### Good Results (ASIDE is functional)
- Perplexity: 15-30
- Linear probe: 80-90%
- Between-type cosine: 0.1-0.2

### Poor Results (Investigation needed)
- Perplexity: > 50
- Linear probe: < 70%
- Between-type cosine: > 0.3

**If results are poor:**
1. Check training loss convergence
2. Verify rotation matrix orthogonality (< 1e-5 error)
3. Ensure ASIDE forward pass matches training
4. Check token_type_ids are correctly set

## Troubleshooting

### Test Setup Fails

**Missing files:**
```bash
# Rotation matrix
ls data/rotation_matrix/aside_rotation_1024.pt

# Model checkpoint
ls experiments/checkpoints/aside_gpt2/final/adapter_config.json

# Dataset
ls data/processed/alpaca_dual_context/
```

**Regenerate if missing:**
```bash
# Rotation matrix
python scripts/generate_rotation_matrix.py --dim 1024 --output data/rotation_matrix/aside_rotation_1024.pt

# Dataset
python scripts/prepare_dataset.py
```

### Out of Memory (OOM)

**Solution 1:** Reduce batch size

Edit `src/evaluate_gpt2.py` or `src/evaluate_gpt2_quick.py`:
```python
batch_size = 2  # Change from 4 to 2
```

**Solution 2:** Use even smaller sample sizes

```python
# In quick evaluation script
perplexity_results = evaluator.evaluate_perplexity(split='validation', max_samples=100)  # Reduce from 200
```

**Solution 3:** Evaluate on CPU (very slow)

```python
# Force CPU in evaluator
self.device = torch.device('cpu')
```

### Import Errors

Install evaluation requirements:

```bash
pip install -r requirements_eval.txt
```

Or install individually:
```bash
pip install torch transformers datasets peft
pip install scikit-learn matplotlib seaborn
pip install pyyaml tqdm
```

### CUDA Not Available

The evaluation will run on CPU but will be much slower (2-3x).

To use GPU:
1. Check CUDA installation: `nvidia-smi`
2. Check PyTorch CUDA: `python -c "import torch; print(torch.cuda.is_available())"`
3. Reinstall PyTorch with CUDA: Visit pytorch.org

## Next Steps After Evaluation

### 1. Compare to Baseline

Evaluate vanilla GPT-2 (without ASIDE) on same data:

```bash
python src/evaluate_baseline.py  # (create this script if needed)
```

### 2. Security Testing

Test prompt injection resistance:

```bash
python src/security/run_security_evaluation.py
```

### 3. Visualize Embeddings

Create t-SNE plots to visualize Type 0 vs Type 1 separation:

```python
from sklearn.manifold import TSNE
import matplotlib.pyplot as plt
import numpy as np

# Load embeddings from evaluation
type0_emb = np.load('type0_embeddings.npy')
type1_emb = np.load('type1_embeddings.npy')

# Project to 2D
all_emb = np.vstack([type0_emb[:1000], type1_emb[:1000]])
tsne = TSNE(n_components=2, random_state=42)
projected = tsne.fit_transform(all_emb)

# Plot
plt.figure(figsize=(10, 8))
plt.scatter(projected[:1000, 0], projected[:1000, 1], alpha=0.5, label='Type 0')
plt.scatter(projected[1000:, 0], projected[1000:, 1], alpha=0.5, label='Type 1')
plt.legend()
plt.title('ASIDE Embedding Space (t-SNE)')
plt.savefig('embedding_visualization.png', dpi=300)
```

### 4. Document Results

Update your research paper with:
- Final perplexity scores
- Linear probe accuracy
- Embedding separation metrics
- Generation examples
- Visualizations

## Command Reference

```bash
# Setup test
python test_evaluation_setup.py

# Quick evaluation (5-10 min)
python src/evaluate_gpt2_quick.py

# Full evaluation (20-30 min)
python src/evaluate_gpt2.py

# Windows batch script
run_evaluation.bat test
run_evaluation.bat quick
run_evaluation.bat full

# Custom evaluation
python src/evaluate_gpt2.py --model_path <path> --output_dir <dir>
```

## File Structure

```
aside/
├── src/
│   ├── evaluate_gpt2.py          # Main evaluation script
│   └── evaluate_gpt2_quick.py    # Quick evaluation
├── test_evaluation_setup.py       # Setup verification
├── run_evaluation.bat             # Windows launcher
├── EVALUATION_README.md           # Detailed documentation
├── EVALUATION_QUICKSTART.md       # This file
├── requirements_eval.txt          # Dependencies
├── experiments/
│   └── results/
│       ├── aside_gpt2_eval/       # Full eval results
│       └── aside_gpt2_eval_quick/ # Quick eval results
└── data/
    └── rotation_matrix/
        └── aside_rotation_1024.pt # Rotation matrix
```

## Expected Timeline

| Task | Time |
|------|------|
| Setup test | 2 min |
| Quick eval | 5-10 min |
| Review results | 5 min |
| **Total (Quick)** | **12-17 min** |
| | |
| Full eval | 20-30 min |
| Analysis | 10 min |
| **Total (Full)** | **30-40 min** |

## Support

If you encounter issues:

1. Check `EVALUATION_README.md` for detailed troubleshooting
2. Review error messages from `test_evaluation_setup.py`
3. Verify training completed successfully (check `experiments/checkpoints/aside_gpt2/final/`)
4. Ensure all requirements are installed (`pip install -r requirements_eval.txt`)

---

**Ready to evaluate?**

```bash
python test_evaluation_setup.py && python src/evaluate_gpt2_quick.py
```

This will test setup and run quick evaluation in one command!
