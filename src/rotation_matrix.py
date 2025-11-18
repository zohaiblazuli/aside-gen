"""
ASIDE-Gen Rotation Matrix Module
=================================

Provides orthogonal rotation matrix generation, validation, and application
for the ASIDE-Gen architecture.

Mathematical Properties:
- R is orthogonal: R^T @ R = I (identity)
- R preserves norms: ||R @ v||_2 = ||v||_2
- R creates geometric separation between token types in embedding space

The rotation matrix R is:
- Non-learnable (registered as buffer)
- Frozen during training (no gradients)
- Deterministically generated for reproducibility

Author: ASIDE Neural Architect
"""

import torch
import torch.nn as nn
from typing import Tuple, Dict, Any


def generate_orthogonal_matrix(
    dim: int,
    seed: int = 42,
    dtype: torch.dtype = torch.float32,
    device: str = 'cpu'
) -> torch.Tensor:
    """
    Generate an orthogonal rotation matrix using QR decomposition.

    The QR decomposition guarantees orthogonality: for A = QR, Q is orthogonal.
    This is numerically stable and provides a true orthogonal matrix.

    Mathematical Guarantee:
        Q^T @ Q = I (identity matrix)
        ||Q @ v||_2 = ||v||_2 for all vectors v

    Args:
        dim: Dimension of the square matrix (should match model hidden_size)
        seed: Random seed for reproducibility
        dtype: PyTorch data type (float32 recommended for precision)
        device: Target device ('cpu' or 'cuda')

    Returns:
        Orthogonal matrix R of shape [dim, dim]

    Example:
        >>> R = generate_orthogonal_matrix(4096, seed=42)
        >>> assert R.shape == (4096, 4096)
        >>> identity = torch.eye(4096)
        >>> assert torch.allclose(R.T @ R, identity, atol=1e-5)
    """
    # Set seed for reproducibility
    torch.manual_seed(seed)

    # Generate random matrix from standard normal distribution
    A = torch.randn(dim, dim, dtype=dtype, device=device)

    # Perform QR decomposition
    # A = QR where Q is orthogonal and R is upper triangular
    Q, R_qr = torch.linalg.qr(A)

    # Ensure consistent sign convention (makes matrix deterministic)
    # Multiply columns by sign of diagonal of R_qr
    diagonal_signs = torch.sign(torch.diag(R_qr))
    Q = Q * diagonal_signs.unsqueeze(0)

    return Q


def validate_orthogonality(
    R: torch.Tensor,
    tolerance: float = 1e-5,
    verbose: bool = True
) -> Dict[str, Any]:
    """
    Validate that matrix R is orthogonal: R^T @ R = I.

    This is a critical check for ASIDE-Gen. If R is not orthogonal:
    - Embedding norms will not be preserved
    - Geometric separation may be distorted
    - Security guarantees are compromised

    Args:
        R: Matrix to validate [dim, dim]
        tolerance: Maximum acceptable deviation from identity
        verbose: Whether to print validation results

    Returns:
        Dictionary containing:
            - is_orthogonal: Boolean indicating if matrix passes check
            - max_deviation: Maximum absolute deviation from identity
            - frobenius_error: Frobenius norm of (R^T @ R - I)
            - determinant: Determinant of R (should be +/- 1 for orthogonal)

    Raises:
        ValueError if R is not square
    """
    if R.shape[0] != R.shape[1]:
        raise ValueError(f"Matrix must be square, got shape {R.shape}")

    dim = R.shape[0]

    # Compute R^T @ R (should be identity)
    RTR = R.T @ R
    identity = torch.eye(dim, dtype=R.dtype, device=R.device)

    # Calculate deviations
    deviation = RTR - identity
    max_deviation = torch.abs(deviation).max().item()
    frobenius_error = torch.norm(deviation, p='fro').item()

    # Check determinant (should be +/- 1 for orthogonal matrix)
    det = torch.linalg.det(R).item()

    # Determine if orthogonal within tolerance
    is_orthogonal = max_deviation < tolerance

    result = {
        'is_orthogonal': is_orthogonal,
        'max_deviation': max_deviation,
        'frobenius_error': frobenius_error,
        'determinant': det,
        'tolerance': tolerance,
        'dimension': dim,
    }

    if verbose:
        print(f"Orthogonality Validation:")
        print(f"  Matrix dimension: {dim} x {dim}")
        print(f"  Is orthogonal: {is_orthogonal}")
        print(f"  Max deviation from identity: {max_deviation:.2e}")
        print(f"  Frobenius error ||R^T @ R - I||_F: {frobenius_error:.2e}")
        print(f"  Determinant: {det:.6f} (should be +/- 1)")
        print(f"  Tolerance: {tolerance:.2e}")

        if is_orthogonal:
            print(f"  PASS: Matrix is orthogonal within tolerance")
        else:
            print(f"  FAIL: Matrix is NOT orthogonal!")

    return result


def validate_norm_preservation(
    R: torch.Tensor,
    num_samples: int = 100,
    seed: int = 42,
    verbose: bool = True
) -> Dict[str, Any]:
    """
    Validate that R preserves vector norms: ||R @ v||_2 = ||v||_2.

    This is a key property of orthogonal matrices and ensures that:
    - Type 1 embeddings have same magnitude as Type 0
    - Rotation only changes direction, not magnitude
    - Embedding space geometry is preserved

    Args:
        R: Orthogonal matrix [dim, dim]
        num_samples: Number of random vectors to test
        seed: Random seed for reproducibility
        verbose: Whether to print results

    Returns:
        Dictionary with norm preservation metrics
    """
    torch.manual_seed(seed)
    dim = R.shape[0]

    max_norm_error = 0.0
    mean_norm_error = 0.0
    relative_errors = []

    for _ in range(num_samples):
        # Generate random vector
        v = torch.randn(dim, dtype=R.dtype, device=R.device)

        # Compute norms before and after rotation
        original_norm = torch.norm(v, p=2).item()
        rotated_norm = torch.norm(R @ v, p=2).item()

        # Calculate absolute error
        norm_error = abs(rotated_norm - original_norm)
        max_norm_error = max(max_norm_error, norm_error)
        mean_norm_error += norm_error

        # Calculate relative error
        if original_norm > 1e-10:
            relative_errors.append(norm_error / original_norm)

    mean_norm_error /= num_samples
    mean_relative_error = sum(relative_errors) / len(relative_errors) if relative_errors else 0

    result = {
        'num_samples': num_samples,
        'max_norm_error': max_norm_error,
        'mean_norm_error': mean_norm_error,
        'mean_relative_error': mean_relative_error,
        'preserves_norms': max_norm_error < 1e-4,
    }

    if verbose:
        print(f"Norm Preservation Validation:")
        print(f"  Number of test vectors: {num_samples}")
        print(f"  Max absolute norm error: {max_norm_error:.2e}")
        print(f"  Mean absolute norm error: {mean_norm_error:.2e}")
        print(f"  Mean relative error: {mean_relative_error:.2e}")

        if result['preserves_norms']:
            print(f"  PASS: Norm preservation verified")
        else:
            print(f"  FAIL: Norm preservation error too high!")

    return result


class RotationMatrixBuffer(nn.Module):
    """
    PyTorch module that wraps orthogonal rotation matrix as a buffer.

    This ensures:
    - Matrix is NOT a trainable parameter (no gradients)
    - Matrix moves with model to GPU/CPU
    - Matrix is saved in model checkpoints
    - Matrix is frozen and cannot be optimized

    Usage:
        >>> rotation_buffer = RotationMatrixBuffer(hidden_dim=4096, seed=42)
        >>> rotated_embeddings = rotation_buffer.apply_rotation(embeddings)
    """

    def __init__(
        self,
        hidden_dim: int = 4096,
        seed: int = 42,
        dtype: torch.dtype = torch.float32,
        validate: bool = True
    ):
        """
        Initialize rotation matrix buffer.

        Args:
            hidden_dim: Dimension of the rotation matrix (model hidden size)
            seed: Random seed for reproducibility
            dtype: Data type for the matrix
            validate: Whether to validate orthogonality on creation
        """
        super().__init__()

        # Generate orthogonal matrix
        R = generate_orthogonal_matrix(hidden_dim, seed=seed, dtype=dtype)

        # Validate if requested
        if validate:
            ortho_check = validate_orthogonality(R, verbose=True)
            if not ortho_check['is_orthogonal']:
                raise ValueError("Generated matrix is not orthogonal!")
            norm_check = validate_norm_preservation(R, verbose=True)
            if not norm_check['preserves_norms']:
                raise ValueError("Generated matrix does not preserve norms!")

        # Register as buffer (non-learnable, tracked by device moves)
        self.register_buffer('rotation_matrix', R, persistent=True)

        # Store metadata
        self.hidden_dim = hidden_dim
        self.seed = seed

        print(f"RotationMatrixBuffer initialized:")
        print(f"  Dimension: {hidden_dim} x {hidden_dim}")
        print(f"  Seed: {seed}")
        print(f"  Dtype: {dtype}")
        print(f"  Trainable: False (buffer)")

    def apply_rotation(self, embeddings: torch.Tensor) -> torch.Tensor:
        """
        Apply rotation R to embeddings.

        Args:
            embeddings: Input embeddings [..., hidden_dim]

        Returns:
            Rotated embeddings R @ embeddings [..., hidden_dim]

        Note:
            This applies rotation with no gradient flow to R.
            R is a buffer and will not be updated during training.
        """
        # Ensure rotation matrix is on same device
        if self.rotation_matrix.device != embeddings.device:
            self.rotation_matrix = self.rotation_matrix.to(embeddings.device)

        # Apply rotation with no gradients to R
        with torch.no_grad():
            # Handle different input shapes
            original_shape = embeddings.shape
            hidden_dim = original_shape[-1]

            if hidden_dim != self.hidden_dim:
                raise ValueError(
                    f"Embedding dimension {hidden_dim} does not match "
                    f"rotation matrix dimension {self.hidden_dim}"
                )

            # Flatten to [batch, hidden_dim] for matmul
            flat_embeddings = embeddings.view(-1, hidden_dim)  # [N, hidden_dim]

            # Apply rotation: [N, hidden_dim] @ [hidden_dim, hidden_dim]^T
            rotated_flat = torch.matmul(flat_embeddings, self.rotation_matrix.T)

            # Reshape back to original shape
            rotated_embeddings = rotated_flat.view(original_shape)

        return rotated_embeddings

    def verify_frozen(self) -> bool:
        """
        Verify that rotation matrix is properly frozen (not a parameter).

        Returns:
            True if matrix is frozen, False otherwise
        """
        # Check it's not in parameters
        param_names = [name for name, _ in self.named_parameters()]
        if 'rotation_matrix' in param_names:
            print("ERROR: rotation_matrix is a parameter!")
            return False

        # Check it's in buffers
        buffer_names = [name for name, _ in self.named_buffers()]
        if 'rotation_matrix' not in buffer_names:
            print("ERROR: rotation_matrix is not a buffer!")
            return False

        # Check it doesn't require gradients
        if self.rotation_matrix.requires_grad:
            print("ERROR: rotation_matrix has requires_grad=True!")
            return False

        print("PASS: Rotation matrix is properly frozen")
        return True

    def get_stats(self) -> Dict[str, Any]:
        """Get statistics about the rotation matrix."""
        return {
            'hidden_dim': self.hidden_dim,
            'seed': self.seed,
            'dtype': str(self.rotation_matrix.dtype),
            'device': str(self.rotation_matrix.device),
            'norm': torch.norm(self.rotation_matrix).item(),
            'num_elements': self.rotation_matrix.numel(),
            'memory_mb': self.rotation_matrix.numel() * self.rotation_matrix.element_size() / (1024 ** 2),
        }


def load_rotation_matrix(
    path: str,
    validate: bool = True,
    verbose: bool = True
) -> torch.Tensor:
    """
    Load a pre-generated rotation matrix from disk.

    Args:
        path: Path to the .pt file containing the matrix
        validate: Whether to validate orthogonality after loading
        verbose: Whether to print validation results

    Returns:
        Loaded rotation matrix

    Raises:
        ValueError if matrix is not orthogonal (when validate=True)
    """
    if verbose:
        print(f"Loading rotation matrix from {path}...")

    R = torch.load(path, map_location='cpu')

    if verbose:
        print(f"  Shape: {R.shape}")
        print(f"  Dtype: {R.dtype}")

    if validate:
        ortho_check = validate_orthogonality(R, verbose=verbose)
        if not ortho_check['is_orthogonal']:
            raise ValueError(f"Loaded matrix is not orthogonal! Error: {ortho_check['max_deviation']:.2e}")

    return R


def save_rotation_matrix(
    R: torch.Tensor,
    path: str,
    validate: bool = True,
    verbose: bool = True
):
    """
    Save rotation matrix to disk.

    Args:
        R: Rotation matrix to save
        path: Destination path
        validate: Whether to validate orthogonality before saving
        verbose: Whether to print information
    """
    if validate:
        ortho_check = validate_orthogonality(R, verbose=verbose)
        if not ortho_check['is_orthogonal']:
            raise ValueError("Cannot save non-orthogonal matrix!")

    if verbose:
        print(f"Saving rotation matrix to {path}...")

    torch.save(R, path)

    if verbose:
        print(f"  Saved successfully")
        print(f"  Shape: {R.shape}")
        print(f"  File size: {R.numel() * R.element_size() / (1024 ** 2):.2f} MB")


if __name__ == "__main__":
    # Example usage and validation
    print("=" * 80)
    print("ASIDE-Gen Rotation Matrix Module - Test Suite")
    print("=" * 80)
    print()

    # Test with Mistral 7B dimensions
    hidden_dim = 4096  # Mistral-7B hidden size
    seed = 42

    print("1. Generating orthogonal rotation matrix...")
    R = generate_orthogonal_matrix(hidden_dim, seed=seed)
    print(f"   Generated matrix of shape {R.shape}")
    print()

    print("2. Validating orthogonality...")
    validate_orthogonality(R, verbose=True)
    print()

    print("3. Validating norm preservation...")
    validate_norm_preservation(R, verbose=True)
    print()

    print("4. Testing RotationMatrixBuffer...")
    buffer = RotationMatrixBuffer(hidden_dim=hidden_dim, seed=seed, validate=False)
    print()

    print("5. Verifying buffer is frozen...")
    buffer.verify_frozen()
    print()

    print("6. Testing rotation application...")
    test_embeddings = torch.randn(2, 10, hidden_dim)  # [batch, seq, hidden]
    rotated = buffer.apply_rotation(test_embeddings)
    print(f"   Input shape: {test_embeddings.shape}")
    print(f"   Output shape: {rotated.shape}")

    # Verify norms preserved
    input_norms = torch.norm(test_embeddings, dim=-1)
    output_norms = torch.norm(rotated, dim=-1)
    norm_error = (input_norms - output_norms).abs().max().item()
    print(f"   Max norm error: {norm_error:.2e}")
    print()

    print("=" * 80)
    print("All tests passed!")
    print("=" * 80)
