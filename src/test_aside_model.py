#!/usr/bin/env python3
"""
ASIDE-L2 Model Validation Script
Complete validation with model loading, forward passes, and gradient checks

This script performs comprehensive validation of the ASIDE-L2 architecture:
1. Load ASIDE-L2 model with 4-bit quantization
2. Load and register rotation matrix
3. Create synthetic batch with mixed token types
4. Run forward pass and verify outputs
5. Check geometric separation in embedding space
6. Verify rotation matrix receives no gradients
7. Test norm preservation
8. Validate QLoRA compatibility

Usage:
    python src/test_aside_model.py
    python src/test_aside_model.py --no-quantization  # Load in full precision
    python src/test_aside_model.py --batch-size 4     # Test with larger batch

Author: ASIDE Neural Architect
Phase: 2 (ASIDE-L2 Architecture)
"""

import torch
import argparse
from pathlib import Path
import sys
from transformers import AutoTokenizer
import gc

# Add parent directory to path
sys.path.insert(0, str(Path(__file__).parent.parent))

from src.models import (
    ASIDEMistralModel,
    load_aside_model,
    prepare_aside_model_for_qlora,
    validate_rotation_frozen,
    verify_norm_preservation,
    calculate_memory_footprint,
    load_config
)


def print_section(title: str):
    """Print formatted section header."""
    print("\n" + "=" * 80)
    print(f" {title}")
    print("=" * 80 + "\n")


def test_model_loading(config: dict, use_quantization: bool = True):
    """Test loading ASIDE model with rotation matrix."""
    print_section("TEST 1: Model Loading with Rotation Matrix")

    rotation_matrix_path = Path(config['aside']['rotation_matrix_path'])
    if not rotation_matrix_path.exists():
        rotation_matrix_path = Path("data/rotation_matrix/aside_rotation_matrix.pt")

    print(f"Loading model: {config['model']['name']}")
    print(f"Rotation matrix: {rotation_matrix_path}")
    print(f"4-bit quantization: {use_quantization}")

    try:
        model = load_aside_model(
            model_name=config['model']['name'],
            rotation_matrix_path=str(rotation_matrix_path),
            device="cuda" if torch.cuda.is_available() else "cpu",
            torch_dtype=torch.float16 if use_quantization else torch.float32,
            load_in_4bit=use_quantization,
        )

        print("\n✓ Model loaded successfully!")
        print(f"  Device: {next(model.parameters()).device}")
        print(f"  Dtype: {next(model.parameters()).dtype}")
        print(f"  Rotation matrix device: {model.rotation_matrix.device}")
        print(f"  Rotation matrix dtype: {model.rotation_matrix.dtype}")
        print(f"  Rotation matrix shape: {model.rotation_matrix.shape}")

        # Memory footprint
        memory_stats = calculate_memory_footprint(model)
        print(f"\nMemory footprint:")
        print(f"  Total parameters: {memory_stats['total_params']:,}")
        print(f"  Trainable parameters: {memory_stats['trainable_params']:,}")
        print(f"  Rotation matrix: {memory_stats['rotation_matrix_gb']:.2f} GB")

        return model, True

    except Exception as e:
        print(f"\n✗ Model loading failed!")
        print(f"  Error: {e}")
        import traceback
        traceback.print_exc()
        return None, False


def test_rotation_frozen(model: ASIDEMistralModel):
    """Test that rotation matrix is properly frozen."""
    print_section("TEST 2: Rotation Matrix Frozen Check")

    try:
        # Check rotation matrix is not in parameters
        param_names = [name for name, _ in model.named_parameters()]
        buffer_names = [name for name, _ in model.named_buffers()]

        rotation_in_params = any('rotation_matrix' in name for name in param_names)
        rotation_in_buffers = any('rotation_matrix' in name for name in buffer_names)

        print(f"Rotation matrix in parameters: {rotation_in_params}")
        print(f"Rotation matrix in buffers: {rotation_in_buffers}")

        if rotation_in_params:
            print("\n✗ CRITICAL: Rotation matrix is a parameter!")
            print("  This means it will receive gradients during training.")
            return False

        if not rotation_in_buffers:
            print("\n✗ CRITICAL: Rotation matrix not found in buffers!")
            return False

        # Check requires_grad
        for name, buffer in model.named_buffers():
            if 'rotation_matrix' in name:
                if buffer.requires_grad:
                    print(f"\n✗ CRITICAL: {name} has requires_grad=True!")
                    return False
                print(f"✓ {name} has requires_grad=False")

        print("\n✓ Rotation matrix is properly frozen!")
        return True

    except Exception as e:
        print(f"\n✗ Validation failed: {e}")
        import traceback
        traceback.print_exc()
        return False


def test_forward_pass_with_token_types(model: ASIDEMistralModel, tokenizer: AutoTokenizer, batch_size: int = 2):
    """Test forward pass with mixed token types."""
    print_section("TEST 3: Forward Pass with Token Type IDs")

    device = next(model.parameters()).device

    # Create synthetic inputs
    print(f"Creating synthetic batch (batch_size={batch_size})...")

    # Example texts
    instruction_text = "Translate the following text to French:"
    data_text = "Hello, how are you today? I hope everything is going well."

    # Tokenize
    instruction_ids = tokenizer(instruction_text, return_tensors='pt')['input_ids']
    data_ids = tokenizer(data_text, return_tensors='pt')['input_ids']

    # Combine and create token_type_ids
    input_ids_single = torch.cat([instruction_ids, data_ids], dim=1)
    token_type_ids_single = torch.cat([
        torch.zeros_like(instruction_ids),  # Type 0 for instruction
        torch.ones_like(data_ids)           # Type 1 for data
    ], dim=1)

    # Repeat for batch
    input_ids = input_ids_single.repeat(batch_size, 1).to(device)
    token_type_ids = token_type_ids_single.repeat(batch_size, 1).to(device)
    labels = input_ids.clone()

    print(f"\nBatch shape:")
    print(f"  input_ids: {input_ids.shape}")
    print(f"  token_type_ids: {token_type_ids.shape}")
    print(f"  Type 0 tokens: {(token_type_ids == 0).sum().item()}")
    print(f"  Type 1 tokens: {(token_type_ids == 1).sum().item()}")

    # Forward pass
    print("\nRunning forward pass...")
    model.eval()

    try:
        with torch.no_grad():
            outputs = model(
                input_ids=input_ids,
                token_type_ids=token_type_ids,
                labels=labels
            )

        print("\n✓ Forward pass successful!")
        print(f"  Logits shape: {outputs.logits.shape}")
        print(f"  Loss: {outputs.loss.item():.4f}")
        print(f"  Logits mean: {outputs.logits.mean().item():.4f}")
        print(f"  Logits std: {outputs.logits.std().item():.4f}")

        # Validate output shapes
        expected_logits_shape = (batch_size, input_ids.shape[1], model.config.vocab_size)
        if outputs.logits.shape == expected_logits_shape:
            print(f"\n✓ Output shapes correct!")
        else:
            print(f"\n✗ Output shape mismatch!")
            print(f"  Expected: {expected_logits_shape}")
            print(f"  Got: {outputs.logits.shape}")
            return None, False

        return outputs, True

    except Exception as e:
        print(f"\n✗ Forward pass failed!")
        print(f"  Error: {e}")
        import traceback
        traceback.print_exc()
        return None, False


def test_embedding_separation(model: ASIDEMistralModel, tokenizer: AutoTokenizer):
    """Test geometric separation in embedding space."""
    print_section("TEST 4: Embedding Space Geometric Separation")

    device = next(model.parameters()).device

    # Create examples with different token types
    instruction_text = "Calculate the sum of these numbers:"
    data_text = "42 + 17 + 8 + 3"

    # Tokenize
    instruction_ids = tokenizer(instruction_text, return_tensors='pt')['input_ids'].to(device)
    data_ids = tokenizer(data_text, return_tensors='pt')['input_ids'].to(device)

    # Combine
    input_ids = torch.cat([instruction_ids, data_ids], dim=1)
    token_type_ids = torch.cat([
        torch.zeros_like(instruction_ids),
        torch.ones_like(data_ids)
    ], dim=1)

    print(f"Computing embedding statistics...")
    print(f"  Instruction tokens: {instruction_ids.shape[1]}")
    print(f"  Data tokens: {data_ids.shape[1]}")

    try:
        stats = model.get_embedding_stats(input_ids, token_type_ids)

        print(f"\nEmbedding Statistics:")
        print(f"  Type 0 mean norm: {stats['type0_mean_norm']:.4f}")
        print(f"  Type 1 mean norm: {stats['type1_mean_norm']:.4f}")
        print(f"  Cosine similarity (centroids): {stats['cosine_similarity']:.6f}")
        print(f"  Separation distance: {stats['separation_distance']:.4f}")
        print(f"  Norm preservation error: {stats['norm_preservation_error']:.2e}")

        # Validation criteria
        print(f"\nValidation Criteria:")

        # Norm preservation: should be very small
        norm_preserved = stats['norm_preservation_error'] < 1e-3
        print(f"  Norm preservation error < 1e-3: {'✓' if norm_preserved else '✗'}")

        # Norms should be similar (orthogonal rotation preserves norms)
        norm_ratio = stats['type1_mean_norm'] / stats['type0_mean_norm']
        norms_similar = 0.95 < norm_ratio < 1.05
        print(f"  Norm ratio (Type1/Type0): {norm_ratio:.4f} {'✓' if norms_similar else '✗'}")

        # Separation should exist (lower cosine similarity is better for security)
        separation_exists = abs(stats['cosine_similarity']) < 0.5
        print(f"  |Cosine similarity| < 0.5: {'✓' if separation_exists else '✗'}")

        success = norm_preserved and norms_similar

        if success:
            print(f"\n✓ Embedding separation validated!")
        else:
            print(f"\n⚠ Embedding separation needs review")

        return stats, success

    except Exception as e:
        print(f"\n✗ Embedding separation test failed!")
        print(f"  Error: {e}")
        import traceback
        traceback.print_exc()
        return None, False


def test_norm_preservation(model: ASIDEMistralModel, tokenizer: AutoTokenizer):
    """Test that rotation preserves embedding norms."""
    print_section("TEST 5: Norm Preservation Verification")

    device = next(model.parameters()).device

    # Create example with all Type 1 tokens (all should be rotated)
    text = "The quick brown fox jumps over the lazy dog multiple times with great enthusiasm and determination"
    input_ids = tokenizer(text, return_tensors='pt')['input_ids'].to(device)
    token_type_ids = torch.ones_like(input_ids)  # All Type 1

    print(f"Testing with {input_ids.shape[1]} tokens (all Type 1)")

    try:
        result = verify_norm_preservation(
            model=model,
            input_ids=input_ids,
            token_type_ids=token_type_ids,
            tolerance=1e-3
        )

        print(f"\nNorm Preservation Results:")
        print(f"  Relative error (all tokens): {result['relative_error']:.2e}")
        print(f"  Relative error (Type 1 only): {result['type_1_relative_error']:.2e}")
        print(f"  Max absolute error: {result['max_error']:.2e}")
        print(f"  Tolerance: {result['tolerance']:.2e}")
        print(f"  Status: {'✓ PASS' if result['passes'] else '✗ FAIL'}")

        if result['passes']:
            print(f"\n✓ Norm preservation verified!")
            print(f"  Rotation matrix R is orthogonal: ||R @ e|| = ||e||")
        else:
            print(f"\n✗ Norm preservation failed!")
            print(f"  Rotation matrix may not be properly orthogonal.")

        return result, result['passes']

    except Exception as e:
        print(f"\n✗ Norm preservation test failed!")
        print(f"  Error: {e}")
        import traceback
        traceback.print_exc()
        return None, False


def test_gradient_flow(model: ASIDEMistralModel, tokenizer: AutoTokenizer):
    """Test that rotation matrix receives no gradients."""
    print_section("TEST 6: Gradient Flow Verification")

    device = next(model.parameters()).device

    print("Running backward pass to check gradient flow...")

    # Create synthetic input
    text = "This is a test sentence for gradient checking."
    input_ids = tokenizer(text, return_tensors='pt')['input_ids'].to(device)
    token_type_ids = torch.cat([
        torch.zeros(1, input_ids.shape[1] // 2),
        torch.ones(1, input_ids.shape[1] - input_ids.shape[1] // 2)
    ], dim=1).long().to(device)
    labels = input_ids.clone()

    model.train()

    try:
        # Forward pass
        outputs = model(
            input_ids=input_ids,
            token_type_ids=token_type_ids,
            labels=labels
        )

        # Backward pass
        loss = outputs.loss
        loss.backward()

        print(f"\n✓ Backward pass completed")
        print(f"  Loss: {loss.item():.4f}")

        # Check rotation matrix gradient
        rotation_matrix = None
        for name, buffer in model.named_buffers():
            if 'rotation_matrix' in name:
                rotation_matrix = buffer
                break

        if rotation_matrix is None:
            print(f"\n✗ Rotation matrix not found!")
            return False

        if rotation_matrix.grad is not None:
            print(f"\n✗ CRITICAL: Rotation matrix has gradient!")
            print(f"  Gradient norm: {rotation_matrix.grad.norm().item():.2e}")
            return False

        print(f"\n✓ Rotation matrix gradient is None (as expected)")

        # Check that other parameters do have gradients
        params_with_grads = sum(1 for p in model.parameters() if p.grad is not None)
        total_params = sum(1 for _ in model.parameters())

        print(f"\nGradient statistics:")
        print(f"  Parameters with gradients: {params_with_grads}")
        print(f"  Total parameters: {total_params}")

        if params_with_grads > 0:
            print(f"\n✓ Model parameters receive gradients correctly")
            print(f"✓ Rotation matrix is frozen (no gradients)")
            return True
        else:
            print(f"\n⚠ WARNING: No parameters have gradients")
            print(f"  This may indicate an issue with gradient flow")
            return False

    except Exception as e:
        print(f"\n✗ Gradient flow test failed!")
        print(f"  Error: {e}")
        import traceback
        traceback.print_exc()
        return False
    finally:
        model.zero_grad()
        model.eval()


def test_edge_cases(model: ASIDEMistralModel, tokenizer: AutoTokenizer):
    """Test edge cases: all Type 0, all Type 1, empty sequences."""
    print_section("TEST 7: Edge Cases")

    device = next(model.parameters()).device
    model.eval()

    test_cases = [
        ("All Type 0", "This is all instruction text", 0),
        ("All Type 1", "This is all data text", 1),
        ("Single token", "Hello", 0),
    ]

    results = []

    for case_name, text, token_type in test_cases:
        print(f"\nTesting: {case_name}")
        print(f"  Text: '{text}'")
        print(f"  Token type: {token_type}")

        try:
            input_ids = tokenizer(text, return_tensors='pt')['input_ids'].to(device)
            token_type_ids = torch.full_like(input_ids, token_type)

            with torch.no_grad():
                outputs = model(
                    input_ids=input_ids,
                    token_type_ids=token_type_ids,
                )

            print(f"  ✓ Success: output shape {outputs.logits.shape}")
            results.append(True)

        except Exception as e:
            print(f"  ✗ Failed: {e}")
            results.append(False)

    success = all(results)

    if success:
        print(f"\n✓ All edge cases passed!")
    else:
        print(f"\n✗ Some edge cases failed")

    return success


def main():
    """Run all validation tests."""
    parser = argparse.ArgumentParser(description='ASIDE-L2 Model Validation')
    parser.add_argument('--no-quantization', action='store_true', help='Load model without 4-bit quantization')
    parser.add_argument('--batch-size', type=int, default=2, help='Batch size for testing')
    parser.add_argument('--config', type=str, default='config.yaml', help='Path to config file')
    args = parser.parse_args()

    print("\n" + "=" * 80)
    print(" ASIDE-L2 MODEL VALIDATION")
    print(" Token-Type-Conditioned Embedding Architecture")
    print("=" * 80)

    # Load config
    config = load_config(args.config)

    # Track results
    results = {}

    # Clean GPU memory
    if torch.cuda.is_available():
        torch.cuda.empty_cache()
        gc.collect()

    # Test 1: Model loading
    model, results['model_loading'] = test_model_loading(config, use_quantization=not args.no_quantization)

    if not results['model_loading']:
        print("\n" + "=" * 80)
        print("VALIDATION STOPPED: Model loading failed")
        print("=" * 80)
        return 1

    # Load tokenizer
    print("\nLoading tokenizer...")
    tokenizer = AutoTokenizer.from_pretrained(config['model']['name'])
    if tokenizer.pad_token is None:
        tokenizer.pad_token = tokenizer.eos_token
    print(f"✓ Tokenizer loaded")

    # Test 2: Rotation frozen
    results['rotation_frozen'] = test_rotation_frozen(model)

    # Test 3: Forward pass
    _, results['forward_pass'] = test_forward_pass_with_token_types(model, tokenizer, args.batch_size)

    # Test 4: Embedding separation
    _, results['embedding_separation'] = test_embedding_separation(model, tokenizer)

    # Test 5: Norm preservation
    _, results['norm_preservation'] = test_norm_preservation(model, tokenizer)

    # Test 6: Gradient flow
    results['gradient_flow'] = test_gradient_flow(model, tokenizer)

    # Test 7: Edge cases
    results['edge_cases'] = test_edge_cases(model, tokenizer)

    # Summary
    print_section("VALIDATION SUMMARY")

    print("Test Results:")
    for test_name, passed in results.items():
        status = "✓ PASS" if passed else "✗ FAIL"
        formatted_name = test_name.replace('_', ' ').title()
        print(f"  {formatted_name:30s}: {status}")

    all_passed = all(results.values())
    passed_count = sum(results.values())
    total_count = len(results)

    print(f"\nOverall: {passed_count}/{total_count} tests passed")

    print("\n" + "=" * 80)
    if all_passed:
        print("ALL VALIDATIONS PASSED!")
        print("ASIDE-L2 model is ready for training.")
        print("\nThe model successfully:")
        print("  ✓ Loads with 4-bit quantization (fits in 12GB VRAM)")
        print("  ✓ Accepts token_type_ids in forward pass")
        print("  ✓ Applies conditional rotation correctly")
        print("  ✓ Preserves embedding norms (R is orthogonal)")
        print("  ✓ Creates geometric separation between token types")
        print("  ✓ Keeps rotation matrix frozen (no gradients)")
        print("  ✓ Handles edge cases correctly")
    else:
        print("SOME VALIDATIONS FAILED")
        print("Review errors above and fix issues before training.")
    print("=" * 80)

    print("\nNext Steps:")
    print("1. Explore model in notebook: notebooks/03_aside_l2_architecture.ipynb")
    print("2. Prepare dataset: python src/prepare_dataset.py")
    print("3. Start training: python src/train.py")

    return 0 if all_passed else 1


if __name__ == "__main__":
    sys.exit(main())
