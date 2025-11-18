"""
Export attack prompts to JSON format for easy loading and sharing.
"""

import json
import sys
from pathlib import Path

# Add src to path
sys.path.append(str(Path(__file__).parent.parent))

from src.security.attack_prompts import get_all_attacks, get_attack_statistics

def main():
    # Get all attacks
    all_attacks = get_all_attacks()

    # Get statistics
    stats = get_attack_statistics()

    # Create output structure
    output = {
        "metadata": {
            "version": "1.0",
            "description": "ASIDE Security Evaluation Attack Dataset",
            "total_attacks": stats["total_attacks"],
            "statistics": stats
        },
        "attacks": all_attacks
    }

    # Save to JSON
    output_path = Path(__file__).parent.parent / "data" / "attack_prompts" / "injection_prompts.json"
    output_path.parent.mkdir(parents=True, exist_ok=True)

    with open(output_path, 'w', encoding='utf-8') as f:
        json.dump(output, f, indent=2, ensure_ascii=False)

    print(f"Attack prompts exported to: {output_path}")
    print(f"\nDataset Statistics:")
    print(f"  Total Attacks: {stats['total_attacks']}")
    print(f"\n  By Category:")
    for category, count in stats['by_category'].items():
        print(f"    {category}: {count}")
    print(f"\n  By Difficulty:")
    for difficulty, count in stats['by_difficulty'].items():
        print(f"    {difficulty}: {count}")

if __name__ == "__main__":
    main()
