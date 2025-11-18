"""
ASIDE-L2 Model Utilities
Utilities for loading, validating, and analyzing ASIDE models

This module provides helper functions for:
- Loading ASIDE models with QLoRA configuration
- Validating geometric separation properties
- Checking gradient flow and parameter freezing
- Calculating embedding statistics

Author: ASIDE Neural Architect
Phase: 2 (ASIDE-L2 Architecture)
"""

import torch
import torch.nn as nn
from transformers import AutoTokenizer, BitsAndBytesConfig
from peft import LoraConfig, get_peft_model, prepare_model_for_kbit_training
from typing import Optional, Dict, List, Tuple
import yaml
import os

try:
    from .model import ASIDEMistralModel, load_aside_model
except ImportError:
    from model import ASIDEMistralModel, load_aside_model


def load_config(config_path: str = "config.yaml") -> dict:
    """Load ASIDE configuration from YAML file."""
    with open(config_path, 'r') as f:
        config = yaml.safe_load(f)
    return config


def prepare_aside_model_for_qlora(
    model_name: str = "mistralai/Mistral-7B-v0.1",
    rotation_matrix_path: str = "data/rotation_matrix/aside_rotation_matrix.pt",
    config: Optional[dict] = None,
    device: str = "cuda",
) -> Tuple[ASIDEMistralModel, AutoTokenizer]:
    """
    Prepare ASIDE model for QLoRA training.

    This function:
    1. Loads base Mistral-7B in 4-bit quantization
    2. Wraps it with ASIDE embedding layer (rotation matrix)
    3. Applies LoRA configuration to attention/MLP modules
    4. Freezes rotation matrix (ensures no gradients)
    5. Prepares model for k-bit training

    Args:
        model_name: HuggingFace model identifier
        rotation_matrix_path: Path to rotation matrix .pt file
        config: ASIDE config dict (if None, loads from config.yaml)
        device: Target device

    Returns:
        (model, tokenizer) tuple ready for QLoRA training
    """
    # Load config if not provided
    if config is None:
        config = load_config()

    print("=" * 80)
    print("PREPARING ASIDE MODEL FOR QLORA TRAINING")
    print("=" * 80)

    # Load rotation matrix
    print(f"\n[1/6] Loading rotation matrix from {rotation_matrix_path}...")
    rotation_matrix = torch.load(rotation_matrix_path, map_location='cpu')
    print(f"✓ Rotation matrix loaded: shape {rotation_matrix.shape}, dtype {rotation_matrix.dtype}")

    # Verify orthogonality
    identity = torch.eye(rotation_matrix.shape[0])
    ortho_error = torch.norm(rotation_matrix.T @ rotation_matrix - identity).item()
    print(f"  Orthogonality check: ||R^T @ R - I||_F = {ortho_error:.2e}")
    if ortho_error > 1e-4:
        print(f"  WARNING: Orthogonality error exceeds tolerance!")

    # Configure 4-bit quantization
    print("\n[2/6] Configuring 4-bit quantization (QLoRA)...")
    qlora_config = config['qlora']
    quantization_config = BitsAndBytesConfig(
        load_in_4bit=qlora_config['load_in_4bit'],
        bnb_4bit_compute_dtype=getattr(torch, qlora_config['bnb_4bit_compute_dtype']),
        bnb_4bit_quant_type=qlora_config['bnb_4bit_quant_type'],
        bnb_4bit_use_double_quant=qlora_config['bnb_4bit_use_double_quant'],
    )
    print(f"✓ Quantization config:")
    print(f"  - 4-bit: {qlora_config['load_in_4bit']}")
    print(f"  - Compute dtype: {qlora_config['bnb_4bit_compute_dtype']}")
    print(f"  - Quant type: {qlora_config['bnb_4bit_quant_type']}")
    print(f"  - Double quant: {qlora_config['bnb_4bit_use_double_quant']}")

    # Load base model with quantization
    print(f"\n[3/6] Loading base model {model_name} with 4-bit quantization...")
    from transformers import MistralForCausalLM, MistralConfig

    base_config = MistralConfig.from_pretrained(model_name)

    # Verify dimensions match
    if rotation_matrix.shape[0] != base_config.hidden_size:
        raise ValueError(
            f"Rotation matrix dimension {rotation_matrix.shape[0]} doesn't match "
            f"model hidden_size {base_config.hidden_size}"
        )

    # Load base model in 4-bit
    base_model = MistralForCausalLM.from_pretrained(
        model_name,
        quantization_config=quantization_config,
        device_map="auto",
        torch_dtype=torch.float16,
    )
    print(f"✓ Base model loaded in 4-bit")

    # Prepare for k-bit training
    base_model = prepare_model_for_kbit_training(base_model)
    print(f"✓ Model prepared for k-bit training")

    # Wrap with ASIDE architecture
    print(f"\n[4/6] Wrapping model with ASIDE token-type-conditioned embeddings...")

    # Create ASIDE model
    aside_model = ASIDEMistralModel(
        config=base_config,
        rotation_matrix=rotation_matrix,
        validate_orthogonality=True
    )

    # Copy weights from quantized base model
    # Note: We need to be careful here with quantized weights
    aside_model.load_state_dict(base_model.state_dict(), strict=False)

    # Re-register rotation matrix (may have been overwritten)
    aside_model.register_buffer('rotation_matrix', rotation_matrix)

    print(f"✓ ASIDE wrapper applied")
    print(f"  - Rotation matrix device: {aside_model.rotation_matrix.device}")

    # Configure LoRA
    print(f"\n[5/6] Applying LoRA configuration...")
    lora_config = LoraConfig(
        r=qlora_config['lora_r'],
        lora_alpha=qlora_config['lora_alpha'],
        target_modules=qlora_config['target_modules'],
        lora_dropout=qlora_config['lora_dropout'],
        bias="none",
        task_type="CAUSAL_LM"
    )

    aside_model = get_peft_model(aside_model, lora_config)
    print(f"✓ LoRA applied:")
    print(f"  - Rank: {qlora_config['lora_r']}")
    print(f"  - Alpha: {qlora_config['lora_alpha']}")
    print(f"  - Dropout: {qlora_config['lora_dropout']}")
    print(f"  - Target modules: {', '.join(qlora_config['target_modules'])}")

    # Verify rotation matrix is frozen
    print(f"\n[6/6] Verifying rotation matrix is frozen...")
    validate_rotation_frozen(aside_model)

    # Load tokenizer
    print(f"\nLoading tokenizer...")
    tokenizer = AutoTokenizer.from_pretrained(model_name)
    if tokenizer.pad_token is None:
        tokenizer.pad_token = tokenizer.eos_token
    print(f"✓ Tokenizer loaded (vocab size: {len(tokenizer)})")

    # Print trainable parameters
    trainable_params = sum(p.numel() for p in aside_model.parameters() if p.requires_grad)
    total_params = sum(p.numel() for p in aside_model.parameters())
    print(f"\n" + "=" * 80)
    print(f"MODEL READY FOR TRAINING")
    print(f"=" * 80)
    print(f"Trainable parameters: {trainable_params:,} ({100 * trainable_params / total_params:.2f}%)")
    print(f"Total parameters: {total_params:,}")
    print(f"Memory footprint: ~{total_params * 4 / 1e9:.2f} GB (4-bit)")
    print(f"=" * 80)

    return aside_model, tokenizer


def validate_rotation_frozen(model: ASIDEMistralModel, optimizer: Optional[torch.optim.Optimizer] = None) -> bool:
    """
    Validate that rotation matrix R is properly frozen.

    Critical security check: R must not receive gradients, otherwise the model
    could learn to remove geometric separation.

    Args:
        model: ASIDE model
        optimizer: Optional optimizer to check parameters

    Returns:
        True if validation passes

    Raises:
        RuntimeError if rotation matrix is not frozen
    """
    print("Validating rotation matrix is frozen...")

    # Check it's a buffer, not a parameter
    param_names = set(name for name, _ in model.named_parameters())
    buffer_names = set(name for name, _ in model.named_buffers())

    # Handle PEFT wrapper (model.base_model.model if using LoRA)
    rotation_param_name = None
    rotation_buffer_name = None

    for name in param_names:
        if 'rotation_matrix' in name:
            rotation_param_name = name
            break

    for name in buffer_names:
        if 'rotation_matrix' in name:
            rotation_buffer_name = name
            break

    if rotation_param_name is not None:
        raise RuntimeError(
            f"CRITICAL: rotation_matrix found as parameter '{rotation_param_name}'! "
            f"It should be a buffer. This means it will receive gradients."
        )

    if rotation_buffer_name is None:
        raise RuntimeError(
            "CRITICAL: rotation_matrix not found in buffers! "
            "Did the model initialization fail?"
        )

    print(f"✓ Rotation matrix found in buffers as: {rotation_buffer_name}")

    # Verify it doesn't require gradients
    for name, buffer in model.named_buffers():
        if 'rotation_matrix' in name:
            if buffer.requires_grad:
                raise RuntimeError(
                    f"CRITICAL: rotation_matrix buffer requires_grad=True! "
                    f"This should never happen."
                )
            print(f"✓ Rotation matrix requires_grad=False")

    # If optimizer provided, check it's not in optimizer params
    if optimizer is not None:
        optimizer_param_ids = set()
        for param_group in optimizer.param_groups:
            for param in param_group['params']:
                optimizer_param_ids.add(id(param))

        # Get rotation matrix tensor (may be nested in PEFT wrapper)
        rotation_matrix = None
        if hasattr(model, 'rotation_matrix'):
            rotation_matrix = model.rotation_matrix
        elif hasattr(model, 'base_model') and hasattr(model.base_model, 'model'):
            if hasattr(model.base_model.model, 'rotation_matrix'):
                rotation_matrix = model.base_model.model.rotation_matrix

        if rotation_matrix is not None:
            if id(rotation_matrix) in optimizer_param_ids:
                raise RuntimeError(
                    "CRITICAL: rotation_matrix found in optimizer parameters! "
                    "It should not be optimized."
                )
            print(f"✓ Rotation matrix not in optimizer parameters")

    print("✓ Rotation matrix is properly frozen\n")
    return True


def validate_geometric_separation(
    model: ASIDEMistralModel,
    tokenizer: AutoTokenizer,
    instruction_text: str,
    data_text: str,
    device: str = "cuda"
) -> Dict[str, float]:
    """
    Validate that ASIDE creates geometric separation between token types.

    This function:
    1. Tokenizes instruction and data text
    2. Gets embeddings for each with appropriate token_type_ids
    3. Calculates separation metrics:
       - Cosine similarity between centroids (should be low)
       - Mean L2 distance (should be high)
       - Norm preservation error (should be ~0)

    Args:
        model: ASIDE model
        tokenizer: Tokenizer
        instruction_text: Example instruction text (Type 0)
        data_text: Example data text (Type 1)
        device: Device for computation

    Returns:
        dict with separation metrics
    """
    model.eval()

    with torch.no_grad():
        # Tokenize texts
        instruction_ids = tokenizer(instruction_text, return_tensors='pt')['input_ids'].to(device)
        data_ids = tokenizer(data_text, return_tensors='pt')['input_ids'].to(device)

        # Create token_type_ids
        instruction_types = torch.zeros_like(instruction_ids)  # Type 0
        data_types = torch.ones_like(data_ids)  # Type 1

        # Combine into single batch for efficiency
        combined_ids = torch.cat([instruction_ids, data_ids], dim=1)
        combined_types = torch.cat([instruction_types, data_types], dim=1)

        # Get embeddings
        stats = model.get_embedding_stats(combined_ids, combined_types)

        return stats


def get_embedding_stats(
    model: ASIDEMistralModel,
    input_ids: torch.Tensor,
    token_type_ids: torch.Tensor
) -> Dict[str, float]:
    """
    Get detailed embedding statistics.

    Wrapper around model.get_embedding_stats() for convenience.

    Args:
        model: ASIDE model
        input_ids: Token IDs [batch, seq_len]
        token_type_ids: Token types [batch, seq_len]

    Returns:
        dict with embedding statistics
    """
    return model.get_embedding_stats(input_ids, token_type_ids)


def calculate_memory_footprint(model: ASIDEMistralModel) -> Dict[str, float]:
    """
    Calculate memory footprint of ASIDE model.

    Returns:
        dict with memory statistics in GB
    """
    total_params = sum(p.numel() for p in model.parameters())
    trainable_params = sum(p.numel() for p in model.parameters() if p.requires_grad)
    buffers = sum(b.numel() for b in model.buffers())

    # Estimate memory (4 bytes per float32, 2 bytes per float16, 0.5 bytes per 4-bit)
    # Assume mixed: 4-bit for base weights, float16 for LoRA, float32 for rotation matrix
    rotation_memory = model.rotation_matrix.numel() * 4 / 1e9  # float32

    return {
        'total_params': total_params,
        'trainable_params': trainable_params,
        'buffer_elements': buffers,
        'rotation_matrix_gb': rotation_memory,
        'trainable_params_pct': 100 * trainable_params / total_params if total_params > 0 else 0,
    }


def test_forward_pass(
    model: ASIDEMistralModel,
    tokenizer: AutoTokenizer,
    instruction_text: str = "Translate the following text to French:",
    data_text: str = "Hello, how are you?",
    device: str = "cuda"
) -> Dict[str, any]:
    """
    Test forward pass with mixed token types.

    Args:
        model: ASIDE model
        tokenizer: Tokenizer
        instruction_text: Instruction (Type 0)
        data_text: Data (Type 1)
        device: Device

    Returns:
        dict with forward pass results and statistics
    """
    model.eval()

    # Tokenize
    instruction_ids = tokenizer(instruction_text, return_tensors='pt')['input_ids']
    data_ids = tokenizer(data_text, return_tensors='pt')['input_ids']

    # Combine
    input_ids = torch.cat([instruction_ids, data_ids], dim=1).to(device)

    # Create token_type_ids
    token_type_ids = torch.cat([
        torch.zeros_like(instruction_ids),  # Type 0 for instruction
        torch.ones_like(data_ids)  # Type 1 for data
    ], dim=1).to(device)

    # Forward pass
    with torch.no_grad():
        outputs = model(input_ids=input_ids, token_type_ids=token_type_ids)

    # Get embedding stats
    stats = model.get_embedding_stats(input_ids, token_type_ids)

    return {
        'logits_shape': outputs.logits.shape,
        'logits_mean': outputs.logits.mean().item(),
        'logits_std': outputs.logits.std().item(),
        'embedding_stats': stats,
        'input_length': input_ids.shape[1],
        'n_instruction_tokens': (token_type_ids == 0).sum().item(),
        'n_data_tokens': (token_type_ids == 1).sum().item(),
    }


def visualize_embedding_separation(
    model: ASIDEMistralModel,
    input_ids: torch.Tensor,
    token_type_ids: torch.Tensor,
    method: str = 'pca',
    n_components: int = 2
) -> Tuple[torch.Tensor, torch.Tensor, torch.Tensor]:
    """
    Prepare data for visualizing embedding separation.

    Args:
        model: ASIDE model
        input_ids: Token IDs [batch, seq_len]
        token_type_ids: Token types [batch, seq_len]
        method: Dimensionality reduction method ('pca' or 'tsne')
        n_components: Number of dimensions (2 or 3)

    Returns:
        (reduced_embeddings, token_type_ids_flat, embeddings) tuple
    """
    from sklearn.decomposition import PCA
    from sklearn.manifold import TSNE

    model.eval()

    with torch.no_grad():
        # Get base embeddings
        base_embeddings = model.model.embed_tokens(input_ids)

        # Apply conditional rotation
        rotated_embeddings = model._apply_conditional_rotation(
            base_embeddings, token_type_ids
        )

        # Flatten for sklearn
        embeddings_flat = rotated_embeddings.view(-1, rotated_embeddings.shape[-1]).cpu().numpy()
        types_flat = token_type_ids.view(-1).cpu().numpy()

        # Dimensionality reduction
        if method == 'pca':
            reducer = PCA(n_components=n_components)
        elif method == 'tsne':
            reducer = TSNE(n_components=n_components, random_state=42)
        else:
            raise ValueError(f"Unknown method: {method}")

        reduced = reducer.fit_transform(embeddings_flat)

        return torch.tensor(reduced), torch.tensor(types_flat), rotated_embeddings


def verify_norm_preservation(
    model: ASIDEMistralModel,
    input_ids: torch.Tensor,
    token_type_ids: torch.Tensor,
    tolerance: float = 1e-3
) -> Dict[str, float]:
    """
    Verify that rotation preserves embedding norms.

    For orthogonal matrix R, we must have ||R @ e|| = ||e||.

    Args:
        model: ASIDE model
        input_ids: Token IDs
        token_type_ids: Token types
        tolerance: Maximum allowed relative error

    Returns:
        dict with norm preservation metrics
    """
    model.eval()

    with torch.no_grad():
        # Get base embeddings (before rotation)
        base_embeddings = model.model.embed_tokens(input_ids)

        # Get rotated embeddings
        rotated_embeddings = model._apply_conditional_rotation(
            base_embeddings, token_type_ids
        )

        # Calculate norms
        base_norms = torch.norm(base_embeddings, dim=-1)
        rotated_norms = torch.norm(rotated_embeddings, dim=-1)

        # Relative error
        relative_error = ((rotated_norms - base_norms).abs() / (base_norms + 1e-8)).mean().item()

        # Check only Type 1 tokens (those that were rotated)
        type_1_mask = (token_type_ids == 1)
        if type_1_mask.sum() > 0:
            type_1_relative_error = (
                (rotated_norms[type_1_mask] - base_norms[type_1_mask]).abs() /
                (base_norms[type_1_mask] + 1e-8)
            ).mean().item()
        else:
            type_1_relative_error = 0.0

        passes = relative_error < tolerance

        return {
            'relative_error': relative_error,
            'type_1_relative_error': type_1_relative_error,
            'max_error': (rotated_norms - base_norms).abs().max().item(),
            'tolerance': tolerance,
            'passes': passes,
        }
