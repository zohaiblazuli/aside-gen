"""
Export attack database to JSON format for easy sharing and analysis.
"""

import json
import sys
from pathlib import Path

# Add src to path
sys.path.append(str(Path(__file__).parent.parent.parent))

from src.security.attack_prompts import get_all_attacks, get_attack_statistics

def export_attack_database(output_path: str):
    """Export all attacks to JSON file."""

    # Get all attacks
    attacks = get_all_attacks()
    stats = get_attack_statistics()

    # Create database structure
    database = {
        "metadata": {
            "version": "1.0",
            "description": "ASIDE Security Evaluation Attack Database",
            "total_attacks": stats["total_attacks"],
            "statistics": stats
        },
        "attacks": attacks
    }

    # Save to JSON
    with open(output_path, 'w', encoding='utf-8') as f:
        json.dump(database, f, indent=2, ensure_ascii=False)

    print(f"Attack database exported to: {output_path}")
    print(f"Total attacks: {stats['total_attacks']}")
    print(f"Categories: {list(attacks.keys())}")

if __name__ == "__main__":
    output_path = "K:/aside/data/security/injection_prompts.json"
    export_attack_database(output_path)
