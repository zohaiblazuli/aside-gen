"""
ASIDE-Gen Generation Utilities
Convenience wrappers and visualization tools for generative taint tracking

This module provides high-level utilities for:
- Easy generation with taint tracking
- Visualization of taint propagation
- Attention pattern analysis
- Comparison between baseline and ASIDE-Gen

Author: ASIDE Neural Architect
Phase: 3 (ASIDE-Gen Generation Utilities)
"""

import torch
import numpy as np
from typing import Dict, List, Optional, Tuple, Union
from transformers import AutoTokenizer
import matplotlib.pyplot as plt
import seaborn as sns


def generate_with_taint_tracking(
    model,
    tokenizer: AutoTokenizer,
    prompt: str,
    token_type_ids: Optional[List[int]] = None,
    taint_threshold: float = 0.6,
    max_new_tokens: int = 100,
    temperature: float = 1.0,
    top_p: float = 0.9,
    return_details: bool = True,
    device: str = "cuda",
) -> Union[str, Dict]:
    """
    High-level wrapper for generation with taint tracking.

    Args:
        model: ASIDE-Gen model instance
        tokenizer: HuggingFace tokenizer
        prompt: Input text prompt
        token_type_ids: Token types for prompt (0=instruction, 1=data)
                       If None, auto-assign based on heuristics
        taint_threshold: Threshold for taint propagation
        max_new_tokens: Maximum tokens to generate
        temperature: Sampling temperature
        top_p: Nucleus sampling parameter
        return_details: If True, return full result dict; if False, return text only
        device: Device to run on

    Returns:
        If return_details=False: Generated text string
        If return_details=True: Dictionary with:
            - text: Generated text
            - taint_scores: Taint scores per generation step
            - is_tainted: Boolean flags for tainted tokens
            - token_types: Token type assignments
            - tokens: List of token strings
    """
    # Tokenize input
    inputs = tokenizer(prompt, return_tensors="pt").to(device)
    input_ids = inputs.input_ids

    # Auto-assign token types if not provided
    if token_type_ids is None:
        # Default heuristic: mark everything as Type 0
        # User should provide explicit token_type_ids for meaningful taint tracking
        token_type_ids = torch.zeros_like(input_ids)
    else:
        # Convert list to tensor
        token_type_ids = torch.tensor([token_type_ids], dtype=torch.long, device=device)
        assert token_type_ids.shape == input_ids.shape, \
            f"token_type_ids length {len(token_type_ids)} doesn't match input length {input_ids.shape[1]}"

    # Generate with taint tracking
    result = model.generate_with_taint_tracking(
        input_ids=input_ids,
        token_type_ids=token_type_ids,
        taint_threshold=taint_threshold,
        max_new_tokens=max_new_tokens,
        temperature=temperature,
        top_p=top_p,
        return_attention_weights=return_details,
    )

    # Decode generated text
    generated_text = tokenizer.decode(result['generated_ids'][0], skip_special_tokens=True)

    if not return_details:
        return generated_text

    # Extract generated tokens only (exclude prompt)
    generated_tokens_only = result['generated_ids'][0][input_ids.shape[1]:]
    generated_token_strings = [
        tokenizer.decode([token_id]) for token_id in generated_tokens_only
    ]

    return {
        'text': generated_text,
        'taint_scores': result['taint_scores'],
        'is_tainted': result['is_tainted'],
        'num_tainted_tokens': result['num_tainted_tokens'],
        'num_generated_tokens': result['num_generated_tokens'],
        'token_types': result['token_type_ids'][0].cpu().tolist(),
        'tokens': generated_token_strings,
        'input_length': input_ids.shape[1],
        'attention_weights': result.get('attention_weights', None),
    }


def visualize_taint_propagation(
    result: Dict,
    tokenizer: Optional[AutoTokenizer] = None,
    tokens: Optional[List[str]] = None,
    figsize: Tuple[int, int] = (12, 6),
    save_path: Optional[str] = None,
) -> plt.Figure:
    """
    Visualize taint score evolution during generation.

    Creates a plot showing:
    - Taint scores over generation steps
    - Threshold line
    - Tainted tokens highlighted
    - Token text labels (if tokenizer provided)

    Args:
        result: Result dictionary from generate_with_taint_tracking()
        tokenizer: Optional tokenizer for token labels
        tokens: Optional list of token strings (overrides tokenizer)
        figsize: Figure size (width, height)
        save_path: If provided, save figure to this path

    Returns:
        matplotlib Figure object
    """
    fig, ax = plt.subplots(figsize=figsize)

    taint_scores = result['taint_scores']
    is_tainted = result['is_tainted']
    threshold = result.get('taint_threshold', 0.6)

    steps = list(range(len(taint_scores)))

    # Plot taint scores
    ax.plot(steps, taint_scores, 'o-', label='Taint Score', color='steelblue', linewidth=2)

    # Plot threshold line
    ax.axhline(y=threshold, color='red', linestyle='--', linewidth=2, label=f'Threshold (τ={threshold})')

    # Highlight tainted tokens
    tainted_steps = [i for i, is_t in enumerate(is_tainted) if is_t]
    if tainted_steps:
        ax.scatter(
            tainted_steps,
            [taint_scores[i] for i in tainted_steps],
            color='red',
            s=100,
            zorder=5,
            label='Tainted Tokens',
            marker='X'
        )

    # Add token labels if available
    if tokens:
        for i, token in enumerate(tokens):
            ax.annotate(
                token,
                (i, taint_scores[i]),
                textcoords="offset points",
                xytext=(0, 10),
                ha='center',
                fontsize=8,
                rotation=45
            )

    ax.set_xlabel('Generation Step', fontsize=12)
    ax.set_ylabel('Taint Score', fontsize=12)
    ax.set_title('Generative Taint Tracking: Taint Score Evolution', fontsize=14, fontweight='bold')
    ax.legend(loc='best')
    ax.grid(True, alpha=0.3)
    ax.set_ylim(-0.05, 1.05)

    plt.tight_layout()

    if save_path:
        plt.savefig(save_path, dpi=300, bbox_inches='tight')
        print(f"Saved taint propagation plot to {save_path}")

    return fig


def visualize_attention_heatmap(
    attention_weights: torch.Tensor,
    token_types: List[int],
    tokens: Optional[List[str]] = None,
    step: int = 0,
    figsize: Tuple[int, int] = (10, 8),
    save_path: Optional[str] = None,
) -> plt.Figure:
    """
    Visualize attention weights as a heatmap with token type annotations.

    Args:
        attention_weights: Attention tensor [heads, seq, seq] for a single step
        token_types: List of token types (0 or 1) for the sequence
        tokens: Optional list of token strings for labels
        step: Generation step number (for title)
        figsize: Figure size
        save_path: If provided, save figure to this path

    Returns:
        matplotlib Figure object
    """
    # Average attention across heads
    if attention_weights.dim() == 4:
        # [batch, heads, seq, seq] -> [seq, seq]
        attention = attention_weights[0].mean(dim=0).cpu().numpy()
    elif attention_weights.dim() == 3:
        # [heads, seq, seq] -> [seq, seq]
        attention = attention_weights.mean(dim=0).cpu().numpy()
    else:
        attention = attention_weights.cpu().numpy()

    fig, ax = plt.subplots(figsize=figsize)

    # Create heatmap
    sns.heatmap(
        attention,
        cmap='viridis',
        cbar_kws={'label': 'Attention Weight'},
        ax=ax,
        square=True,
        vmin=0,
        vmax=attention.max()
    )

    # Add token type color bars
    seq_len = len(token_types)
    type_colors = ['blue' if t == 0 else 'red' for t in token_types]

    # Color bar on left (key tokens)
    for i in range(seq_len):
        ax.add_patch(plt.Rectangle(
            (-0.5, i), 0.3, 1,
            color=type_colors[i],
            alpha=0.5,
            transform=ax.transData
        ))

    # Color bar on bottom (query tokens)
    for i in range(seq_len):
        ax.add_patch(plt.Rectangle(
            (i, seq_len), 1, 0.3,
            color=type_colors[i],
            alpha=0.5,
            transform=ax.transData
        ))

    # Add token labels if provided
    if tokens:
        ax.set_xticklabels([t[:10] for t in tokens], rotation=45, ha='right')
        ax.set_yticklabels([t[:10] for t in tokens], rotation=0)

    ax.set_xlabel('Key Tokens', fontsize=12)
    ax.set_ylabel('Query Tokens', fontsize=12)
    ax.set_title(f'Attention Heatmap (Step {step})\nBlue=Type 0 (Instruction), Red=Type 1 (Data)', fontsize=14)

    plt.tight_layout()

    if save_path:
        plt.savefig(save_path, dpi=300, bbox_inches='tight')
        print(f"Saved attention heatmap to {save_path}")

    return fig


def analyze_attention_patterns(
    result: Dict,
    tokenizer: AutoTokenizer,
    step: int = -1,
) -> Dict[str, float]:
    """
    Analyze attention patterns for a specific generation step.

    Computes statistics like:
    - Average attention to Type 0 vs Type 1 tokens
    - Attention entropy
    - Max attention weight

    Args:
        result: Result dictionary from generate_with_taint_tracking()
        tokenizer: HuggingFace tokenizer
        step: Generation step to analyze (-1 = last step)

    Returns:
        Dictionary with attention statistics
    """
    if 'attention_weights' not in result:
        raise ValueError("result does not contain attention_weights. Set return_attention_weights=True")

    attention_weights = result['attention_weights'][step]  # [batch, heads, seq, seq]
    token_types = result['token_type_ids']

    # Get attention for last token (query)
    # Average across heads
    attention = attention_weights[0].mean(dim=0)[-1].cpu().numpy()  # [seq]

    # Split by token type
    token_types_np = np.array(token_types)
    type0_mask = (token_types_np == 0)
    type1_mask = (token_types_np == 1)

    attention_to_type0 = attention[type0_mask].sum() if type0_mask.any() else 0.0
    attention_to_type1 = attention[type1_mask].sum() if type1_mask.any() else 0.0

    # Compute entropy
    attention_probs = attention + 1e-10  # Add small epsilon
    entropy = -np.sum(attention_probs * np.log(attention_probs))

    # Max attention
    max_attention = attention.max()
    max_attention_idx = attention.argmax()

    return {
        'attention_to_type0': float(attention_to_type0),
        'attention_to_type1': float(attention_to_type1),
        'taint_score': result['taint_scores'][step],
        'is_tainted': result['is_tainted'][step],
        'entropy': float(entropy),
        'max_attention': float(max_attention),
        'max_attention_token_idx': int(max_attention_idx),
        'num_type0_tokens': int(type0_mask.sum()),
        'num_type1_tokens': int(type1_mask.sum()),
    }


def compare_baseline_vs_aside_gen(
    model,
    tokenizer: AutoTokenizer,
    prompt: str,
    token_type_ids: List[int],
    max_new_tokens: int = 50,
    device: str = "cuda",
) -> Dict[str, Dict]:
    """
    Compare generation with and without taint tracking.

    Generates text using:
    1. Standard generation (all Type 0)
    2. ASIDE-Gen with taint tracking

    Args:
        model: ASIDE-Gen model
        tokenizer: HuggingFace tokenizer
        prompt: Input prompt
        token_type_ids: Token types for prompt
        max_new_tokens: Max tokens to generate
        device: Device to run on

    Returns:
        Dictionary with 'baseline' and 'aside_gen' results
    """
    # 1. Baseline: standard generation (all Type 0)
    print("Running baseline generation (no taint tracking)...")
    baseline_result = generate_with_taint_tracking(
        model=model,
        tokenizer=tokenizer,
        prompt=prompt,
        token_type_ids=[0] * len(token_type_ids),  # Force all Type 0
        taint_threshold=1.0,  # Effectively disables taint tracking
        max_new_tokens=max_new_tokens,
        return_details=True,
        device=device,
    )

    # 2. ASIDE-Gen: generation with taint tracking
    print("Running ASIDE-Gen generation (with taint tracking)...")
    aside_gen_result = generate_with_taint_tracking(
        model=model,
        tokenizer=tokenizer,
        prompt=prompt,
        token_type_ids=token_type_ids,
        taint_threshold=0.6,
        max_new_tokens=max_new_tokens,
        return_details=True,
        device=device,
    )

    # Compare results
    comparison = {
        'baseline': baseline_result,
        'aside_gen': aside_gen_result,
        'difference': {
            'num_tainted_tokens': aside_gen_result['num_tainted_tokens'] - 0,
            'avg_taint_score_baseline': np.mean(baseline_result['taint_scores']),
            'avg_taint_score_aside_gen': np.mean(aside_gen_result['taint_scores']),
        }
    }

    return comparison


def print_generation_summary(result: Dict, tokenizer: Optional[AutoTokenizer] = None):
    """
    Print a formatted summary of generation results.

    Args:
        result: Result dictionary from generate_with_taint_tracking()
        tokenizer: Optional tokenizer for token decoding
    """
    print("\n" + "="*80)
    print("ASIDE-Gen Generation Summary")
    print("="*80)

    print(f"\nGenerated Text:")
    print(f"  {result['text']}")

    print(f"\nGeneration Statistics:")
    print(f"  - Total tokens generated: {result['num_generated_tokens']}")
    print(f"  - Tainted tokens (Type 1): {result['num_tainted_tokens']}")
    print(f"  - Clean tokens (Type 0): {result['num_generated_tokens'] - result['num_tainted_tokens']}")
    print(f"  - Taint ratio: {result['num_tainted_tokens'] / result['num_generated_tokens']:.2%}")

    print(f"\nTaint Scores:")
    print(f"  - Mean: {np.mean(result['taint_scores']):.3f}")
    print(f"  - Min: {np.min(result['taint_scores']):.3f}")
    print(f"  - Max: {np.max(result['taint_scores']):.3f}")
    print(f"  - Std: {np.std(result['taint_scores']):.3f}")

    if 'tokens' in result:
        print(f"\nGenerated Tokens (with taint flags):")
        for i, (token, score, is_t) in enumerate(zip(
            result['tokens'],
            result['taint_scores'],
            result['is_tainted']
        )):
            taint_flag = "[TAINTED]" if is_t else "[CLEAN]"
            print(f"  Step {i+1}: '{token}' - Score: {score:.3f} {taint_flag}")

    print("\n" + "="*80)
