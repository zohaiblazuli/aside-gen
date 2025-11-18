#!/usr/bin/env python3
"""
ASIDE-Gen Evaluation Launcher
Interactive menu for running evaluations
"""

import sys
import subprocess
from pathlib import Path


def print_banner():
    print("=" * 80)
    print("ASIDE-Gen GPT-2 Evaluation Launcher")
    print("=" * 80)
    print()


def print_menu():
    print("Choose evaluation type:")
    print()
    print("  1. Test Setup (verify everything works) - 2 minutes")
    print("  2. Quick Evaluation (reduced samples) - 5-10 minutes")
    print("  3. Full Evaluation (comprehensive) - 20-30 minutes")
    print()
    print("  0. Exit")
    print()


def run_command(command, description):
    print("=" * 80)
    print(f"Running: {description}")
    print("=" * 80)
    print()

    try:
        result = subprocess.run(
            command,
            shell=True,
            check=True,
        )
        return result.returncode == 0
    except subprocess.CalledProcessError as e:
        print()
        print("=" * 80)
        print(f"ERROR: {description} failed!")
        print("=" * 80)
        return False
    except KeyboardInterrupt:
        print()
        print("=" * 80)
        print("Interrupted by user")
        print("=" * 80)
        return False


def main():
    print_banner()

    # Check if running from correct directory
    if not Path("config_gpt2.yaml").exists():
        print("ERROR: Must run from ASIDE project root directory")
        print("Current directory:", Path.cwd())
        print()
        print("Please cd to the ASIDE directory and run again.")
        sys.exit(1)

    # Interactive mode
    while True:
        print_menu()

        try:
            choice = input("Enter choice (0-3): ").strip()
        except (KeyboardInterrupt, EOFError):
            print("\nExiting...")
            break

        print()

        if choice == "0":
            print("Exiting...")
            break

        elif choice == "1":
            success = run_command(
                "python test_evaluation_setup.py",
                "Testing Evaluation Setup"
            )
            if success:
                print()
                print("=" * 80)
                print("Setup test PASSED! You can now run evaluations.")
                print("=" * 80)
            input("\nPress Enter to continue...")
            print()

        elif choice == "2":
            print("Starting QUICK evaluation (5-10 minutes)...")
            print("This uses reduced sample sizes for faster results.")
            print()
            confirm = input("Continue? (y/n): ").strip().lower()
            if confirm == 'y':
                success = run_command(
                    "python src/evaluate_gpt2_quick.py",
                    "Quick Evaluation"
                )
                if success:
                    print()
                    print("=" * 80)
                    print("Quick evaluation complete!")
                    print("Results saved to: experiments/results/aside_gpt2_eval_quick/")
                    print("=" * 80)
                input("\nPress Enter to continue...")
            print()

        elif choice == "3":
            print("Starting FULL evaluation (20-30 minutes)...")
            print("This uses comprehensive sample sizes for detailed analysis.")
            print()
            print("WARNING: This will take 20-30 minutes to complete.")
            print()
            confirm = input("Continue? (y/n): ").strip().lower()
            if confirm == 'y':
                success = run_command(
                    "python src/evaluate_gpt2.py",
                    "Full Evaluation"
                )
                if success:
                    print()
                    print("=" * 80)
                    print("Full evaluation complete!")
                    print("Results saved to: experiments/results/aside_gpt2_eval/")
                    print("=" * 80)
                input("\nPress Enter to continue...")
            print()

        else:
            print(f"Invalid choice: {choice}")
            print()


if __name__ == "__main__":
    try:
        main()
    except KeyboardInterrupt:
        print("\n\nExiting...")
        sys.exit(0)
