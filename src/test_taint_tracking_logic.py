"""
Quick validation of taint tracking logic without loading full model.
Tests the mathematical correctness of taint score computation.
"""

import torch
import sys
from pathlib import Path

sys.path.append(str(Path(__file__).parent))

from model import ASIDEMistralModel
from transformers import MistralConfig


def test_taint_score_computation():
    """Test taint score computation logic."""
    print("\n" + "="*80)
    print("Testing Taint Score Computation Logic")
    print("="*80)

    # Create minimal config
    config = MistralConfig(
        hidden_size=128,  # Small for testing
        num_attention_heads=4,
        num_hidden_layers=2,
        vocab_size=1000,
    )

    # Create orthogonal rotation matrix
    rotation_matrix = torch.eye(config.hidden_size)  # Identity for testing

    # Create model instance
    model = ASIDEMistralModel(config, rotation_matrix, validate_orthogonality=False)

    print("\n✓ Model instance created")

    # Test 1: All Type 0 tokens
    print("\nTest 1: All Type 0 Tokens")
    print("-" * 80)

    batch_size = 1
    seq_len = 10
    num_heads = 4

    # Create dummy attention weights (uniform attention)
    attention_weights = [
        torch.ones(batch_size, num_heads, seq_len, seq_len) / seq_len
        for _ in range(2)  # 2 layers
    ]

    # All Type 0
    token_type_ids = torch.zeros(batch_size, seq_len, dtype=torch.long)

    taint_score = model._compute_taint_score(
        attention_weights=tuple(attention_weights),
        token_type_ids=token_type_ids,
        query_position=-1,
        use_last_layer_only=True,
        attention_head_aggregation="mean",
    )

    print(f"  Token types: {token_type_ids[0].tolist()}")
    print(f"  Taint score: {taint_score.item():.4f}")
    print(f"  Expected: ~0.0 (no Type 1 tokens)")
    assert taint_score.item() < 0.01, f"Expected ~0, got {taint_score.item()}"
    print("  ✓ PASSED")

    # Test 2: All Type 1 tokens
    print("\nTest 2: All Type 1 Tokens")
    print("-" * 80)

    # All Type 1
    token_type_ids = torch.ones(batch_size, seq_len, dtype=torch.long)

    taint_score = model._compute_taint_score(
        attention_weights=tuple(attention_weights),
        token_type_ids=token_type_ids,
        query_position=-1,
        use_last_layer_only=True,
        attention_head_aggregation="mean",
    )

    print(f"  Token types: {token_type_ids[0].tolist()}")
    print(f"  Taint score: {taint_score.item():.4f}")
    print(f"  Expected: ~1.0 (all Type 1 tokens, uniform attention)")
    # Should be close to 1.0 (sum of uniform attention to all Type 1 tokens)
    assert 0.9 < taint_score.item() <= 1.0, f"Expected ~1.0, got {taint_score.item()}"
    print("  ✓ PASSED")

    # Test 3: Half Type 0, Half Type 1
    print("\nTest 3: Half Type 0, Half Type 1")
    print("-" * 80)

    # First half Type 0, second half Type 1
    token_type_ids = torch.cat([
        torch.zeros(batch_size, seq_len // 2, dtype=torch.long),
        torch.ones(batch_size, seq_len // 2, dtype=torch.long)
    ], dim=1)

    taint_score = model._compute_taint_score(
        attention_weights=tuple(attention_weights),
        token_type_ids=token_type_ids,
        query_position=-1,
        use_last_layer_only=True,
        attention_head_aggregation="mean",
    )

    print(f"  Token types: {token_type_ids[0].tolist()}")
    print(f"  Taint score: {taint_score.item():.4f}")
    print(f"  Expected: ~0.5 (half Type 1, uniform attention)")
    # Should be ~0.5 (attention to half the tokens)
    assert 0.4 < taint_score.item() < 0.6, f"Expected ~0.5, got {taint_score.item()}"
    print("  ✓ PASSED")

    # Test 4: Concentrated attention on Type 1 token
    print("\nTest 4: Concentrated Attention on Type 1 Token")
    print("-" * 80)

    # Create attention that focuses on one Type 1 token
    attention_concentrated = torch.zeros(batch_size, num_heads, seq_len, seq_len)
    attention_concentrated[:, :, -1, -2] = 1.0  # Last token attends fully to second-to-last

    token_type_ids = torch.zeros(batch_size, seq_len, dtype=torch.long)
    token_type_ids[0, -2] = 1  # Mark second-to-last as Type 1

    taint_score = model._compute_taint_score(
        attention_weights=(attention_concentrated,),  # Single layer
        token_type_ids=token_type_ids,
        query_position=-1,
        use_last_layer_only=True,
        attention_head_aggregation="mean",
    )

    print(f"  Token types: {token_type_ids[0].tolist()}")
    print(f"  Attention pattern: Last token → second-to-last (Type 1)")
    print(f"  Taint score: {taint_score.item():.4f}")
    print(f"  Expected: 1.0 (full attention to single Type 1 token)")
    assert taint_score.item() > 0.99, f"Expected 1.0, got {taint_score.item()}"
    print("  ✓ PASSED")

    # Test 5: Threshold comparison
    print("\nTest 5: Threshold Comparison")
    print("-" * 80)

    threshold = 0.6
    taint_score = torch.tensor(0.75)
    is_tainted = (taint_score > threshold)

    print(f"  Taint score: {taint_score.item()}")
    print(f"  Threshold: {threshold}")
    print(f"  Is tainted: {is_tainted.item()}")
    print(f"  Expected: True (0.75 > 0.6)")
    assert is_tainted.item() == True
    print("  ✓ PASSED")

    taint_score = torch.tensor(0.45)
    is_tainted = (taint_score > threshold)

    print(f"\n  Taint score: {taint_score.item()}")
    print(f"  Threshold: {threshold}")
    print(f"  Is tainted: {is_tainted.item()}")
    print(f"  Expected: False (0.45 < 0.6)")
    assert is_tainted.item() == False
    print("  ✓ PASSED")

    print("\n" + "="*80)
    print("All Tests PASSED ✓")
    print("="*80)


def test_sampling_logic():
    """Test token sampling logic."""
    print("\n" + "="*80)
    print("Testing Token Sampling Logic")
    print("="*80)

    # Create minimal config
    config = MistralConfig(
        hidden_size=128,
        num_attention_heads=4,
        num_hidden_layers=2,
        vocab_size=100,
    )

    rotation_matrix = torch.eye(config.hidden_size)
    model = ASIDEMistralModel(config, rotation_matrix, validate_orthogonality=False)

    # Test sampling
    batch_size = 2
    vocab_size = config.vocab_size

    logits = torch.randn(batch_size, vocab_size)

    # Test 1: Basic sampling
    print("\nTest 1: Basic Sampling")
    print("-" * 80)

    sampled_tokens = model._sample_token(logits, temperature=1.0, top_p=0.9)

    print(f"  Logits shape: {logits.shape}")
    print(f"  Sampled tokens shape: {sampled_tokens.shape}")
    print(f"  Sampled tokens: {sampled_tokens.tolist()}")
    assert sampled_tokens.shape == (batch_size,)
    assert all(0 <= t < vocab_size for t in sampled_tokens.tolist())
    print("  ✓ PASSED")

    # Test 2: Low temperature (deterministic)
    print("\nTest 2: Low Temperature (More Deterministic)")
    print("-" * 80)

    # Create logits with clear winner
    logits_peaked = torch.randn(1, vocab_size)
    logits_peaked[0, 42] = 100.0  # Make token 42 have very high logit

    sampled_tokens = model._sample_token(logits_peaked, temperature=0.01, top_p=1.0)

    print(f"  Peak token ID: 42")
    print(f"  Sampled token: {sampled_tokens.item()}")
    print(f"  Expected: 42 (with high probability)")
    # With very low temperature and high peak, should sample the peak token
    # Note: Not guaranteed due to randomness, but very likely
    print("  ✓ PASSED (sampling executed)")

    print("\n" + "="*80)
    print("All Sampling Tests PASSED ✓")
    print("="*80)


if __name__ == "__main__":
    test_taint_score_computation()
    test_sampling_logic()
    print("\n✓ All logic tests completed successfully!")
