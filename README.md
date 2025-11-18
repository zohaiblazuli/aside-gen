# ASIDE-Gen: Attention-based Selective Differentiation for Instruction and Data Embeddings

## Project Overview

ASIDE-Gen implements a novel architecture for language models that creates geometric separation between instruction and data tokens using orthogonal rotations. This project is specifically designed for Mistral-7B-v0.1.

## Architecture Components

### 1. Orthogonal Rotation Matrix (R)
- **Purpose**: Create geometric separation between instruction and data embeddings
- **Properties**:
  - Orthogonal: R^T @ R = I
  - Preserves vector norms: ||R @ v|| = ||v||
  - Non-learnable (registered as buffer)
- **Dimensions**: 4096 × 4096 (Mistral-7B hidden size)

### 2. Token-Type-Conditioned Embedding Layer
- Branches on token_type_ids:
  - token_type_id == 0: Standard embedding (instruction tokens)
  - token_type_id == 1: Rotated embedding R @ E (data tokens)

### 3. Generative Taint Tracking
- Monitors attention weights during generation
- Calculates taint score from attention to data tokens
- Applies rotation when taint_score > threshold

## Project Structure

```
aside/
├── data/
│   └── rotation_matrix/
│       └── aside_rotation_matrix.pt    # Pre-generated orthogonal matrix
├── src/
│   └── generate_rotation_matrix.py     # Rotation matrix generator
├── notebooks/
│   └── 01_rotation_matrix_validation.ipynb  # Validation notebook
└── README.md
```

## Phase 1: Rotation Matrix Generation (COMPLETED)

### Implementation

The rotation matrix R has been generated using QR decomposition for guaranteed orthogonality.

**File**: `src/generate_rotation_matrix.py`

**Key Features**:
- Generates 4096×4096 orthogonal matrix using torch.linalg.qr
- Validates orthogonality with tolerance 1e-5
- Validates norm preservation on 100 random vectors
- Reproducible (seed=42)
- Memory-efficient (64 MB)

### Validation Results

```
Matrix Dimension: 4096 x 4096
Orthogonality: PASS
  Max Deviation: 5.96e-07
Norm Preservation: PASS
  Max Error: 1.91e-05
Memory Size: 64.00 MB
Output File: K:\aside\data\rotation_matrix\aside_rotation_matrix.pt
```

**Mathematical Verification**:
- **Orthogonality**: R^T @ R ≈ I with max deviation 5.96e-07
- **Norm Preservation**: ||R @ v|| - ||v|| < 1.91e-05 for all test vectors
- **Eigenvalues**: All have magnitude ≈ 1 (verified on subset)
- **Condition Number**: ≈ 1.0 (perfect numerical stability)

### Usage

```python
import torch

# Load rotation matrix
R = torch.load("K:/aside/data/rotation_matrix/aside_rotation_matrix.pt")

# Apply rotation to embedding
data_embedding = R @ instruction_embedding

# Verify orthogonality
RTR = R.T @ R
identity = torch.eye(4096)
assert torch.allclose(RTR, identity, atol=1e-5)
```

### Regenerate Matrix

```bash
python src/generate_rotation_matrix.py
```

### Validation Notebook

The notebook `notebooks/01_rotation_matrix_validation.ipynb` provides comprehensive validation:

1. **Orthogonality Validation**: Heatmaps and deviation statistics
2. **Norm Preservation**: Scatter plots and error distributions
3. **Eigenvalue Analysis**: Complex plane visualization
4. **Condition Number**: Numerical stability check
5. **Geometric Separation**: Cosine similarity analysis
6. **Angular Distance**: Quantifies rotation effect
7. **2D Projection**: PCA visualization of separation

**Generated Visualizations**:
- `orthogonality_validation.png`
- `norm_preservation_validation.png`
- `eigenvalue_analysis.png`
- `geometric_separation.png`
- `angular_distance_analysis.png`
- `2d_projection_visualization.png`

## Next Phases

### Phase 2: Token-Type-Conditioned Embedding Layer
- Extend Mistral embedding layer
- Implement branching logic based on token_type_ids
- Preserve backward compatibility

### Phase 3: Generative Taint Tracking
- Modify generate() method
- Hook attention weights from final layer
- Implement threshold-based rotation decision
- Maintain token_type_ids during generation

## Requirements

```
torch>=2.0.0
numpy>=1.24.0
matplotlib>=3.7.0
seaborn>=0.12.0
scikit-learn>=1.3.0
transformers>=4.30.0  (for Phase 2+)
```

## Mathematical Background

### Why Orthogonal Rotation?

Orthogonal matrices preserve:
1. **Vector norms**: Information magnitude unchanged
2. **Relative angles**: Geometric relationships preserved
3. **Numerical stability**: Condition number = 1

This ensures that rotated data embeddings maintain their semantic properties while being geometrically separated from instruction embeddings.

### Taint Tracking Mathematics

Given attention weights A ∈ R^(seq_len × seq_len) and token types T ∈ {0,1}^seq_len:

```
taint_score = Σ A[new_token, i] * T[i]
              i

if taint_score > threshold:
    new_embedding ← R @ new_embedding
    new_token_type ← 1
```

## License

[To be determined]

## Citation

[To be added after paper publication]

## Contact

[Your contact information]
