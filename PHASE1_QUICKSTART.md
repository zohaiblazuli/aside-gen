# Phase 1 Quick Start Guide: Rotation Matrix

## What Was Generated

Phase 1 has successfully generated and validated an orthogonal rotation matrix R for the ASIDE-Gen architecture.

**File Location**: `K:/aside/data/rotation_matrix/aside_rotation_matrix.pt`

**Size**: 64 MB (4096 × 4096 × 4 bytes)

## Validation Summary

```
✓ Orthogonality: PASS (max deviation: 5.96e-07)
✓ Norm Preservation: PASS (max error: 1.91e-05)
✓ Numerical Stability: PASS (condition number ≈ 1.0)
✓ Reproducibility: Seed 42
```

## Quick Usage Examples

### 1. Load the Rotation Matrix

```python
import torch

# Load the pre-generated rotation matrix
R = torch.load("K:/aside/data/rotation_matrix/aside_rotation_matrix.pt")

print(f"Shape: {R.shape}")  # torch.Size([4096, 4096])
print(f"Device: {R.device}")  # cpu
print(f"Dtype: {R.dtype}")  # torch.float32
```

### 2. Verify Orthogonality

```python
# Check R^T @ R = I
RTR = R.T @ R
identity = torch.eye(4096, dtype=R.dtype)
is_orthogonal = torch.allclose(RTR, identity, atol=1e-5)
print(f"Is orthogonal: {is_orthogonal}")  # True
```

### 3. Apply Rotation to Embeddings

```python
# Example: Rotate a batch of embeddings
# Input shape: [batch_size, hidden_dim]
batch_size = 8
hidden_dim = 4096

instruction_embeddings = torch.randn(batch_size, hidden_dim)

# Apply rotation to create data embeddings
data_embeddings = (R @ instruction_embeddings.T).T

# Verify norm preservation
original_norms = torch.norm(instruction_embeddings, p=2, dim=1)
rotated_norms = torch.norm(data_embeddings, p=2, dim=1)
print(f"Norm preservation error: {torch.abs(rotated_norms - original_norms).max().item():.2e}")
```

### 4. Move to GPU (if available)

```python
# Move rotation matrix to GPU
if torch.cuda.is_available():
    R_gpu = R.cuda()

    # Now you can rotate GPU tensors
    embeddings_gpu = torch.randn(8, 4096, device='cuda')
    rotated_gpu = (R_gpu @ embeddings_gpu.T).T
```

### 5. Register as Model Buffer (for Phase 2)

```python
import torch.nn as nn

class ASIDEEmbedding(nn.Module):
    def __init__(self, vocab_size, hidden_dim, rotation_matrix_path):
        super().__init__()

        # Standard embedding layer
        self.embedding = nn.Embedding(vocab_size, hidden_dim)

        # Load and register rotation matrix as buffer (non-learnable)
        R = torch.load(rotation_matrix_path)
        self.register_buffer('rotation_matrix', R)

    def forward(self, input_ids, token_type_ids):
        # Get base embeddings
        embeddings = self.embedding(input_ids)

        # Apply rotation where token_type_ids == 1 (data tokens)
        mask = (token_type_ids == 1).unsqueeze(-1)  # [batch, seq_len, 1]
        rotated = (self.rotation_matrix @ embeddings.T).T

        # Select based on token type
        output = torch.where(mask, rotated, embeddings)

        return output
```

## Validation Notebook

Run the comprehensive validation notebook:

```bash
jupyter notebook K:/aside/notebooks/01_rotation_matrix_validation.ipynb
```

This will generate visualizations showing:
- Orthogonality verification
- Norm preservation plots
- Eigenvalue distribution
- Geometric separation analysis
- Angular distance histograms
- 2D PCA projections

## Regenerate Matrix (if needed)

To regenerate with different settings:

```python
# Edit src/generate_rotation_matrix.py to change:
# - HIDDEN_SIZE (default: 4096)
# - SEED (default: 42)
# - DTYPE (default: torch.float32)
# - TOLERANCE (default: 1e-5)

# Then run:
python src/generate_rotation_matrix.py
```

## Integration Checklist for Phase 2

When implementing the token-type-conditioned embedding layer:

- [ ] Load rotation matrix using `torch.load()`
- [ ] Register as buffer using `module.register_buffer('rotation_matrix', R)`
- [ ] Implement branching logic on `token_type_ids`
- [ ] Handle case when `token_type_ids` is None (backward compatibility)
- [ ] Preserve batch and sequence dimensions
- [ ] Test with both CPU and GPU tensors
- [ ] Verify output shape matches input embedding shape
- [ ] Add assertions for dimension matching

## Key Properties to Remember

### Orthogonality
```
R^T @ R = I
```
This means R is its own inverse (up to transpose).

### Norm Preservation
```
||R @ v||_2 = ||v||_2
```
Rotation does not change magnitude, only direction.

### Computational Cost
- Matrix-vector product: O(d²) where d = 4096
- For batched embeddings [B, L, D]: reshape to [B*L, D] for efficiency
- Consider chunking for very large batches to manage memory

## Troubleshooting

### Out of Memory
If you get OOM errors when applying rotation to large batches:

```python
# Process in chunks
def rotate_in_chunks(R, embeddings, chunk_size=1000):
    """Rotate embeddings in chunks to save memory."""
    B, L, D = embeddings.shape
    embeddings_flat = embeddings.view(-1, D)

    rotated_chunks = []
    for i in range(0, len(embeddings_flat), chunk_size):
        chunk = embeddings_flat[i:i+chunk_size]
        rotated_chunk = (R @ chunk.T).T
        rotated_chunks.append(rotated_chunk)

    return torch.cat(rotated_chunks, dim=0).view(B, L, D)
```

### Numerical Precision
The matrix is stored in float32. For mixed precision training:

```python
# Convert to float16 for forward pass, but keep float32 master copy
R_fp16 = R.half()
rotated = (R_fp16 @ embeddings_fp16.T).T
```

## Performance Notes

On typical hardware:
- Loading time: ~200ms
- Single vector rotation: ~0.1ms
- Batch of 1000 vectors: ~10ms
- Memory overhead: 64 MB (negligible for modern GPUs)

## Next Steps

Ready to proceed to Phase 2: Token-Type-Conditioned Embedding Layer

See the main README.md for architecture overview and full project roadmap.
