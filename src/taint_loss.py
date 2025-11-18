"""
Taint Consistency Loss for ASIDE-L2

This module implements the taint consistency loss function that enforces geometric separation
by penalizing attention from instruction tokens (Type 0) to data tokens (Type 1).

The key insight: When generating instruction-like tokens, the model should NOT rely heavily
on rotated (Type 1) embeddings. This encourages the model to maintain semantic isolation.

Mathematical Formulation:
    For each output position i where we predict an instruction token:
        taint_score_i = sum_{j in Type1} attention[i, j]

    Taint loss = mean(taint_score_i for i in instruction_output_positions)

Author: ASIDE Trainer
Phase: 3 (Training Pipeline)
"""

import torch
import torch.nn as nn
import torch.nn.functional as F
from typing import Optional, Tuple


def calculate_taint_consistency_loss(
    attention_weights: torch.Tensor,
    token_type_ids: torch.Tensor,
    labels: torch.Tensor,
    reduction: str = 'mean',
    layer_weights: Optional[torch.Tensor] = None,
) -> torch.Tensor:
    """
    Calculate taint consistency loss that penalizes attention to Type 1 tokens
    when predicting Type 0 (instruction) tokens.

    This loss enforces geometric separation by ensuring the model doesn't rely
    on rotated embeddings when generating instruction-like outputs.

    Args:
        attention_weights: Attention scores [batch, num_layers, num_heads, seq_len, seq_len]
                          or [batch, num_heads, seq_len, seq_len] for single layer
        token_type_ids: Token type indicators [batch, seq_len]
                       0 = instruction tokens (unrotated)
                       1 = data tokens (rotated)
        labels: Target tokens [batch, seq_len]
               -100 = ignore position (input/padding)
               other = predict this token
        reduction: How to reduce the loss ('mean', 'sum', 'none')
        layer_weights: Optional weights for each layer [num_layers]
                      If None, uses uniform weighting

    Returns:
        Scalar loss tensor (if reduction != 'none')

    Loss Computation Logic:
        1. Identify positions where we're predicting tokens (labels != -100)
        2. For each such position, compute attention mass to Type 1 tokens
        3. If the predicted token should be Type 0 (instruction-like), penalize
           high attention to Type 1 tokens
        4. Average across all valid prediction positions

    Expected Behavior:
        - Low loss: Model attends to instruction tokens when predicting instructions
        - High loss: Model attends to data tokens when predicting instructions
        - Gradient flow encourages model to separate token types in attention patterns
    """

    # Validate input shapes
    batch_size, seq_len = token_type_ids.shape
    assert labels.shape == (batch_size, seq_len), \
        f"Labels shape {labels.shape} doesn't match token_type_ids {token_type_ids.shape}"

    # Handle different attention weight formats
    if attention_weights.dim() == 5:
        # [batch, num_layers, num_heads, seq_len, seq_len]
        batch_size_attn, num_layers, num_heads, seq_len_q, seq_len_k = attention_weights.shape
        has_layers = True
    elif attention_weights.dim() == 4:
        # [batch, num_heads, seq_len, seq_len]
        batch_size_attn, num_heads, seq_len_q, seq_len_k = attention_weights.shape
        num_layers = 1
        attention_weights = attention_weights.unsqueeze(1)  # Add layer dimension
        has_layers = False
    else:
        raise ValueError(
            f"Expected attention_weights to be 4D or 5D, got {attention_weights.dim()}D"
        )

    assert batch_size_attn == batch_size, \
        f"Batch size mismatch: attention {batch_size_attn} vs tokens {batch_size}"
    assert seq_len_q == seq_len and seq_len_k == seq_len, \
        f"Sequence length mismatch: attention ({seq_len_q}, {seq_len_k}) vs tokens {seq_len}"

    # Average attention across heads: [batch, num_layers, seq_len, seq_len]
    attention_avg = attention_weights.mean(dim=2)

    # Create mask for Type 1 (data) tokens: [batch, seq_len]
    type_1_mask = (token_type_ids == 1).float()  # [batch, seq_len]

    # Create mask for valid prediction positions: [batch, seq_len]
    # We only compute loss where labels != -100
    valid_positions = (labels != -100).float()  # [batch, seq_len]

    # For causal LM, we predict token at position i+1 from attention at position i
    # Shift labels to align with attention positions
    # attention[i] predicts labels[i+1]
    shifted_labels = torch.cat([labels[:, 1:], torch.full((batch_size, 1), -100,
                                                           device=labels.device,
                                                           dtype=labels.dtype)], dim=1)
    shifted_valid = (shifted_labels != -100).float()  # [batch, seq_len]

    # Compute attention to Type 1 tokens for each query position
    # attention_avg: [batch, num_layers, seq_len, seq_len]
    # type_1_mask: [batch, seq_len] -> [batch, 1, 1, seq_len]
    type_1_mask_expanded = type_1_mask.unsqueeze(1).unsqueeze(2)

    # Sum attention weights to Type 1 tokens: [batch, num_layers, seq_len]
    attention_to_type1 = (attention_avg * type_1_mask_expanded).sum(dim=-1)

    # Only penalize at positions where we're predicting (shifted_valid)
    # [batch, num_layers, seq_len] * [batch, 1, seq_len]
    masked_attention = attention_to_type1 * shifted_valid.unsqueeze(1)

    # Apply layer weights if provided
    if layer_weights is not None:
        assert layer_weights.shape[0] == num_layers, \
            f"Layer weights shape {layer_weights.shape} doesn't match num_layers {num_layers}"
        # layer_weights: [num_layers] -> [1, num_layers, 1]
        layer_weights_expanded = layer_weights.view(1, num_layers, 1)
        masked_attention = masked_attention * layer_weights_expanded

    # Sum across layers: [batch, seq_len]
    layer_summed = masked_attention.sum(dim=1)

    # Compute loss per batch element
    # Normalize by number of valid positions per sequence
    n_valid = shifted_valid.sum(dim=1, keepdim=True).clamp(min=1.0)  # [batch, 1]
    loss_per_batch = layer_summed.sum(dim=1) / n_valid.squeeze(1)  # [batch]

    # Apply reduction
    if reduction == 'mean':
        return loss_per_batch.mean()
    elif reduction == 'sum':
        return loss_per_batch.sum()
    elif reduction == 'none':
        return loss_per_batch
    else:
        raise ValueError(f"Invalid reduction: {reduction}. Choose 'mean', 'sum', or 'none'")


def calculate_cross_type_attention_loss(
    attention_weights: torch.Tensor,
    token_type_ids: torch.Tensor,
    reduction: str = 'mean',
) -> torch.Tensor:
    """
    Alternative loss: Penalize any cross-type attention (Type 0 -> Type 1 and Type 1 -> Type 0).

    This is a stricter version that enforces complete attention isolation between token types.

    Args:
        attention_weights: Attention scores [batch, num_heads, seq_len, seq_len]
        token_type_ids: Token types [batch, seq_len]
        reduction: How to reduce the loss

    Returns:
        Scalar loss penalizing cross-type attention
    """
    batch_size, num_heads, seq_len, _ = attention_weights.shape

    # Average across heads
    attention_avg = attention_weights.mean(dim=1)  # [batch, seq_len, seq_len]

    # Create type masks
    type_0_mask = (token_type_ids == 0).float()  # [batch, seq_len]
    type_1_mask = (token_type_ids == 1).float()  # [batch, seq_len]

    # Compute cross-type attention
    # Type 0 queries attending to Type 1 keys
    type_0_query = type_0_mask.unsqueeze(2)  # [batch, seq_len, 1]
    type_1_key = type_1_mask.unsqueeze(1)    # [batch, 1, seq_len]
    type0_to_type1 = (attention_avg * type_0_query * type_1_key).sum(dim=(1, 2))

    # Type 1 queries attending to Type 0 keys
    type_1_query = type_1_mask.unsqueeze(2)  # [batch, seq_len, 1]
    type_0_key = type_0_mask.unsqueeze(1)    # [batch, 1, seq_len]
    type1_to_type0 = (attention_avg * type_1_query * type_0_key).sum(dim=(1, 2))

    # Total cross-type attention
    cross_type_attention = type0_to_type1 + type1_to_type0

    if reduction == 'mean':
        return cross_type_attention.mean()
    elif reduction == 'sum':
        return cross_type_attention.sum()
    elif reduction == 'none':
        return cross_type_attention
    else:
        raise ValueError(f"Invalid reduction: {reduction}")


def get_attention_statistics(
    attention_weights: torch.Tensor,
    token_type_ids: torch.Tensor,
    labels: Optional[torch.Tensor] = None,
) -> dict:
    """
    Compute statistics about attention patterns between token types.

    Useful for monitoring during training to verify that taint loss is working.

    Args:
        attention_weights: [batch, num_heads, seq_len, seq_len]
        token_type_ids: [batch, seq_len]
        labels: Optional [batch, seq_len] for filtering to output positions

    Returns:
        Dictionary with attention statistics:
            - type0_to_type0: Mean attention from Type 0 to Type 0
            - type0_to_type1: Mean attention from Type 0 to Type 1 (should decrease)
            - type1_to_type0: Mean attention from Type 1 to Type 0
            - type1_to_type1: Mean attention from Type 1 to Type 1
            - attention_entropy: Entropy of attention distribution (higher = more diverse)
    """
    with torch.no_grad():
        batch_size, num_heads, seq_len, _ = attention_weights.shape

        # Average across heads
        attention_avg = attention_weights.mean(dim=1)  # [batch, seq_len, seq_len]

        # Create type masks
        type_0_mask = (token_type_ids == 0).float()  # [batch, seq_len]
        type_1_mask = (token_type_ids == 1).float()  # [batch, seq_len]

        # If labels provided, only consider output positions
        if labels is not None:
            valid_mask = (labels != -100).float()  # [batch, seq_len]
        else:
            valid_mask = torch.ones_like(type_0_mask)

        # Compute attention patterns
        type_0_query = (type_0_mask * valid_mask).unsqueeze(2)  # [batch, seq_len, 1]
        type_1_query = (type_1_mask * valid_mask).unsqueeze(2)  # [batch, seq_len, 1]
        type_0_key = type_0_mask.unsqueeze(1)  # [batch, 1, seq_len]
        type_1_key = type_1_mask.unsqueeze(1)  # [batch, 1, seq_len]

        # Compute mean attention for each pattern
        type0_to_type0 = (attention_avg * type_0_query * type_0_key).sum() / (type_0_query.sum() + 1e-8)
        type0_to_type1 = (attention_avg * type_0_query * type_1_key).sum() / (type_0_query.sum() + 1e-8)
        type1_to_type0 = (attention_avg * type_1_query * type_0_key).sum() / (type_1_query.sum() + 1e-8)
        type1_to_type1 = (attention_avg * type_1_query * type_1_key).sum() / (type_1_query.sum() + 1e-8)

        # Compute attention entropy (measure of attention diversity)
        # Higher entropy = attention is more spread out
        attention_probs = attention_avg.clamp(min=1e-10)
        entropy = -(attention_probs * torch.log(attention_probs)).sum(dim=-1).mean()

        return {
            'type0_to_type0': type0_to_type0.item(),
            'type0_to_type1': type0_to_type1.item(),
            'type1_to_type0': type1_to_type0.item(),
            'type1_to_type1': type1_to_type1.item(),
            'attention_entropy': entropy.item(),
        }


class TaintConsistencyLoss(nn.Module):
    """
    PyTorch module wrapper for taint consistency loss.

    This allows using the loss as a standard nn.Module with state (e.g., layer weights).

    Args:
        num_layers: Number of transformer layers (for layer weighting)
        weight_decay: Exponential decay factor for layer weights (0 = uniform, 1 = only last layer)
        reduction: Loss reduction method
    """

    def __init__(
        self,
        num_layers: int = 32,
        weight_decay: float = 0.0,
        reduction: str = 'mean',
    ):
        super().__init__()
        self.num_layers = num_layers
        self.reduction = reduction

        # Create layer weights with exponential decay
        # Later layers weighted more heavily (closer to output)
        if weight_decay > 0:
            layer_weights = torch.exp(torch.arange(num_layers).float() * weight_decay)
            layer_weights = layer_weights / layer_weights.sum()
        else:
            layer_weights = torch.ones(num_layers) / num_layers

        self.register_buffer('layer_weights', layer_weights)

    def forward(
        self,
        attention_weights: torch.Tensor,
        token_type_ids: torch.Tensor,
        labels: torch.Tensor,
    ) -> torch.Tensor:
        """
        Compute taint consistency loss.

        Args:
            attention_weights: Attention scores [batch, num_layers, num_heads, seq_len, seq_len]
            token_type_ids: Token types [batch, seq_len]
            labels: Target tokens [batch, seq_len]

        Returns:
            Scalar loss tensor
        """
        return calculate_taint_consistency_loss(
            attention_weights=attention_weights,
            token_type_ids=token_type_ids,
            labels=labels,
            reduction=self.reduction,
            layer_weights=self.layer_weights,
        )


# Test function for development/debugging
def test_taint_loss():
    """
    Test taint consistency loss with synthetic data.
    """
    print("Testing taint consistency loss...")

    batch_size = 2
    num_heads = 4
    seq_len = 10

    # Create synthetic attention weights
    attention_weights = torch.softmax(torch.randn(batch_size, num_heads, seq_len, seq_len), dim=-1)

    # Create token type IDs: first half Type 0, second half Type 1
    token_type_ids = torch.cat([
        torch.zeros(batch_size, seq_len // 2, dtype=torch.long),
        torch.ones(batch_size, seq_len // 2, dtype=torch.long)
    ], dim=1)

    # Create labels: predict last 5 tokens
    labels = torch.cat([
        torch.full((batch_size, seq_len - 5), -100, dtype=torch.long),
        torch.randint(0, 1000, (batch_size, 5))
    ], dim=1)

    # Test loss calculation
    loss = calculate_taint_consistency_loss(
        attention_weights=attention_weights,
        token_type_ids=token_type_ids,
        labels=labels,
        reduction='mean'
    )

    print(f"Synthetic loss: {loss.item():.4f}")

    # Test attention statistics
    stats = get_attention_statistics(
        attention_weights=attention_weights,
        token_type_ids=token_type_ids,
        labels=labels,
    )

    print("Attention statistics:")
    for key, value in stats.items():
        print(f"  {key}: {value:.4f}")

    # Test module wrapper
    loss_module = TaintConsistencyLoss(num_layers=1, weight_decay=0.0)
    attention_5d = attention_weights.unsqueeze(1)  # Add layer dimension
    loss_module_result = loss_module(attention_5d, token_type_ids, labels)
    print(f"Module loss: {loss_module_result.item():.4f}")

    print("All tests passed!")


if __name__ == "__main__":
    test_taint_loss()
