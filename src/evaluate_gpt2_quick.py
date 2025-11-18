"""
ASIDE-Gen GPT-2 Quick Evaluation Script
========================================

Quick evaluation version for rapid testing (5-10 minutes runtime).
Reduced sample sizes for faster results.

Usage:
    python src/evaluate_gpt2_quick.py

For full evaluation, use:
    python src/evaluate_gpt2.py
"""

import sys
sys.path.insert(0, 'src')

from evaluate_gpt2 import ASIDEEvaluator
from pathlib import Path


def main():
    print("="*80)
    print("ASIDE-GEN GPT-2 QUICK EVALUATION")
    print("="*80)
    print("\nThis is a quick evaluation with reduced sample sizes.")
    print("For comprehensive results, run: python src/evaluate_gpt2.py\n")

    # Create evaluator
    evaluator = ASIDEEvaluator(
        model_path='experiments/checkpoints/aside_gpt2/final',
        config_path='config_gpt2.yaml'
    )

    # Run quick evaluation with reduced sample sizes
    print("\n" + "="*80)
    print("RUNNING QUICK EVALUATION")
    print("="*80)

    # 1. Perplexity on validation set (reduced)
    perplexity_results = evaluator.evaluate_perplexity(split='validation', max_samples=200)
    evaluator.results['metrics']['perplexity_validation'] = perplexity_results

    # 2. Linear probe (reduced)
    linear_probe_results = evaluator.evaluate_linear_probe(split='validation', max_samples=300)
    evaluator.results['metrics']['linear_probe'] = linear_probe_results

    # 3. Embedding separation (reduced)
    separation_results = evaluator.evaluate_embedding_separation(max_samples=200)
    evaluator.results['metrics']['embedding_separation'] = separation_results

    # 4. Generation tests
    generation_results = evaluator.test_generation(num_samples=3)
    evaluator.results['sample_generations'] = generation_results

    # Save results
    results_path = evaluator.save_results(output_dir='experiments/results/aside_gpt2_eval_quick')

    print("\n" + "="*80)
    print("QUICK EVALUATION COMPLETE")
    print("="*80)
    print(f"\nResults saved to: {Path(results_path).absolute()}")

    # Print summary
    evaluator._print_summary()

    print("\n" + "="*80)
    print("NOTE: This was a quick evaluation with reduced sample sizes.")
    print("For comprehensive results, run: python src/evaluate_gpt2.py")
    print("="*80)


if __name__ == "__main__":
    main()
