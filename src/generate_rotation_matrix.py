"""
ASIDE-Gen Rotation Matrix Generator
====================================
Generates a fixed orthogonal rotation matrix R for the ASIDE-Gen architecture.

Mathematical Properties:
- R is orthogonal: R^T @ R = I (preserves vector norms)
- Generated via QR decomposition for numerical stability
- Non-learnable (will be registered as buffer in model)

For Mistral-7B-v0.1: hidden_size = 4096
"""

import torch
import os
from pathlib import Path
import time


def generate_orthogonal_matrix(dim: int, seed: int = 42, dtype: torch.dtype = torch.float32) -> torch.Tensor:
    """
    Generate an orthogonal matrix using QR decomposition.

    Args:
        dim: Dimension of the square matrix (hidden_size)
        seed: Random seed for reproducibility
        dtype: PyTorch dtype (default: float32)

    Returns:
        Orthogonal matrix R of shape (dim, dim)

    Mathematical Guarantee:
        The Q matrix from QR decomposition is orthogonal by construction.
    """
    torch.manual_seed(seed)

    # Generate random matrix
    A = torch.randn(dim, dim, dtype=dtype)

    # QR decomposition: A = QR where Q is orthogonal
    Q, R_qr = torch.linalg.qr(A)

    # Q is our orthogonal rotation matrix
    return Q


def validate_orthogonality(R: torch.Tensor, tolerance: float = 1e-5) -> dict:
    """
    Validate that R is orthogonal: R^T @ R = I

    Args:
        R: Matrix to validate
        tolerance: Numerical tolerance for identity check

    Returns:
        Dictionary with validation metrics
    """
    dim = R.shape[0]

    # Compute R^T @ R
    RTR = R.T @ R
    identity = torch.eye(dim, dtype=R.dtype)

    # Calculate deviation from identity
    deviation = RTR - identity
    max_deviation = torch.abs(deviation).max().item()
    frobenius_error = torch.norm(deviation, p='fro').item()

    # Check if orthogonal within tolerance
    is_orthogonal = max_deviation < tolerance

    return {
        'is_orthogonal': is_orthogonal,
        'max_deviation': max_deviation,
        'frobenius_error': frobenius_error,
        'tolerance': tolerance
    }


def validate_norm_preservation(R: torch.Tensor, num_samples: int = 100, seed: int = 42) -> dict:
    """
    Validate that R preserves vector norms: ||R @ v|| = ||v||

    Args:
        R: Orthogonal matrix
        num_samples: Number of random vectors to test
        seed: Random seed

    Returns:
        Dictionary with norm preservation metrics
    """
    torch.manual_seed(seed)
    dim = R.shape[0]

    max_norm_error = 0.0
    mean_norm_error = 0.0

    for _ in range(num_samples):
        # Generate random vector
        v = torch.randn(dim, dtype=R.dtype)

        # Compute norms
        original_norm = torch.norm(v, p=2).item()
        rotated_norm = torch.norm(R @ v, p=2).item()

        # Calculate error
        norm_error = abs(rotated_norm - original_norm)
        max_norm_error = max(max_norm_error, norm_error)
        mean_norm_error += norm_error

    mean_norm_error /= num_samples

    return {
        'num_samples': num_samples,
        'max_norm_error': max_norm_error,
        'mean_norm_error': mean_norm_error
    }


def calculate_memory_size(R: torch.Tensor) -> dict:
    """Calculate memory footprint of the rotation matrix."""
    num_elements = R.numel()
    bytes_per_element = R.element_size()
    total_bytes = num_elements * bytes_per_element

    return {
        'num_elements': num_elements,
        'bytes_per_element': bytes_per_element,
        'total_bytes': total_bytes,
        'megabytes': total_bytes / (1024 ** 2),
        'shape': tuple(R.shape)
    }


def main():
    """Main execution function."""

    print("=" * 80)
    print("ASIDE-Gen Rotation Matrix Generation - Phase 1")
    print("=" * 80)
    print()

    # Configuration
    HIDDEN_SIZE = 4096  # Mistral-7B-v0.1
    SEED = 42
    DTYPE = torch.float32
    TOLERANCE = 1e-5
    OUTPUT_PATH = Path("K:/aside/data/rotation_matrix/aside_rotation_matrix.pt")

    print(f"Configuration:")
    print(f"  Model: Mistral-7B-v0.1")
    print(f"  Hidden Size: {HIDDEN_SIZE}")
    print(f"  Seed: {SEED}")
    print(f"  Dtype: {DTYPE}")
    print(f"  Tolerance: {TOLERANCE}")
    print(f"  Output Path: {OUTPUT_PATH}")
    print()

    # Generate orthogonal matrix
    print("Generating orthogonal rotation matrix...")
    start_time = time.time()
    R = generate_orthogonal_matrix(HIDDEN_SIZE, seed=SEED, dtype=DTYPE)
    generation_time = time.time() - start_time
    print(f"  Generation completed in {generation_time:.3f} seconds")
    print()

    # Validate orthogonality
    print("Validating orthogonality (R^T @ R = I)...")
    ortho_metrics = validate_orthogonality(R, tolerance=TOLERANCE)
    print(f"  Matrix Shape: {R.shape}")
    print(f"  Is Orthogonal: {ortho_metrics['is_orthogonal']}")
    print(f"  Max Deviation from Identity: {ortho_metrics['max_deviation']:.2e}")
    print(f"  Frobenius Error: {ortho_metrics['frobenius_error']:.2e}")
    print(f"  Tolerance: {ortho_metrics['tolerance']:.2e}")

    if not ortho_metrics['is_orthogonal']:
        print("  WARNING: Matrix is not orthogonal within tolerance!")
    else:
        print("  PASS: Matrix is orthogonal")
    print()

    # Validate norm preservation
    print("Validating norm preservation (||R @ v|| = ||v||)...")
    norm_metrics = validate_norm_preservation(R, num_samples=100, seed=SEED)
    print(f"  Number of Test Vectors: {norm_metrics['num_samples']}")
    print(f"  Max Norm Error: {norm_metrics['max_norm_error']:.2e}")
    print(f"  Mean Norm Error: {norm_metrics['mean_norm_error']:.2e}")

    if norm_metrics['max_norm_error'] < 1e-4:
        print("  PASS: Norm preservation verified")
    else:
        print("  WARNING: Norm preservation error is high!")
    print()

    # Calculate memory size
    print("Memory Footprint:")
    mem_metrics = calculate_memory_size(R)
    print(f"  Shape: {mem_metrics['shape']}")
    print(f"  Total Elements: {mem_metrics['num_elements']:,}")
    print(f"  Bytes per Element: {mem_metrics['bytes_per_element']}")
    print(f"  Total Size: {mem_metrics['megabytes']:.2f} MB")
    print()

    # Save rotation matrix
    print(f"Saving rotation matrix to {OUTPUT_PATH}...")
    OUTPUT_PATH.parent.mkdir(parents=True, exist_ok=True)
    torch.save(R, OUTPUT_PATH)
    print(f"  Saved successfully")
    print()

    # Verify saved file
    print("Verifying saved file...")
    R_loaded = torch.load(OUTPUT_PATH)
    if torch.allclose(R, R_loaded):
        print("  PASS: Saved matrix matches generated matrix")
    else:
        print("  ERROR: Saved matrix does not match!")
    print()

    # Summary
    print("=" * 80)
    print("VALIDATION SUMMARY")
    print("=" * 80)
    print(f"Matrix Dimension: {HIDDEN_SIZE} x {HIDDEN_SIZE}")
    print(f"Orthogonality: {'PASS' if ortho_metrics['is_orthogonal'] else 'FAIL'}")
    print(f"  Max Deviation: {ortho_metrics['max_deviation']:.2e}")
    print(f"Norm Preservation: {'PASS' if norm_metrics['max_norm_error'] < 1e-4 else 'FAIL'}")
    print(f"  Max Error: {norm_metrics['max_norm_error']:.2e}")
    print(f"Memory Size: {mem_metrics['megabytes']:.2f} MB")
    print(f"Output File: {OUTPUT_PATH}")
    print("=" * 80)

    if ortho_metrics['is_orthogonal'] and norm_metrics['max_norm_error'] < 1e-4:
        print("\nALL VALIDATIONS PASSED - Ready for ASIDE-Gen integration")
    else:
        print("\nWARNING: Some validations failed")


if __name__ == "__main__":
    main()
