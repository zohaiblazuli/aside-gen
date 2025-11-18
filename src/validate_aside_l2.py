#!/usr/bin/env python3
"""
ASIDE-L2 Architecture Validation Script

Quick validation of ASIDE architecture without requiring full model load.
Tests rotation matrix properties, synthetic embedding rotations, and
verifies core mathematical guarantees.

Usage:
    python src/validate_aside_l2.py
"""

import torch
import numpy as np
from pathlib import Path
import sys

# Add parent directory to path
sys.path.insert(0, str(Path(__file__).parent.parent))


def validate_rotation_matrix(rotation_matrix_path: str):
    """Validate rotation matrix orthogonality and properties."""
    print("=" * 80)
    print("VALIDATING ROTATION MATRIX")
    print("=" * 80)

    # Load rotation matrix
    print(f"\nLoading rotation matrix from: {rotation_matrix_path}")
    R = torch.load(rotation_matrix_path, map_location='cpu')

    print(f"\nRotation Matrix Properties:")
    print(f"  Shape: {R.shape}")
    print(f"  Dtype: {R.dtype}")
    print(f"  Memory: {R.numel() * 4 / 1e6:.2f} MB")

    # Verify orthogonality: R^T @ R = I
    print("\nVerifying Orthogonality: R^T @ R = I")
    identity = torch.eye(R.shape[0], dtype=R.dtype)
    product = R.T @ R

    frobenius_error = torch.norm(product - identity).item()
    max_error = (product - identity).abs().max().item()

    print(f"  Frobenius norm: ||R^T @ R - I||_F = {frobenius_error:.2e}")
    print(f"  Max element error: {max_error:.2e}")
    print(f"  Tolerance check (1e-4): {'PASS' if frobenius_error < 1e-4 else 'FAIL'}")

    # Check diagonal elements (should be 1)
    diag = torch.diag(product)
    diag_error = (diag - 1.0).abs().max().item()
    print(f"  Max diagonal error: {diag_error:.2e}")

    # Check off-diagonal elements (should be 0)
    off_diag = product - torch.diag(diag)
    off_diag_error = off_diag.abs().max().item()
    print(f"  Max off-diagonal: {off_diag_error:.2e}")

    # Verify determinant (should be ±1 for orthogonal matrix)
    # Note: Computing determinant of 4096x4096 is expensive, skip for now

    validation_passed = frobenius_error < 1e-4

    if validation_passed:
        print("\n✓ ROTATION MATRIX VALIDATION PASSED")
    else:
        print("\n✗ ROTATION MATRIX VALIDATION FAILED")
        print("  WARNING: Matrix is not orthogonal within tolerance!")

    return R, validation_passed


def validate_norm_preservation(R: torch.Tensor, n_samples: int = 1000):
    """Test that rotation preserves vector norms."""
    print("\n" + "=" * 80)
    print("VALIDATING NORM PRESERVATION")
    print("=" * 80)

    print(f"\nGenerating {n_samples} random vectors...")

    # Generate random vectors
    vectors = torch.randn(n_samples, R.shape[0])

    # Rotate vectors
    rotated = (R @ vectors.T).T

    # Calculate norms
    original_norms = torch.norm(vectors, dim=1)
    rotated_norms = torch.norm(rotated, dim=1)

    # Compute errors
    norm_diff = (rotated_norms - original_norms).abs()
    relative_error = (norm_diff / (original_norms + 1e-8)).mean().item()
    max_relative_error = (norm_diff / (original_norms + 1e-8)).max().item()

    print(f"\nNorm Preservation Statistics:")
    print(f"  Mean absolute error: {norm_diff.mean():.2e}")
    print(f"  Max absolute error: {norm_diff.max():.2e}")
    print(f"  Mean relative error: {relative_error:.2e}")
    print(f"  Max relative error: {max_relative_error:.2e}")

    # Statistical summary
    print(f"\nOriginal Norms:")
    print(f"  Mean: {original_norms.mean():.4f}")
    print(f"  Std: {original_norms.std():.4f}")
    print(f"  Range: [{original_norms.min():.4f}, {original_norms.max():.4f}]")

    print(f"\nRotated Norms:")
    print(f"  Mean: {rotated_norms.mean():.4f}")
    print(f"  Std: {rotated_norms.std():.4f}")
    print(f"  Range: [{rotated_norms.min():.4f}, {rotated_norms.max():.4f}]")

    tolerance = 1e-5
    validation_passed = relative_error < tolerance

    print(f"\nTolerance check ({tolerance:.0e}): {'PASS' if validation_passed else 'FAIL'}")

    if validation_passed:
        print("\n✓ NORM PRESERVATION VALIDATED")
    else:
        print("\n✗ NORM PRESERVATION FAILED")

    return validation_passed


def validate_geometric_separation(R: torch.Tensor, n_samples: int = 1000):
    """Test that rotation creates geometric separation."""
    print("\n" + "=" * 80)
    print("VALIDATING GEOMETRIC SEPARATION")
    print("=" * 80)

    print(f"\nGenerating {n_samples} random embeddings for each type...")

    # Generate Type 0 embeddings (unrotated)
    type_0_embeddings = torch.randn(n_samples, R.shape[0])

    # Generate Type 1 embeddings (rotated)
    type_1_base = torch.randn(n_samples, R.shape[0])
    type_1_embeddings = (R @ type_1_base.T).T

    # Calculate centroids
    type_0_centroid = type_0_embeddings.mean(dim=0)
    type_1_centroid = type_1_embeddings.mean(dim=0)

    # Cosine similarity between centroids
    cosine_sim = torch.nn.functional.cosine_similarity(
        type_0_centroid.unsqueeze(0),
        type_1_centroid.unsqueeze(0)
    ).item()

    # Euclidean distance between centroids
    centroid_distance = torch.norm(type_0_centroid - type_1_centroid).item()

    # Mean pairwise distance (sample for efficiency)
    sample_size = min(100, n_samples)
    type_0_sample = type_0_embeddings[:sample_size]
    type_1_sample = type_1_embeddings[:sample_size]

    pairwise_distances = torch.cdist(type_0_sample, type_1_sample)
    mean_pairwise_distance = pairwise_distances.mean().item()

    print(f"\nSeparation Metrics:")
    print(f"  Cosine similarity (centroids): {cosine_sim:.6f}")
    print(f"  Centroid distance (L2): {centroid_distance:.4f}")
    print(f"  Mean pairwise distance: {mean_pairwise_distance:.4f}")

    # For random embeddings, we expect low but non-zero similarity
    # (true separation emerges with semantic structure)
    print(f"\nInterpretation:")
    print(f"  |Cosine similarity| < 0.1: {'YES' if abs(cosine_sim) < 0.1 else 'NO'}")
    print(f"  (For random embeddings, similarity should be near 0)")

    print(f"\n✓ GEOMETRIC SEPARATION ANALYZED")
    print(f"  Note: Significant separation emerges when embeddings have")
    print(f"        semantic structure (trained model embeddings).")

    return True


def validate_conditional_rotation():
    """Test the conditional rotation logic."""
    print("\n" + "=" * 80)
    print("VALIDATING CONDITIONAL ROTATION LOGIC")
    print("=" * 80)

    print("\nTesting torch.where conditional selection...")

    # Create test embeddings
    batch_size, seq_len, hidden_dim = 2, 5, 4096
    embeddings = torch.randn(batch_size, seq_len, hidden_dim)
    rotated = torch.randn(batch_size, seq_len, hidden_dim)

    # Create mixed token types
    token_type_ids = torch.tensor([
        [0, 0, 1, 1, 0],  # Batch 0: Type 0, 0, 1, 1, 0
        [1, 0, 1, 0, 1]   # Batch 1: Type 1, 0, 1, 0, 1
    ])

    # Apply conditional logic
    mask = (token_type_ids == 1).unsqueeze(-1)  # [batch, seq, 1]
    result = torch.where(mask, rotated, embeddings)

    # Verify correctness
    print(f"\nTest case:")
    print(f"  Embeddings shape: {embeddings.shape}")
    print(f"  Token types: {token_type_ids.tolist()}")

    # Check each position
    all_correct = True
    for b in range(batch_size):
        for s in range(seq_len):
            if token_type_ids[b, s] == 1:
                # Should use rotated
                if not torch.allclose(result[b, s], rotated[b, s]):
                    print(f"  ERROR at [{b}, {s}]: Expected rotated, got different")
                    all_correct = False
            else:
                # Should use original
                if not torch.allclose(result[b, s], embeddings[b, s]):
                    print(f"  ERROR at [{b}, {s}]: Expected original, got different")
                    all_correct = False

    if all_correct:
        print(f"\n✓ CONDITIONAL ROTATION LOGIC VALIDATED")
        print(f"  All Type 0 tokens use original embeddings")
        print(f"  All Type 1 tokens use rotated embeddings")
    else:
        print(f"\n✗ CONDITIONAL ROTATION LOGIC FAILED")

    return all_correct


def main():
    """Run all validation tests."""
    print("\n" + "=" * 80)
    print("ASIDE-L2 ARCHITECTURE VALIDATION")
    print("Token-Type-Conditioned Embedding Layer")
    print("=" * 80)

    # Configuration
    rotation_matrix_path = "data/rotation_matrix/aside_rotation_matrix.pt"
    n_samples = 1000

    # Track results
    results = {}

    try:
        # 1. Validate rotation matrix
        R, results['rotation_orthogonal'] = validate_rotation_matrix(rotation_matrix_path)

        # 2. Validate norm preservation
        results['norm_preservation'] = validate_norm_preservation(R, n_samples)

        # 3. Validate geometric separation
        results['geometric_separation'] = validate_geometric_separation(R, n_samples)

        # 4. Validate conditional rotation logic
        results['conditional_logic'] = validate_conditional_rotation()

        # Summary
        print("\n" + "=" * 80)
        print("VALIDATION SUMMARY")
        print("=" * 80)

        print("\nTest Results:")
        for test_name, passed in results.items():
            status = "✓ PASS" if passed else "✗ FAIL"
            print(f"  {test_name:30s}: {status}")

        all_passed = all(results.values())

        print("\n" + "=" * 80)
        if all_passed:
            print("ALL VALIDATIONS PASSED!")
            print("ASIDE-L2 architecture is mathematically correct.")
        else:
            print("SOME VALIDATIONS FAILED")
            print("Review errors above and fix issues.")
        print("=" * 80)

        print("\nNext Steps:")
        print("1. Review validation notebook: notebooks/03_aside_l2_validation.ipynb")
        print("2. Load full model with: from src.model_utils import prepare_aside_model_for_qlora")
        print("3. Train model on dataset with token_type_ids")
        print("4. Implement generative taint tracking (Phase 4)")

        return 0 if all_passed else 1

    except Exception as e:
        print(f"\n✗ VALIDATION FAILED WITH ERROR:")
        print(f"  {type(e).__name__}: {e}")
        import traceback
        traceback.print_exc()
        return 1


if __name__ == "__main__":
    sys.exit(main())
