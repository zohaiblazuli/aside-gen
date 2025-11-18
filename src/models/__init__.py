"""
ASIDE Models Package
Token-Type-Conditioned Embedding Architecture

This package contains the ASIDE-L2 model implementation with conditional
rotation in embedding space for geometric separation of instruction and data tokens.

Main Components:
    - ASIDEMistralModel: ASIDE-augmented Mistral model
    - load_aside_model: Load ASIDE model with rotation matrix
    - Helper utilities for validation and analysis

Usage:
    from src.models import ASIDEMistralModel, load_aside_model

    # Load ASIDE model with rotation matrix
    model = load_aside_model(
        model_name="mistralai/Mistral-7B-v0.1",
        rotation_matrix_path="data/rotation_matrix/aside_rotation_matrix.pt",
        load_in_4bit=True
    )

    # Forward pass with token_type_ids
    outputs = model(
        input_ids=input_ids,
        token_type_ids=token_type_ids,  # 0=instruction, 1=data
        labels=labels
    )

Author: ASIDE Neural Architect
Phase: 2 (ASIDE-L2 Architecture)
"""

# Import main model class from parent src directory
import sys
from pathlib import Path

# Add parent directory to path to import from src/
src_dir = Path(__file__).parent.parent
if str(src_dir) not in sys.path:
    sys.path.insert(0, str(src_dir))

# Import from existing implementation
from model import ASIDEMistralModel, load_aside_model
from model_utils import (
    prepare_aside_model_for_qlora,
    validate_rotation_frozen,
    validate_geometric_separation,
    test_forward_pass,
    verify_norm_preservation,
    calculate_memory_footprint,
    load_config
)

__all__ = [
    'ASIDEMistralModel',
    'load_aside_model',
    'prepare_aside_model_for_qlora',
    'validate_rotation_frozen',
    'validate_geometric_separation',
    'test_forward_pass',
    'verify_norm_preservation',
    'calculate_memory_footprint',
    'load_config',
]

__version__ = '2.0.0'
__author__ = 'ASIDE Neural Architect'
