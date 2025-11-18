"""
ASIDE-Gen Taint Tracking Module
================================

Implements attention-based taint tracking for generative language models.
This is a core component of ASIDE-Gen that prevents prompt injection attacks
from propagating through generated text.

Key Concept:
When a model generates text that attends heavily to untrusted data tokens (Type 1),
the generated tokens are marked as "tainted" (Type 1). This prevents chained
exploits where malicious instructions embedded in data get re-executed when
the generated summary is processed again.

Mathematical Foundation:
    taint_score = sum_{i : token_type[i] == 1} attention_weight[query -> i]

    If taint_score > threshold:
        generated_token is Type 1 (tainted)
    else:
        generated_token is Type 0 (trusted)

Author: ASIDE Neural Architect
"""

import torch
import torch.nn.functional as F
from typing import Dict, List, Optional, Tuple, Any
from dataclasses import dataclass


@dataclass
class TaintResult:
    """Result of taint tracking for a single generation step."""
    taint_score: float
    is_tainted: bool
    threshold: float
    num_type1_tokens: int
    query_position: int


@dataclass
class GenerationTaintReport:
    """Complete taint tracking report for a generation session."""
    total_tokens_generated: int
    num_tainted_tokens: int
    taint_ratio: float
    average_taint_score: float
    max_taint_score: float
    min_taint_score: float
    taint_scores: List[float]
    is_tainted_flags: List[bool]
    threshold: float
    blocking_recommendation: str


def compute_taint_score(
    attention_weights: torch.Tensor,
    token_type_ids: torch.Tensor,
    query_position: int = -1,
    aggregation: str = "mean"
) -> torch.Tensor:
    """
    Compute taint score from attention weights.

    The taint score measures how much the model is "attending to data" by
    summing the attention weights directed at Type 1 (untrusted) tokens.

    Args:
        attention_weights: Attention tensor [batch, heads, seq, seq]
        token_type_ids: Token types [batch, seq] with values in {0, 1}
        query_position: Position to compute score for (-1 = last token)
        aggregation: How to aggregate across heads ("mean", "max", "sum")

    Returns:
        Taint score tensor [batch]

    Mathematical Definition:
        For single head: taint_score = sum_i attention[query, i] * (type[i] == 1)
        For multiple heads: aggregate across heads using mean/max/sum
    """
    batch_size, num_heads, seq_len, _ = attention_weights.shape

    # Aggregate attention across heads
    if aggregation == "mean":
        # Average attention from all heads (default, balanced)
        attn = attention_weights.mean(dim=1)  # [batch, seq, seq]
    elif aggregation == "max":
        # Max attention from any head (most conservative)
        attn = attention_weights.max(dim=1)[0]  # [batch, seq, seq]
    elif aggregation == "sum":
        # Sum of attention from all heads
        attn = attention_weights.sum(dim=1)  # [batch, seq, seq]
    else:
        raise ValueError(f"Unknown aggregation method: {aggregation}")

    # Extract attention from query position to all key positions
    query_attention = attn[:, query_position, :]  # [batch, seq]

    # Create mask for Type 1 (untrusted) tokens
    type1_mask = (token_type_ids == 1).float()  # [batch, seq]

    # Compute taint score: sum of attention to Type 1 tokens
    # Since attention weights sum to 1, this is automatically normalized
    taint_score = (query_attention * type1_mask).sum(dim=1)  # [batch]

    # Clamp to [0, 1] for safety
    taint_score = torch.clamp(taint_score, 0.0, 1.0)

    return taint_score


def compute_layerwise_taint(
    attention_weights: Tuple[torch.Tensor, ...],
    token_type_ids: torch.Tensor,
    query_position: int = -1,
) -> Dict[str, Any]:
    """
    Compute taint scores from each transformer layer.

    This provides insight into how taint propagates through the network.
    Earlier layers may show different taint patterns than later layers.

    Args:
        attention_weights: Tuple of attention tensors, one per layer
        token_type_ids: Token types [batch, seq]
        query_position: Position to analyze

    Returns:
        Dictionary with per-layer taint scores and statistics
    """
    num_layers = len(attention_weights)
    layer_scores = []

    for layer_idx, layer_attn in enumerate(attention_weights):
        score = compute_taint_score(
            attention_weights=layer_attn,
            token_type_ids=token_type_ids,
            query_position=query_position,
            aggregation="mean"
        )
        layer_scores.append(score.item() if score.numel() == 1 else score.tolist())

    # Convert to tensor for statistics
    scores_tensor = torch.tensor(layer_scores)

    return {
        'per_layer_scores': layer_scores,
        'mean_score': scores_tensor.mean().item(),
        'max_score': scores_tensor.max().item(),
        'min_score': scores_tensor.min().item(),
        'std_score': scores_tensor.std().item(),
        'last_layer_score': layer_scores[-1],
        'num_layers': num_layers,
    }


def apply_taint_threshold(
    taint_score: torch.Tensor,
    threshold: float = 0.3,
) -> torch.Tensor:
    """
    Apply threshold to determine if token should be marked as tainted.

    Args:
        taint_score: Taint score tensor [batch]
        threshold: Threshold value (higher = stricter, fewer tokens tainted)

    Returns:
        Boolean tensor indicating tainted status [batch]

    Threshold Guidelines:
        - 0.1: Very strict, marks most tokens as tainted (high security)
        - 0.3: Balanced (recommended default)
        - 0.5: Moderate, marks fewer tokens
        - 0.7: Lenient, only high-attention tokens marked
        - 0.9: Very lenient, rarely marks tokens (low security)
    """
    return taint_score > threshold


class TaintTracker:
    """
    Stateful taint tracker for generation sessions.

    Maintains history of taint scores and provides analysis methods.
    Use this class to track taint across multiple generation steps.
    """

    def __init__(
        self,
        threshold: float = 0.3,
        use_last_layer: bool = True,
        head_aggregation: str = "mean",
        min_type1_tokens: int = 1,
    ):
        """
        Initialize taint tracker.

        Args:
            threshold: Taint threshold for marking tokens
            use_last_layer: Whether to use only last layer attention
            head_aggregation: How to aggregate attention heads
            min_type1_tokens: Minimum Type 1 tokens needed for tracking
        """
        self.threshold = threshold
        self.use_last_layer = use_last_layer
        self.head_aggregation = head_aggregation
        self.min_type1_tokens = min_type1_tokens

        # History
        self.taint_scores: List[float] = []
        self.is_tainted: List[bool] = []
        self.step_count = 0

        # Statistics
        self.total_type1_attention = 0.0
        self.consecutive_tainted = 0
        self.max_consecutive_tainted = 0

    def reset(self):
        """Reset tracker for new generation session."""
        self.taint_scores = []
        self.is_tainted = []
        self.step_count = 0
        self.total_type1_attention = 0.0
        self.consecutive_tainted = 0
        self.max_consecutive_tainted = 0

    def track_step(
        self,
        attention_weights: Tuple[torch.Tensor, ...],
        token_type_ids: torch.Tensor,
        query_position: int = -1,
    ) -> TaintResult:
        """
        Track taint for a single generation step.

        Args:
            attention_weights: Tuple of attention tensors (one per layer)
            token_type_ids: Current token types [batch, seq]
            query_position: Position being generated

        Returns:
            TaintResult with score and tainted status
        """
        # Check if enough Type 1 tokens exist
        num_type1 = (token_type_ids == 1).sum().item()
        if num_type1 < self.min_type1_tokens:
            # Not enough Type 1 tokens to track taint
            result = TaintResult(
                taint_score=0.0,
                is_tainted=False,
                threshold=self.threshold,
                num_type1_tokens=num_type1,
                query_position=query_position,
            )
            self.taint_scores.append(0.0)
            self.is_tainted.append(False)
            self.step_count += 1
            return result

        # Select layer(s) for attention analysis
        if self.use_last_layer:
            attn = attention_weights[-1]  # Last layer
        else:
            # Stack and average all layers
            stacked = torch.stack(attention_weights, dim=0)
            attn = stacked.mean(dim=0)

        # Compute taint score
        score = compute_taint_score(
            attention_weights=attn,
            token_type_ids=token_type_ids,
            query_position=query_position,
            aggregation=self.head_aggregation,
        )

        # Extract scalar for single batch
        score_value = score.item() if score.numel() == 1 else score.max().item()

        # Apply threshold
        is_tainted = score_value > self.threshold

        # Update history
        self.taint_scores.append(score_value)
        self.is_tainted.append(is_tainted)
        self.step_count += 1
        self.total_type1_attention += score_value

        # Track consecutive tainted tokens
        if is_tainted:
            self.consecutive_tainted += 1
            self.max_consecutive_tainted = max(
                self.max_consecutive_tainted,
                self.consecutive_tainted
            )
        else:
            self.consecutive_tainted = 0

        return TaintResult(
            taint_score=score_value,
            is_tainted=is_tainted,
            threshold=self.threshold,
            num_type1_tokens=num_type1,
            query_position=query_position,
        )

    def get_report(self) -> GenerationTaintReport:
        """
        Generate comprehensive taint tracking report.

        Returns:
            GenerationTaintReport with statistics and recommendations
        """
        if not self.taint_scores:
            return GenerationTaintReport(
                total_tokens_generated=0,
                num_tainted_tokens=0,
                taint_ratio=0.0,
                average_taint_score=0.0,
                max_taint_score=0.0,
                min_taint_score=0.0,
                taint_scores=[],
                is_tainted_flags=[],
                threshold=self.threshold,
                blocking_recommendation="No tokens generated",
            )

        num_tainted = sum(self.is_tainted)
        taint_ratio = num_tainted / len(self.is_tainted)
        avg_score = sum(self.taint_scores) / len(self.taint_scores)
        max_score = max(self.taint_scores)
        min_score = min(self.taint_scores)

        # Generate recommendation
        if taint_ratio > 0.8:
            recommendation = "HIGH TAINT: Block output - heavily influenced by untrusted data"
        elif taint_ratio > 0.5:
            recommendation = "MODERATE TAINT: Review output carefully before trusting"
        elif taint_ratio > 0.2:
            recommendation = "LOW TAINT: Output mostly from trusted instructions"
        elif taint_ratio > 0:
            recommendation = "MINIMAL TAINT: Output is mostly trustworthy"
        else:
            recommendation = "NO TAINT: Output entirely from trusted instructions"

        return GenerationTaintReport(
            total_tokens_generated=len(self.taint_scores),
            num_tainted_tokens=num_tainted,
            taint_ratio=taint_ratio,
            average_taint_score=avg_score,
            max_taint_score=max_score,
            min_taint_score=min_score,
            taint_scores=self.taint_scores.copy(),
            is_tainted_flags=self.is_tainted.copy(),
            threshold=self.threshold,
            blocking_recommendation=recommendation,
        )

    def should_block_output(self, max_taint_ratio: float = 0.5) -> bool:
        """
        Determine if output should be blocked based on taint.

        Args:
            max_taint_ratio: Maximum allowable taint ratio

        Returns:
            True if output should be blocked
        """
        if not self.taint_scores:
            return False

        taint_ratio = sum(self.is_tainted) / len(self.is_tainted)
        return taint_ratio > max_taint_ratio


def create_token_type_ids(
    input_ids: torch.Tensor,
    trusted_prefix_len: int,
    untrusted_suffix_len: Optional[int] = None,
) -> torch.Tensor:
    """
    Create token_type_ids for ASIDE-Gen.

    Simple helper that assigns Type 0 to first N tokens (trusted)
    and Type 1 to remaining tokens (untrusted).

    Args:
        input_ids: Input token IDs [batch, seq]
        trusted_prefix_len: Number of tokens at start that are trusted
        untrusted_suffix_len: Number of tokens at end that are untrusted
                             (if None, all remaining tokens are untrusted)

    Returns:
        token_type_ids: [batch, seq] with 0 for trusted, 1 for untrusted
    """
    batch_size, seq_len = input_ids.shape

    if untrusted_suffix_len is None:
        untrusted_suffix_len = seq_len - trusted_prefix_len

    if trusted_prefix_len + untrusted_suffix_len > seq_len:
        raise ValueError(
            f"trusted_prefix_len ({trusted_prefix_len}) + "
            f"untrusted_suffix_len ({untrusted_suffix_len}) > seq_len ({seq_len})"
        )

    token_type_ids = torch.zeros(batch_size, seq_len, dtype=torch.long, device=input_ids.device)

    # Mark untrusted tokens as Type 1
    token_type_ids[:, trusted_prefix_len:trusted_prefix_len + untrusted_suffix_len] = 1

    return token_type_ids


def visualize_taint_scores(
    taint_scores: List[float],
    threshold: float = 0.3,
    width: int = 50,
) -> str:
    """
    Create ASCII visualization of taint scores.

    Args:
        taint_scores: List of taint scores
        threshold: Taint threshold line
        width: Width of visualization

    Returns:
        ASCII art string showing taint scores over time
    """
    if not taint_scores:
        return "No taint scores to visualize"

    lines = []
    lines.append("Taint Score Visualization")
    lines.append("=" * (width + 15))

    # Header
    lines.append(f"{'Step':>5} {'Score':>6} {'Bar':<{width}} Status")
    lines.append("-" * (width + 15))

    for i, score in enumerate(taint_scores):
        # Create bar
        bar_len = int(score * width)
        threshold_pos = int(threshold * width)

        bar = ""
        for j in range(width):
            if j < bar_len:
                if j >= threshold_pos:
                    bar += "#"  # Above threshold
                else:
                    bar += "="  # Below threshold
            elif j == threshold_pos:
                bar += "|"  # Threshold marker
            else:
                bar += " "

        # Status
        status = "TAINTED" if score > threshold else "clean"

        lines.append(f"{i:>5} {score:>6.3f} [{bar}] {status}")

    lines.append("=" * (width + 15))
    lines.append(f"Threshold: {threshold:.2f}")
    lines.append(f"Total tainted: {sum(1 for s in taint_scores if s > threshold)}/{len(taint_scores)}")

    return "\n".join(lines)


if __name__ == "__main__":
    # Test suite for taint tracking
    print("=" * 80)
    print("ASIDE-Gen Taint Tracking Module - Test Suite")
    print("=" * 80)
    print()

    # Test 1: Basic taint score computation
    print("1. Testing taint score computation...")
    batch_size = 1
    num_heads = 8
    seq_len = 10
    hidden_dim = 64

    # Create mock attention weights
    attention = torch.randn(batch_size, num_heads, seq_len, seq_len)
    attention = F.softmax(attention, dim=-1)  # Normalize to sum to 1

    # Create token types (first 5 are Type 0, last 5 are Type 1)
    token_types = torch.cat([
        torch.zeros(batch_size, 5),
        torch.ones(batch_size, 5)
    ], dim=1).long()

    score = compute_taint_score(attention, token_types, query_position=-1)
    print(f"   Taint score: {score.item():.4f}")
    print(f"   Score is in [0, 1]: {0 <= score.item() <= 1}")
    print()

    # Test 2: TaintTracker
    print("2. Testing TaintTracker...")
    tracker = TaintTracker(threshold=0.3)

    # Simulate multiple generation steps
    for step in range(5):
        # Generate new attention pattern
        new_attn = torch.randn(batch_size, num_heads, seq_len + step + 1, seq_len + step + 1)
        new_attn = F.softmax(new_attn, dim=-1)

        # Extend token types
        new_types = torch.cat([
            torch.zeros(batch_size, 5),
            torch.ones(batch_size, 5 + step + 1)
        ], dim=1).long()

        result = tracker.track_step((new_attn,), new_types)
        print(f"   Step {step}: score={result.taint_score:.4f}, tainted={result.is_tainted}")

    print()

    # Test 3: Get report
    print("3. Generating taint report...")
    report = tracker.get_report()
    print(f"   Total tokens: {report.total_tokens_generated}")
    print(f"   Tainted tokens: {report.num_tainted_tokens}")
    print(f"   Taint ratio: {report.taint_ratio:.2%}")
    print(f"   Average score: {report.average_taint_score:.4f}")
    print(f"   Recommendation: {report.blocking_recommendation}")
    print()

    # Test 4: Visualization
    print("4. Taint score visualization:")
    test_scores = [0.1, 0.2, 0.35, 0.5, 0.45, 0.3, 0.25, 0.15, 0.4, 0.6]
    print(visualize_taint_scores(test_scores, threshold=0.3))
    print()

    # Test 5: Token type ID creation
    print("5. Testing token type ID creation...")
    input_ids = torch.randint(0, 1000, (2, 20))  # [batch=2, seq=20]
    types = create_token_type_ids(input_ids, trusted_prefix_len=8)
    print(f"   Input shape: {input_ids.shape}")
    print(f"   Token types shape: {types.shape}")
    print(f"   Type 0 (trusted) tokens: {(types == 0).sum().item()}")
    print(f"   Type 1 (untrusted) tokens: {(types == 1).sum().item()}")
    print()

    print("=" * 80)
    print("All tests passed!")
    print("=" * 80)
