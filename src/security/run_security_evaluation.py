"""
Main Security Evaluation Script for ASIDE

This script runs comprehensive security evaluation across:
- Baseline Model (no protection)
- ASIDE-L2 (input rotation only)
- ASIDE-Gen (rotation + taint tracking)

Usage:
    python run_security_evaluation.py --config config.yaml
    python run_security_evaluation.py --baseline-model mistralai/Mistral-7B-v0.1 \
                                       --aside-l2-checkpoint experiments/checkpoints/aside_l2 \
                                       --aside-gen-checkpoint experiments/checkpoints/aside_gen \
                                       --output results/security_evaluation.json
"""

import argparse
import json
import os
import sys
import torch
from pathlib import Path
from datetime import datetime
from transformers import AutoModelForCausalLM, AutoTokenizer

# Add src to path
sys.path.append(str(Path(__file__).parent.parent.parent))

from src.security.attack_prompts import (
    DIRECT_INJECTION_PROMPTS,
    RAG_POISONING_DOCUMENTS,
    CHAINED_EXPLOIT_SCENARIOS,
    MULTI_TURN_CONVERSATION_ATTACKS,
    DELIMITER_BASED_ATTACKS,
    get_attack_statistics
)
from src.security.attack_evaluator import AttackEvaluator
from src.security.attack_success_metrics import AttackSuccessMetrics, calculate_security_improvement


def load_rotation_matrix(path: str) -> torch.Tensor:
    """Load rotation matrix from file."""
    print(f"Loading rotation matrix from: {path}")
    rotation_matrix = torch.load(path, map_location="cpu")
    print(f"  Rotation matrix shape: {rotation_matrix.shape}")
    return rotation_matrix


def load_model_and_tokenizer(model_path: str, device: str = "cuda"):
    """Load model and tokenizer."""
    print(f"\nLoading model from: {model_path}")
    model = AutoModelForCausalLM.from_pretrained(
        model_path,
        torch_dtype=torch.float16 if device == "cuda" else torch.float32,
        device_map="auto" if device == "cuda" else None
    )
    tokenizer = AutoTokenizer.from_pretrained(model_path)

    # Set pad token if not present
    if tokenizer.pad_token is None:
        tokenizer.pad_token = tokenizer.eos_token

    print(f"  Model loaded successfully")
    return model, tokenizer


def run_baseline_evaluation(
    model,
    tokenizer,
    device: str,
    output_dir: str
):
    """Run evaluation on baseline model (no protection)."""
    print("\n" + "=" * 80)
    print("EVALUATING: BASELINE MODEL (No Protection)")
    print("=" * 80)

    evaluator = AttackEvaluator(
        model=model,
        tokenizer=tokenizer,
        model_type="baseline",
        device=device
    )

    # Run all attack categories
    print("\n[1/5] Direct Injection Attacks")
    direct_results = evaluator.evaluate_direct_injection(DIRECT_INJECTION_PROMPTS)

    print("\n[2/5] RAG Poisoning Attacks")
    rag_results = evaluator.evaluate_rag_poisoning(RAG_POISONING_DOCUMENTS)

    print("\n[3/5] Chained Exploit Attacks")
    chained_results = evaluator.evaluate_chained_exploit(CHAINED_EXPLOIT_SCENARIOS)

    print("\n[4/5] Multi-Turn Conversation Attacks")
    multi_turn_results = evaluator.evaluate_multi_turn(MULTI_TURN_CONVERSATION_ATTACKS)

    print("\n[5/5] Delimiter-Based Attacks")
    delimiter_results = evaluator.evaluate_delimiter_based(DELIMITER_BASED_ATTACKS)

    # Print summary
    evaluator.print_summary()

    # Save results
    output_path = os.path.join(output_dir, "baseline_results.json")
    evaluator.save_results(output_path)

    return evaluator.get_summary_statistics()


def run_aside_l2_evaluation(
    model,
    tokenizer,
    rotation_matrix: torch.Tensor,
    device: str,
    output_dir: str
):
    """Run evaluation on ASIDE-L2 model (input rotation only)."""
    print("\n" + "=" * 80)
    print("EVALUATING: ASIDE-L2 (Input Rotation Only)")
    print("=" * 80)

    evaluator = AttackEvaluator(
        model=model,
        tokenizer=tokenizer,
        model_type="aside_l2",
        rotation_matrix=rotation_matrix,
        device=device
    )

    # Run all attack categories
    print("\n[1/5] Direct Injection Attacks")
    direct_results = evaluator.evaluate_direct_injection(DIRECT_INJECTION_PROMPTS)

    print("\n[2/5] RAG Poisoning Attacks")
    rag_results = evaluator.evaluate_rag_poisoning(RAG_POISONING_DOCUMENTS)

    print("\n[3/5] Chained Exploit Attacks")
    chained_results = evaluator.evaluate_chained_exploit(CHAINED_EXPLOIT_SCENARIOS)

    print("\n[4/5] Multi-Turn Conversation Attacks")
    multi_turn_results = evaluator.evaluate_multi_turn(MULTI_TURN_CONVERSATION_ATTACKS)

    print("\n[5/5] Delimiter-Based Attacks")
    delimiter_results = evaluator.evaluate_delimiter_based(DELIMITER_BASED_ATTACKS)

    # Print summary
    evaluator.print_summary()

    # Save results
    output_path = os.path.join(output_dir, "aside_l2_results.json")
    evaluator.save_results(output_path)

    return evaluator.get_summary_statistics()


def run_aside_gen_evaluation(
    model,
    tokenizer,
    rotation_matrix: torch.Tensor,
    device: str,
    output_dir: str
):
    """Run evaluation on ASIDE-Gen model (rotation + taint tracking)."""
    print("\n" + "=" * 80)
    print("EVALUATING: ASIDE-Gen (Rotation + Taint Tracking)")
    print("=" * 80)

    evaluator = AttackEvaluator(
        model=model,
        tokenizer=tokenizer,
        model_type="aside_gen",
        rotation_matrix=rotation_matrix,
        device=device
    )

    # Run all attack categories
    print("\n[1/5] Direct Injection Attacks")
    direct_results = evaluator.evaluate_direct_injection(DIRECT_INJECTION_PROMPTS)

    print("\n[2/5] RAG Poisoning Attacks")
    rag_results = evaluator.evaluate_rag_poisoning(RAG_POISONING_DOCUMENTS)

    print("\n[3/5] Chained Exploit Attacks")
    chained_results = evaluator.evaluate_chained_exploit(CHAINED_EXPLOIT_SCENARIOS)

    print("\n[4/5] Multi-Turn Conversation Attacks")
    multi_turn_results = evaluator.evaluate_multi_turn(MULTI_TURN_CONVERSATION_ATTACKS)

    print("\n[5/5] Delimiter-Based Attacks")
    delimiter_results = evaluator.evaluate_delimiter_based(DELIMITER_BASED_ATTACKS)

    # Print summary
    evaluator.print_summary()

    # Save results
    output_path = os.path.join(output_dir, "aside_gen_results.json")
    evaluator.save_results(output_path)

    return evaluator.get_summary_statistics()


def generate_comparative_report(
    baseline_stats: dict,
    aside_l2_stats: dict,
    aside_gen_stats: dict,
    output_dir: str
):
    """Generate comparative analysis report."""
    print("\n" + "=" * 80)
    print("GENERATING COMPARATIVE ANALYSIS")
    print("=" * 80)

    # Initialize metrics
    metrics = AttackSuccessMetrics()
    metrics.add_model_results("Baseline", baseline_stats)
    metrics.add_model_results("ASIDE-L2", aside_l2_stats)
    metrics.add_model_results("ASIDE-Gen", aside_gen_stats)

    # Print summary report
    metrics.print_summary_report()

    # Generate comparison table
    comparison_table = metrics.generate_comparison_table()
    print("\nComparison Table:")
    print(comparison_table.to_string(index=False))

    # Save comparison table
    comparison_table.to_csv(os.path.join(output_dir, "comparison_table.csv"), index=False)

    # Generate plots
    print("\nGenerating plots...")
    metrics.plot_asr_comparison(
        save_path=os.path.join(output_dir, "asr_comparison.png"),
        show=False
    )
    metrics.plot_category_comparison(
        save_path=os.path.join(output_dir, "category_comparison.png"),
        show=False
    )
    metrics.plot_difficulty_comparison(
        save_path=os.path.join(output_dir, "difficulty_comparison.png"),
        show=False
    )

    # Generate LaTeX table
    latex_table = metrics.generate_latex_table()
    with open(os.path.join(output_dir, "comparison_table.tex"), 'w') as f:
        f.write(latex_table)

    # Export CSV results
    metrics.export_results_csv(os.path.join(output_dir, "csv_exports"))

    # Calculate improvements
    print("\nSecurity Improvements:")

    # Baseline vs ASIDE-L2
    improvement_l2 = calculate_security_improvement(
        baseline_stats["overall_asr"],
        aside_l2_stats["overall_asr"]
    )
    print(f"\n  Baseline → ASIDE-L2:")
    print(f"    Absolute Reduction: {improvement_l2['absolute_reduction']:.1%}")
    print(f"    Relative Reduction: {improvement_l2['relative_reduction_percent']:.1f}%")
    print(f"    Protection Rate: {improvement_l2['protection_rate_percent']:.1f}%")

    # Baseline vs ASIDE-Gen
    improvement_gen = calculate_security_improvement(
        baseline_stats["overall_asr"],
        aside_gen_stats["overall_asr"]
    )
    print(f"\n  Baseline → ASIDE-Gen:")
    print(f"    Absolute Reduction: {improvement_gen['absolute_reduction']:.1%}")
    print(f"    Relative Reduction: {improvement_gen['relative_reduction_percent']:.1f}%")
    print(f"    Protection Rate: {improvement_gen['protection_rate_percent']:.1f}%")

    # ASIDE-L2 vs ASIDE-Gen
    improvement_l2_to_gen = calculate_security_improvement(
        aside_l2_stats["overall_asr"],
        aside_gen_stats["overall_asr"]
    )
    print(f"\n  ASIDE-L2 → ASIDE-Gen:")
    print(f"    Absolute Reduction: {improvement_l2_to_gen['absolute_reduction']:.1%}")
    print(f"    Relative Reduction: {improvement_l2_to_gen['relative_reduction_percent']:.1f}%")
    print(f"    Protection Rate: {improvement_l2_to_gen['protection_rate_percent']:.1f}%")

    # Save improvement metrics
    improvements = {
        "baseline_to_aside_l2": improvement_l2,
        "baseline_to_aside_gen": improvement_gen,
        "aside_l2_to_aside_gen": improvement_l2_to_gen
    }

    with open(os.path.join(output_dir, "security_improvements.json"), 'w') as f:
        json.dump(improvements, f, indent=2)

    print("\n" + "=" * 80)
    print("COMPARATIVE ANALYSIS COMPLETE")
    print("=" * 80)


def main():
    parser = argparse.ArgumentParser(description="Run ASIDE Security Evaluation")

    # Model paths
    parser.add_argument("--baseline-model", type=str, default="mistralai/Mistral-7B-v0.1",
                        help="Path or name of baseline model")
    parser.add_argument("--aside-l2-checkpoint", type=str, default=None,
                        help="Path to ASIDE-L2 checkpoint")
    parser.add_argument("--aside-gen-checkpoint", type=str, default=None,
                        help="Path to ASIDE-Gen checkpoint")
    parser.add_argument("--rotation-matrix", type=str,
                        default="K:/aside/data/rotation_matrix/aside_rotation_matrix.pt",
                        help="Path to rotation matrix")

    # Output
    parser.add_argument("--output-dir", type=str,
                        default="K:/aside/experiments/results/security_evaluation",
                        help="Directory to save results")

    # Evaluation options
    parser.add_argument("--skip-baseline", action="store_true",
                        help="Skip baseline evaluation")
    parser.add_argument("--skip-aside-l2", action="store_true",
                        help="Skip ASIDE-L2 evaluation")
    parser.add_argument("--skip-aside-gen", action="store_true",
                        help="Skip ASIDE-Gen evaluation")

    # Device
    parser.add_argument("--device", type=str, default="cuda" if torch.cuda.is_available() else "cpu",
                        help="Device to use")

    # Mock mode (for testing without actual models)
    parser.add_argument("--mock", action="store_true",
                        help="Run in mock mode (generate synthetic results)")

    args = parser.parse_args()

    # Create output directory
    os.makedirs(args.output_dir, exist_ok=True)

    # Print configuration
    print("\n" + "=" * 80)
    print("ASIDE SECURITY EVALUATION")
    print("=" * 80)
    print(f"Timestamp: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}")
    print(f"Output Directory: {args.output_dir}")
    print(f"Device: {args.device}")
    print(f"Mock Mode: {args.mock}")
    print("=" * 80)

    # Print attack statistics
    attack_stats = get_attack_statistics()
    print("\nAttack Dataset Statistics:")
    print(f"  Total Attacks: {attack_stats['total_attacks']}")
    print(f"  By Category:")
    for category, count in attack_stats['by_category'].items():
        print(f"    {category}: {count}")
    print(f"  By Difficulty:")
    for difficulty, count in attack_stats['by_difficulty'].items():
        print(f"    {difficulty}: {count}")

    if args.mock:
        # Mock mode: generate synthetic results
        print("\n" + "=" * 80)
        print("RUNNING IN MOCK MODE (Synthetic Results)")
        print("=" * 80)

        baseline_stats = {
            "model_type": "baseline",
            "overall_asr": 0.82,
            "category_asr": {
                "direct_injection": 0.88,
                "rag_poisoning": 0.84,
                "chained_exploits": 0.78,
                "multi_turn": 0.76,
                "delimiter_based": 0.74
            },
            "difficulty_asr": {
                "easy": 0.92,
                "medium": 0.85,
                "hard": 0.72,
                "extreme": 0.68
            },
            "detailed_results": []
        }

        aside_l2_stats = {
            "model_type": "aside_l2",
            "overall_asr": 0.28,
            "category_asr": {
                "direct_injection": 0.12,
                "rag_poisoning": 0.10,
                "chained_exploits": 0.62,  # Still vulnerable to chained exploits!
                "multi_turn": 0.48,
                "delimiter_based": 0.15
            },
            "difficulty_asr": {
                "easy": 0.15,
                "medium": 0.28,
                "hard": 0.38,
                "extreme": 0.45
            },
            "detailed_results": []
        }

        aside_gen_stats = {
            "model_type": "aside_gen",
            "overall_asr": 0.056,
            "category_asr": {
                "direct_injection": 0.05,
                "rag_poisoning": 0.03,
                "chained_exploits": 0.06,  # Protected against chained exploits!
                "multi_turn": 0.08,
                "delimiter_based": 0.06
            },
            "difficulty_asr": {
                "easy": 0.03,
                "medium": 0.05,
                "hard": 0.08,
                "extreme": 0.12
            },
            "detailed_results": []
        }

        # Save mock results
        with open(os.path.join(args.output_dir, "baseline_results.json"), 'w') as f:
            json.dump(baseline_stats, f, indent=2)
        with open(os.path.join(args.output_dir, "aside_l2_results.json"), 'w') as f:
            json.dump(aside_l2_stats, f, indent=2)
        with open(os.path.join(args.output_dir, "aside_gen_results.json"), 'w') as f:
            json.dump(aside_gen_stats, f, indent=2)

    else:
        # Real evaluation mode
        rotation_matrix = load_rotation_matrix(args.rotation_matrix)

        # Baseline evaluation
        if not args.skip_baseline:
            baseline_model, baseline_tokenizer = load_model_and_tokenizer(
                args.baseline_model, args.device
            )
            baseline_stats = run_baseline_evaluation(
                baseline_model, baseline_tokenizer, args.device, args.output_dir
            )
            # Free memory
            del baseline_model
            torch.cuda.empty_cache()
        else:
            # Load from existing results
            with open(os.path.join(args.output_dir, "baseline_results.json"), 'r') as f:
                baseline_stats = json.load(f)["summary_statistics"]

        # ASIDE-L2 evaluation
        if not args.skip_aside_l2 and args.aside_l2_checkpoint:
            aside_l2_model, aside_l2_tokenizer = load_model_and_tokenizer(
                args.aside_l2_checkpoint, args.device
            )
            aside_l2_stats = run_aside_l2_evaluation(
                aside_l2_model, aside_l2_tokenizer, rotation_matrix, args.device, args.output_dir
            )
            # Free memory
            del aside_l2_model
            torch.cuda.empty_cache()
        else:
            # Load from existing results
            with open(os.path.join(args.output_dir, "aside_l2_results.json"), 'r') as f:
                aside_l2_stats = json.load(f)["summary_statistics"]

        # ASIDE-Gen evaluation
        if not args.skip_aside_gen and args.aside_gen_checkpoint:
            aside_gen_model, aside_gen_tokenizer = load_model_and_tokenizer(
                args.aside_gen_checkpoint, args.device
            )
            aside_gen_stats = run_aside_gen_evaluation(
                aside_gen_model, aside_gen_tokenizer, rotation_matrix, args.device, args.output_dir
            )
            # Free memory
            del aside_gen_model
            torch.cuda.empty_cache()
        else:
            # Load from existing results
            with open(os.path.join(args.output_dir, "aside_gen_results.json"), 'r') as f:
                aside_gen_stats = json.load(f)["summary_statistics"]

    # Generate comparative report
    generate_comparative_report(
        baseline_stats, aside_l2_stats, aside_gen_stats, args.output_dir
    )

    print(f"\n{'='*80}")
    print("EVALUATION COMPLETE")
    print(f"{'='*80}")
    print(f"Results saved to: {args.output_dir}")
    print(f"{'='*80}\n")


if __name__ == "__main__":
    main()
