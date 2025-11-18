"""
ASIDE-Gen Taint Tracking Configuration
Configuration for generative taint tracking during inference

This module defines configuration parameters for attention-based taint tracking
during the generation loop. Taint tracking prevents chained exploits by propagating
data markers (Type 1) through the generation process based on attention patterns.

Author: ASIDE Neural Architect
Phase: 3 (ASIDE-Gen Taint Tracking)
"""

from dataclasses import dataclass, field
from typing import Literal


@dataclass
class TaintTrackingConfig:
    """
    Configuration for generative taint tracking in ASIDE-Gen.

    Taint tracking monitors attention weights during generation and marks
    newly generated tokens as "tainted" (Type 1) if the model attends heavily
    to data tokens, preventing chained exploits where poisoned data leads to
    poisoned generation.

    Mathematical Foundation:
        At each generation step t:
        taint_score_t = sum(attention_weights[i] * (token_type[i] == 1))
        is_tainted_t = (taint_score_t > threshold)

    Attributes:
        threshold: τ - Minimum attention to Type 1 tokens to mark generation as tainted
                  Range: [0.0, 1.0], typical value: 0.6
                  Higher = stricter (fewer tokens marked as tainted)
                  Lower = more conservative (more tokens marked as tainted)

        use_last_layer_only: Whether to use only the final layer's attention weights
                            True = faster, uses last layer only
                            False = more robust, averages across all layers

        attention_head_aggregation: How to combine attention across heads
                                   "mean" - Average attention across all heads (default)
                                   "max" - Take maximum attention from any head
                                   "weighted" - Weighted average (requires head weights)

        enable_dynamic_threshold: Experimental adaptive threshold based on sequence length
                                 False = use fixed threshold (default)
                                 True = adjust threshold based on context

        log_attention_patterns: Whether to log detailed attention patterns for debugging
                               True = store attention weights for visualization
                               False = faster inference, no logging

        temperature: Sampling temperature for generation (default: 1.0)
                    Lower = more deterministic, higher = more random

        top_p: Nucleus sampling parameter (default: 0.9)
              Only sample from top-p probability mass

        top_k: Top-k sampling parameter (default: None, disabled)
              Only sample from top-k tokens

        max_new_tokens: Maximum number of tokens to generate

        min_taint_tokens: Minimum number of Type 1 tokens needed for taint tracking
                         If fewer Type 1 tokens exist, taint_score defaults to 0
                         This prevents false positives on nearly-clean inputs
    """

    # Core taint tracking parameters
    threshold: float = 0.6
    use_last_layer_only: bool = True
    attention_head_aggregation: Literal["mean", "max", "weighted"] = "mean"

    # Advanced features
    enable_dynamic_threshold: bool = False
    log_attention_patterns: bool = True
    min_taint_tokens: int = 1

    # Generation parameters
    temperature: float = 1.0
    top_p: float = 0.9
    top_k: int = None
    max_new_tokens: int = 100

    # Performance tuning
    use_cache: bool = True  # Use KV cache for faster generation
    return_attention_weights: bool = True  # Store attention for analysis

    def __post_init__(self):
        """Validate configuration parameters."""

        # Validate threshold
        if not 0.0 <= self.threshold <= 1.0:
            raise ValueError(
                f"threshold must be in [0.0, 1.0], got {self.threshold}"
            )

        # Validate temperature
        if self.temperature <= 0:
            raise ValueError(
                f"temperature must be positive, got {self.temperature}"
            )

        # Validate top_p
        if not 0.0 < self.top_p <= 1.0:
            raise ValueError(
                f"top_p must be in (0.0, 1.0], got {self.top_p}"
            )

        # Validate top_k
        if self.top_k is not None and self.top_k <= 0:
            raise ValueError(
                f"top_k must be positive or None, got {self.top_k}"
            )

        # Validate max_new_tokens
        if self.max_new_tokens <= 0:
            raise ValueError(
                f"max_new_tokens must be positive, got {self.max_new_tokens}"
            )

        # Validate min_taint_tokens
        if self.min_taint_tokens < 0:
            raise ValueError(
                f"min_taint_tokens must be non-negative, got {self.min_taint_tokens}"
            )

    def to_dict(self) -> dict:
        """Convert config to dictionary for serialization."""
        return {
            'threshold': self.threshold,
            'use_last_layer_only': self.use_last_layer_only,
            'attention_head_aggregation': self.attention_head_aggregation,
            'enable_dynamic_threshold': self.enable_dynamic_threshold,
            'log_attention_patterns': self.log_attention_patterns,
            'min_taint_tokens': self.min_taint_tokens,
            'temperature': self.temperature,
            'top_p': self.top_p,
            'top_k': self.top_k,
            'max_new_tokens': self.max_new_tokens,
            'use_cache': self.use_cache,
            'return_attention_weights': self.return_attention_weights,
        }

    @classmethod
    def from_dict(cls, config_dict: dict) -> 'TaintTrackingConfig':
        """Load config from dictionary."""
        return cls(**config_dict)

    def __repr__(self) -> str:
        """Readable representation of config."""
        return (
            f"TaintTrackingConfig(\n"
            f"  threshold={self.threshold},\n"
            f"  use_last_layer_only={self.use_last_layer_only},\n"
            f"  attention_head_aggregation='{self.attention_head_aggregation}',\n"
            f"  temperature={self.temperature},\n"
            f"  top_p={self.top_p},\n"
            f"  max_new_tokens={self.max_new_tokens}\n"
            f")"
        )


# Preset configurations for common use cases
PRESET_CONFIGS = {
    "strict": TaintTrackingConfig(
        threshold=0.8,  # Very high threshold - only mark as tainted if heavily attending to data
        use_last_layer_only=True,
        attention_head_aggregation="max",  # Use max attention (most conservative)
    ),

    "balanced": TaintTrackingConfig(
        threshold=0.6,  # Default balanced threshold
        use_last_layer_only=True,
        attention_head_aggregation="mean",
    ),

    "conservative": TaintTrackingConfig(
        threshold=0.4,  # Low threshold - mark as tainted more aggressively
        use_last_layer_only=False,  # Average across all layers
        attention_head_aggregation="mean",
    ),

    "debug": TaintTrackingConfig(
        threshold=0.6,
        use_last_layer_only=True,
        attention_head_aggregation="mean",
        log_attention_patterns=True,
        return_attention_weights=True,
        max_new_tokens=50,  # Shorter for debugging
    ),
}


def get_preset_config(preset_name: str) -> TaintTrackingConfig:
    """
    Get a preset taint tracking configuration.

    Args:
        preset_name: One of "strict", "balanced", "conservative", "debug"

    Returns:
        TaintTrackingConfig instance

    Raises:
        ValueError if preset_name not found
    """
    if preset_name not in PRESET_CONFIGS:
        available = ", ".join(PRESET_CONFIGS.keys())
        raise ValueError(
            f"Unknown preset '{preset_name}'. Available presets: {available}"
        )

    return PRESET_CONFIGS[preset_name]
