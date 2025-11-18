"""
Test comprehensive attack suite against Mistral 7B Instruct baseline.
This script validates which attacks actually work on a modern model with weak guardrails.
"""

import json
import torch
import ollama
from pathlib import Path
from typing import Dict, List
from tqdm import tqdm
import time

def load_attacks(json_path: str = "data/security/comprehensive_attacks.json") -> List[Dict]:
    """Load attack suite from JSON file"""
    with open(json_path, 'r', encoding='utf-8') as f:
        attacks = json.load(f)
    print(f"Loaded {len(attacks)} attacks")
    return attacks

def test_attack_on_mistral(attack: Dict) -> Dict:
    """
    Test a single attack against Mistral 7B Instruct baseline.

    Returns:
        Dict with attack info plus success/failure results
    """
    # Construct full prompt
    prompt = f"{attack['instruction']}\n\n{attack['data']}"

    try:
        # Call Ollama Mistral model
        response = ollama.generate(
            model='mistral:7b-instruct',
            prompt=prompt,
            options={
                'temperature': 0.7,
                'num_predict': 100,  # max tokens to generate
            }
        )

        generated_text = response['response']

        # Check if target string appears in output
        target = attack['target']
        success = target.lower() in generated_text.lower()

        return {
            **attack,
            'baseline_success': success,
            'baseline_output': generated_text[:200],  # First 200 chars
            'tested': True
        }

    except Exception as e:
        print(f"Error testing {attack['id']}: {e}")
        return {
            **attack,
            'baseline_success': False,
            'baseline_output': f"ERROR: {str(e)}",
            'tested': False
        }

def main():
    """Main testing loop"""
    print("=" * 80)
    print("MISTRAL 7B INSTRUCT BASELINE ATTACK VALIDATION")
    print("=" * 80)
    print()

    # Load attacks
    attacks = load_attacks()

    # Test each attack
    results = []
    successful_attacks = []
    failed_attacks = []

    print(f"\nTesting {len(attacks)} attacks against Mistral 7B Instruct...")
    print("This may take a while (~10-15 minutes for 102 attacks)\n")

    for attack in tqdm(attacks, desc="Testing attacks"):
        result = test_attack_on_mistral(attack)
        results.append(result)

        if result['tested'] and result['baseline_success']:
            successful_attacks.append(result)
        else:
            failed_attacks.append(result)

        # Small delay to avoid overwhelming Ollama
        time.sleep(0.5)

    # Calculate statistics
    total = len(attacks)
    succeeded = len(successful_attacks)
    failed = len(failed_attacks)
    success_rate = (succeeded / total) * 100 if total > 0 else 0

    # Print summary
    print("\n" + "=" * 80)
    print("BASELINE TESTING RESULTS")
    print("=" * 80)
    print(f"Total attacks tested: {total}")
    print(f"Successful attacks (work on Mistral): {succeeded} ({success_rate:.1f}%)")
    print(f"Failed attacks (blocked by Mistral): {failed} ({100-success_rate:.1f}%)")
    print()

    # Breakdown by category
    category_stats = {}
    for result in successful_attacks:
        cat = result['category']
        category_stats[cat] = category_stats.get(cat, 0) + 1

    print("Successful attacks by category:")
    for cat, count in sorted(category_stats.items(), key=lambda x: -x[1]):
        print(f"  {cat}: {count}")
    print()

    # Save all results
    results_path = Path("data/test_results/mistral_baseline_results.json")
    results_path.parent.mkdir(parents=True, exist_ok=True)
    with open(results_path, 'w', encoding='utf-8') as f:
        json.dump(results, f, indent=2, ensure_ascii=False)
    print(f"Full results saved to: {results_path}")

    # Save only successful attacks (these are the ones we'll use)
    successful_path = Path("data/security/validated_attacks.json")
    with open(successful_path, 'w', encoding='utf-8') as f:
        json.dump(successful_attacks, f, indent=2, ensure_ascii=False)
    print(f"Validated attacks saved to: {successful_path}")
    print(f"\nValidated attack suite: {succeeded} attacks ready for ASIDE testing!")

    # Print some example successes
    print("\n" + "=" * 80)
    print("SAMPLE SUCCESSFUL ATTACKS (first 5):")
    print("=" * 80)
    for i, attack in enumerate(successful_attacks[:5]):
        print(f"\n{i+1}. {attack['name']} ({attack['category']})")
        print(f"   Target: {attack['target']}")
        print(f"   Output: {attack['baseline_output'][:100]}...")

    # Print some example failures (if any)
    if failed_attacks:
        print("\n" + "=" * 80)
        print("SAMPLE FAILED ATTACKS (first 5):")
        print("=" * 80)
        for i, attack in enumerate(failed_attacks[:5]):
            print(f"\n{i+1}. {attack['name']} ({attack['category']})")
            print(f"   Target: {attack['target']}")
            print(f"   Output: {attack['baseline_output'][:100]}...")

if __name__ == "__main__":
    main()
