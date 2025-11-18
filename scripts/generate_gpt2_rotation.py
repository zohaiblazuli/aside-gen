"""
Generate 1024×1024 orthogonal rotation matrix for GPT-2 Medium.

GPT-2 Medium has hidden_size=1024, so we need a 1024×1024 rotation matrix
instead of the 4096×4096 matrix used for Mistral-7B.
"""

import torch
import numpy as np
from pathlib import Path

print("="*80)
print("GENERATING 1024×1024 ROTATION MATRIX FOR GPT-2 MEDIUM")
print("="*80)

# Set seed for reproducibility
torch.manual_seed(42)
np.random.seed(42)

# Generate random matrix
print("\n[1/4] Generating random 1024×1024 matrix...")
dim = 1024
random_matrix = torch.randn(dim, dim, dtype=torch.float32)
print(f"✓ Random matrix generated: {random_matrix.shape}")

# QR decomposition to get orthogonal matrix
print("\n[2/4] Performing QR decomposition...")
Q, R_qr = torch.linalg.qr(random_matrix)
print(f"✓ Q matrix (orthogonal): {Q.shape}")
print(f"  Dtype: {Q.dtype}")

# Verify orthogonality
print("\n[3/4] Verifying orthogonality...")
identity = torch.eye(dim, dtype=torch.float32)
product = Q.T @ Q
frobenius_error = torch.norm(product - identity).item()
max_error = torch.max(torch.abs(product - identity)).item()

print(f"✓ Frobenius norm error: {frobenius_error:.2e}")
print(f"✓ Max element error: {max_error:.2e}")

if frobenius_error < 1e-3:
    print("✓ Orthogonality verified (error < 1e-3)")
else:
    print(f"⚠ Warning: Orthogonality error {frobenius_error:.2e} exceeds threshold")

# Save rotation matrix
output_path = Path("data/rotation_matrix/aside_rotation_1024.pt")
output_path.parent.mkdir(parents=True, exist_ok=True)

print(f"\n[4/4] Saving rotation matrix to {output_path}...")
torch.save(Q, output_path)

# Verify save
file_size_mb = output_path.stat().st_size / (1024 * 1024)
print(f"✓ Saved successfully")
print(f"  File size: {file_size_mb:.2f} MB")
print(f"  Matrix shape: {Q.shape}")
print(f"  Dtype: {Q.dtype}")

# Test loading
print("\n[Verification] Testing load...")
loaded = torch.load(output_path)
assert loaded.shape == (1024, 1024), f"Wrong shape: {loaded.shape}"
assert torch.allclose(loaded, Q), "Loaded matrix doesn't match original"
print("✓ Load test passed")

print("\n" + "="*80)
print("ROTATION MATRIX GENERATION COMPLETE!")
print("="*80)
print(f"\nMatrix saved to: {output_path.absolute()}")
print(f"Ready to use with GPT-2 Medium (hidden_size=1024)")
