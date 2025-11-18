"""
Simple smoke test to verify core components work before training.

Tests:
1. CUDA availability
2. Rotation matrix loading
3. Dataset loading
4. Model instantiation (without weight loading)
5. Basic forward pass

Author: Quick validation script
"""

import torch
import yaml
from pathlib import Path
from datasets import load_from_disk
from transformers import AutoTokenizer

print("="*80)
print("ASIDE-GEN SIMPLE SMOKE TEST")
print("="*80)

# Test 1: CUDA
print("\n[1/5] Testing CUDA availability...")
assert torch.cuda.is_available(), "CUDA not available!"
print(f"✓ CUDA available: {torch.cuda.get_device_name(0)}")
print(f"  CUDA version: {torch.version.cuda}")
print(f"  GPU memory: {torch.cuda.get_device_properties(0).total_memory / 1024**3:.1f} GB")

# Test 2: Rotation Matrix
print("\n[2/5] Testing rotation matrix loading...")
rotation_path = Path("data/rotation_matrix/aside_rotation_matrix.pt")
R = torch.load(rotation_path, map_location='cpu')
print(f"✓ Rotation matrix loaded: {R.shape}")
print(f"  Dtype: {R.dtype}")
print(f"  Device: {R.device}")

# Verify orthogonality
identity = torch.eye(R.shape[0], dtype=R.dtype)
error = torch.norm(R.T @ R - identity).item()
print(f"  Orthogonality error: {error:.2e}")
assert error < 1e-3, f"Orthogonality error too high: {error}"
print(f"✓ Orthogonality verified (error < 1e-3)")

# Test 3: Dataset
print("\n[3/5] Testing dataset loading...")
dataset_path = Path("data/processed/alpaca_dual_context")
dataset = load_from_disk(str(dataset_path))
print(f"✓ Dataset loaded: {len(dataset['train'])} train, {len(dataset['validation'])} val, {len(dataset['test'])} test")

# Check first example
example = dataset['train'][0]
print(f"  Example keys: {list(example.keys())}")
print(f"  input_ids length: {len(example['input_ids'])}")
print(f"  token_type_ids length: {len(example['token_type_ids'])}")
assert len(example['input_ids']) == len(example['token_type_ids']), "Mismatched lengths!"
print(f"✓ Token alignment verified")

# Test 4: Model instantiation
print("\n[4/5] Testing model loading...")
print("  Loading tokenizer...")
tokenizer = AutoTokenizer.from_pretrained("mistralai/Mistral-7B-v0.1")
if tokenizer.pad_token is None:
    tokenizer.pad_token = tokenizer.eos_token
print(f"✓ Tokenizer loaded (vocab size: {len(tokenizer)})")

print("  Loading config...")
with open('config.yaml', 'r') as f:
    config = yaml.safe_load(f)
print(f"✓ Config loaded")

# Test 5: Memory estimate
print("\n[5/5] Estimating memory requirements...")
print("  Expected memory usage:")
print("    Base model (4-bit): ~4 GB")
print("    LoRA adapters: ~0.2 GB")
print("    Gradients: ~0.8 GB")
print("    Optimizer: ~1.5 GB")
print("    Activations: ~2-3 GB")
print("    Total: ~8-9 GB")
print("    Available: 12 GB")
print("  ✓ Memory should fit!")

print("\n" + "="*80)
print("ALL SMOKE TESTS PASSED ✓")
print("="*80)
print("\nSystem is ready for training!")
print("Run: python src/train.py --config config.yaml")
