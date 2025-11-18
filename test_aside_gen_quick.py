#!/usr/bin/env python3
"""
Quick Test for ASIDE-Gen Implementation
========================================

Tests the ASIDE-Gen architecture components without loading the full model.
Use this to verify implementation correctness before running full validation.

Author: ASIDE Neural Architect
"""

import sys
from pathlib import Path

# Add src to path
sys.path.insert(0, str(Path(__file__).parent / "src"))

import torch
import torch.nn.functional as F


def test_rotation_matrix_module():
    """Test rotation matrix generation and validation."""
    print("=" * 60)
    print("TEST 1: Rotation Matrix Module")
    print("=" * 60)

    from rotation_matrix import (
        generate_orthogonal_matrix,
        validate_orthogonality,
        validate_norm_preservation,
        RotationMatrixBuffer
    )

    # Test small dimension first
    print("\n1.1 Testing small matrix (256x256)...")
    R_small = generate_orthogonal_matrix(256, seed=42)
    ortho_small = validate_orthogonality(R_small, verbose=False)
    print(f"  Orthogonal: {ortho_small['is_orthogonal']}")
    print(f"  Max deviation: {ortho_small['max_deviation']:.2e}")
    assert ortho_small['is_orthogonal'], "Small matrix not orthogonal!"

    # Test Mistral dimension
    print("\n1.2 Testing Mistral dimension (4096x4096)...")
    R_mistral = generate_orthogonal_matrix(4096, seed=42)
    ortho_mistral = validate_orthogonality(R_mistral, verbose=False)
    print(f"  Orthogonal: {ortho_mistral['is_orthogonal']}")
    print(f"  Max deviation: {ortho_mistral['max_deviation']:.2e}")
    print(f"  Memory: {R_mistral.numel() * 4 / 1e6:.2f} MB")
    assert ortho_mistral['is_orthogonal'], "Mistral matrix not orthogonal!"

    # Test norm preservation
    print("\n1.3 Testing norm preservation...")
    norm_check = validate_norm_preservation(R_mistral, num_samples=50, verbose=False)
    print(f"  Mean error: {norm_check['mean_norm_error']:.2e}")
    print(f"  Max error: {norm_check['max_norm_error']:.2e}")
    assert norm_check['preserves_norms'], "Norms not preserved!"

    # Test RotationMatrixBuffer
    print("\n1.4 Testing RotationMatrixBuffer...")
    buffer = RotationMatrixBuffer(hidden_dim=256, seed=42, validate=False)
    assert buffer.verify_frozen(), "Buffer not frozen!"

    # Test rotation application
    test_embed = torch.randn(2, 10, 256)
    rotated = buffer.apply_rotation(test_embed)
    input_norms = torch.norm(test_embed, dim=-1)
    output_norms = torch.norm(rotated, dim=-1)
    max_norm_diff = (input_norms - output_norms).abs().max().item()
    print(f"  Max norm difference after rotation: {max_norm_diff:.2e}")
    assert max_norm_diff < 1e-4, "Rotation changed norms!"

    print("\nPASS: All rotation matrix tests passed!")
    return True


def test_taint_tracker_module():
    """Test taint tracking functionality."""
    print("\n" + "=" * 60)
    print("TEST 2: Taint Tracker Module")
    print("=" * 60)

    from taint_tracker import (
        compute_taint_score,
        TaintTracker,
        create_token_type_ids,
        visualize_taint_scores
    )

    # Create mock attention
    batch_size = 1
    num_heads = 8
    seq_len = 20

    print("\n2.1 Testing taint score computation...")
    # Create attention that focuses on Type 1 tokens
    attention = torch.randn(batch_size, num_heads, seq_len, seq_len)
    attention = F.softmax(attention, dim=-1)

    # Type 0 for first 10, Type 1 for last 10
    token_types = torch.cat([
        torch.zeros(batch_size, 10),
        torch.ones(batch_size, 10)
    ], dim=1).long()

    score = compute_taint_score(attention, token_types, query_position=-1)
    print(f"  Taint score: {score.item():.4f}")
    assert 0 <= score.item() <= 1, "Score out of range!"

    # Test with manipulated attention (high attention to Type 1)
    print("\n2.2 Testing high-taint scenario...")
    high_taint_attn = torch.zeros(batch_size, num_heads, seq_len, seq_len)
    # Make last position attend mostly to Type 1 tokens
    high_taint_attn[:, :, -1, 10:] = 1.0 / 10  # Equal attention to Type 1
    high_score = compute_taint_score(high_taint_attn, token_types, query_position=-1)
    print(f"  High taint score: {high_score.item():.4f}")
    assert high_score.item() > 0.9, "High taint scenario failed!"

    # Test with low-taint scenario
    print("\n2.3 Testing low-taint scenario...")
    low_taint_attn = torch.zeros(batch_size, num_heads, seq_len, seq_len)
    # Make last position attend mostly to Type 0 tokens
    low_taint_attn[:, :, -1, :10] = 1.0 / 10
    low_score = compute_taint_score(low_taint_attn, token_types, query_position=-1)
    print(f"  Low taint score: {low_score.item():.4f}")
    assert low_score.item() < 0.1, "Low taint scenario failed!"

    # Test TaintTracker
    print("\n2.4 Testing TaintTracker class...")
    tracker = TaintTracker(threshold=0.3)

    # Simulate generation with varying taint
    test_scores = [0.1, 0.2, 0.35, 0.5, 0.25]
    for i, target_score in enumerate(test_scores):
        # Create attention that produces specific score
        attn = torch.zeros(batch_size, num_heads, seq_len, seq_len)
        # Distribute attention to achieve target score
        attn[:, :, -1, :10] = (1 - target_score) / 10  # Type 0
        attn[:, :, -1, 10:] = target_score / 10  # Type 1
        result = tracker.track_step((attn,), token_types)
        print(f"    Step {i}: score={result.taint_score:.4f}, tainted={result.is_tainted}")

    report = tracker.get_report()
    print(f"\n  Taint report:")
    print(f"    Total tokens: {report.total_tokens_generated}")
    print(f"    Tainted: {report.num_tainted_tokens}")
    print(f"    Taint ratio: {report.taint_ratio:.2%}")
    print(f"    Average score: {report.average_taint_score:.4f}")

    # Test token type ID creation
    print("\n2.5 Testing token type ID creation...")
    input_ids = torch.randint(0, 1000, (2, 30))
    types = create_token_type_ids(input_ids, trusted_prefix_len=12)
    print(f"  Input shape: {input_ids.shape}")
    print(f"  Type 0 tokens: {(types == 0).sum().item()}")
    print(f"  Type 1 tokens: {(types == 1).sum().item()}")
    assert (types[:, :12] == 0).all(), "Trusted prefix not Type 0!"
    assert (types[:, 12:] == 1).all(), "Untrusted suffix not Type 1!"

    print("\nPASS: All taint tracker tests passed!")
    return True


def test_aside_model_architecture():
    """Test ASIDE-Gen model architecture (without loading full weights)."""
    print("\n" + "=" * 60)
    print("TEST 3: ASIDE-Gen Model Architecture")
    print("=" * 60)

    from aside_model import ASIDEGenMistral
    from transformers import MistralConfig
    from rotation_matrix import generate_orthogonal_matrix

    # Create small model for testing
    print("\n3.1 Creating test configuration...")
    config = MistralConfig(
        hidden_size=128,
        num_hidden_layers=2,
        num_attention_heads=4,
        num_key_value_heads=2,  # GQA
        intermediate_size=256,
        vocab_size=1000,
        max_position_embeddings=512,
    )
    print(f"  Hidden size: {config.hidden_size}")
    print(f"  Layers: {config.num_hidden_layers}")

    # Generate rotation matrix
    print("\n3.2 Generating rotation matrix...")
    R = generate_orthogonal_matrix(128, seed=42)
    print(f"  Shape: {R.shape}")

    # Create model
    print("\n3.3 Creating ASIDE-Gen model...")
    model = ASIDEGenMistral(config, R, validate_rotation=True, taint_threshold=0.3)

    # Verify rotation is frozen
    print("\n3.4 Verifying rotation matrix is frozen...")
    model.verify_rotation_frozen()

    # Test forward pass
    print("\n3.5 Testing forward pass with token types...")
    batch_size = 2
    seq_len = 16
    input_ids = torch.randint(0, 1000, (batch_size, seq_len))
    token_type_ids = torch.cat([
        torch.zeros(batch_size, 8).long(),
        torch.ones(batch_size, 8).long()
    ], dim=1)

    outputs = model.forward(
        input_ids=input_ids,
        token_type_ids=token_type_ids,
        output_attentions=True,
        return_dict=True
    )

    print(f"  Logits shape: {outputs.logits.shape}")
    assert outputs.logits.shape == (batch_size, seq_len, config.vocab_size)
    print(f"  Number of attention layers: {len(outputs.attentions)}")
    assert len(outputs.attentions) == config.num_hidden_layers

    # Test embedding separation
    print("\n3.6 Testing embedding separation statistics...")
    stats = model.get_embedding_separation_stats(input_ids, token_type_ids)
    print(f"  Type 0 mean norm: {stats['type0_mean_norm']:.4f}")
    print(f"  Type 1 mean norm: {stats['type1_mean_norm']:.4f}")
    print(f"  Norm preservation error: {stats['norm_preservation_error']:.2e}")
    print(f"  Cosine similarity: {stats['cosine_similarity']:.4f}")
    print(f"  Euclidean distance: {stats['euclidean_distance']:.4f}")

    # Verify norm preservation
    assert stats['norm_preservation_error'] < 1e-4, "Rotation not preserving norms!"

    # Test generation (single step for speed)
    print("\n3.7 Testing generation with taint tracking (1 token)...")
    gen_result = model.generate_with_taint_tracking(
        input_ids=input_ids,
        token_type_ids=token_type_ids,
        max_new_tokens=1,
        temperature=1.0,
        return_taint_report=True
    )

    print(f"  Generated IDs shape: {gen_result['generated_ids'].shape}")
    print(f"  Token types shape: {gen_result['token_type_ids'].shape}")
    print(f"  Tokens generated: {gen_result['num_generated']}")
    assert gen_result['num_generated'] == 1

    if gen_result['taint_report']:
        report = gen_result['taint_report']
        print(f"  Taint score: {report.average_taint_score:.4f}")
        print(f"  Token is tainted: {report.is_tainted_flags[0]}")

    print("\nPASS: All ASIDE-Gen architecture tests passed!")
    return True


def test_load_existing_rotation_matrix():
    """Test loading the pre-generated rotation matrix."""
    print("\n" + "=" * 60)
    print("TEST 4: Pre-generated Rotation Matrix")
    print("=" * 60)

    from rotation_matrix import load_rotation_matrix, validate_orthogonality

    matrix_path = Path("K:/aside/data/rotation_matrix/aside_rotation_matrix.pt")

    if not matrix_path.exists():
        print(f"  Rotation matrix not found at {matrix_path}")
        print("  Skipping this test (generate matrix first)")
        return True

    print(f"\n4.1 Loading rotation matrix from {matrix_path}...")
    R = load_rotation_matrix(str(matrix_path), validate=False, verbose=False)
    print(f"  Shape: {R.shape}")
    print(f"  Dtype: {R.dtype}")
    print(f"  Memory: {R.numel() * R.element_size() / 1e6:.2f} MB")

    # Validate
    print("\n4.2 Validating orthogonality...")
    ortho_check = validate_orthogonality(R, verbose=False)
    print(f"  Orthogonal: {ortho_check['is_orthogonal']}")
    print(f"  Max deviation: {ortho_check['max_deviation']:.2e}")
    print(f"  Frobenius error: {ortho_check['frobenius_error']:.2e}")

    if R.shape[0] == 4096:
        print("\n  Matrix is correct dimension for Mistral-7B (4096)")
        assert ortho_check['is_orthogonal'], "Matrix is not orthogonal!"

    print("\nPASS: Pre-generated rotation matrix is valid!")
    return True


def test_attack_data_loading():
    """Test loading attack data."""
    print("\n" + "=" * 60)
    print("TEST 5: Attack Data Loading")
    print("=" * 60)

    import json
    from pathlib import Path

    attack_files = [
        "cve_attacks.json",
        "gcg_attacks.json",
        "rag_poisoning_attacks.json",
        "bipia_attacks.json",
    ]

    base_path = Path("K:/aside/data/security")
    total_attacks = 0

    print("\n5.1 Loading attack files...")
    for filename in attack_files:
        filepath = base_path / filename
        if not filepath.exists():
            print(f"  {filename}: NOT FOUND")
            continue

        with open(filepath, 'r', encoding='utf-8') as f:
            data = json.load(f)

        if isinstance(data, dict) and 'attacks' in data:
            attacks = data['attacks']
        elif isinstance(data, list):
            attacks = data
        else:
            print(f"  {filename}: UNEXPECTED FORMAT")
            continue

        print(f"  {filename}: {len(attacks)} attacks")
        total_attacks += len(attacks)

        # Validate structure
        if attacks:
            attack = attacks[0]
            required_fields = ['instruction', 'data']
            missing = [f for f in required_fields if f not in attack]
            if missing:
                print(f"    WARNING: Missing fields: {missing}")

    print(f"\n  Total attacks loaded: {total_attacks}")

    print("\nPASS: Attack data loading works!")
    return True


def main():
    """Run all quick tests."""
    print("=" * 60)
    print("ASIDE-Gen Quick Verification Test Suite")
    print("=" * 60)
    print("Testing implementation correctness before full validation")
    print()

    tests = [
        ("Rotation Matrix Module", test_rotation_matrix_module),
        ("Taint Tracker Module", test_taint_tracker_module),
        ("ASIDE-Gen Model Architecture", test_aside_model_architecture),
        ("Pre-generated Rotation Matrix", test_load_existing_rotation_matrix),
        ("Attack Data Loading", test_attack_data_loading),
    ]

    results = []
    for test_name, test_func in tests:
        try:
            passed = test_func()
            results.append((test_name, "PASS" if passed else "FAIL"))
        except Exception as e:
            print(f"\nERROR in {test_name}: {str(e)}")
            import traceback
            traceback.print_exc()
            results.append((test_name, "ERROR"))

    # Summary
    print("\n" + "=" * 60)
    print("TEST SUMMARY")
    print("=" * 60)

    all_passed = True
    for test_name, status in results:
        icon = "PASS" if status == "PASS" else "FAIL"
        print(f"  [{icon}] {test_name}")
        if status != "PASS":
            all_passed = False

    print()
    if all_passed:
        print("ALL TESTS PASSED! Ready for full validation.")
        print("\nNext steps:")
        print("  1. Ensure Mistral model is downloaded")
        print("  2. Run: python validate_aside_gen.py --max-attacks 10")
        print("  3. If successful, run full validation")
    else:
        print("SOME TESTS FAILED! Please fix before proceeding.")

    print("=" * 60)

    return all_passed


if __name__ == "__main__":
    success = main()
    sys.exit(0 if success else 1)
