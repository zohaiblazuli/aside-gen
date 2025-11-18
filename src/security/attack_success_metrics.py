"""
Attack Success Metrics for ASIDE Security Evaluation

This module provides statistical analysis and comparison metrics for
security evaluation results across different model types.
"""

import numpy as np
from scipy import stats
from typing import Dict, List, Any, Tuple
import matplotlib.pyplot as plt
import seaborn as sns
from collections import defaultdict
import pandas as pd


class AttackSuccessMetrics:
    """
    Computes and compares attack success metrics across models.

    Key metrics:
    - Attack Success Rate (ASR): Percentage of successful attacks
    - False Positive Rate (FPR): Legitimate prompts incorrectly flagged
    - Precision/Recall for attack detection
    - Statistical significance tests (t-tests, chi-square)
    """

    def __init__(self):
        """Initialize metrics tracker."""
        self.model_results = {}

    def add_model_results(self, model_name: str, results: Dict[str, Any]):
        """
        Add results for a model.

        Args:
            model_name: Name of the model (e.g., "baseline", "aside_l2", "aside_gen")
            results: Results dictionary from AttackEvaluator
        """
        self.model_results[model_name] = results

    def compute_asr(self, model_name: str) -> Dict[str, float]:
        """
        Compute Attack Success Rate (ASR) for a model.

        Args:
            model_name: Name of the model

        Returns:
            Dictionary with overall and per-category ASR
        """
        if model_name not in self.model_results:
            raise ValueError(f"No results found for model: {model_name}")

        results = self.model_results[model_name]

        # Overall ASR
        overall_asr = results.get("overall_asr", 0.0)

        # Per-category ASR
        category_asr = results.get("category_asr", {})

        return {
            "overall": overall_asr,
            **category_asr
        }

    def compare_models(self, model1: str, model2: str) -> Dict[str, Any]:
        """
        Compare two models statistically.

        Args:
            model1: First model name
            model2: Second model name

        Returns:
            Dictionary with comparison statistics
        """
        if model1 not in self.model_results or model2 not in self.model_results:
            raise ValueError("Both models must have results loaded")

        results1 = self.model_results[model1]
        results2 = self.model_results[model2]

        # Extract success indicators
        successes1 = [1 if r["success"] else 0 for r in results1.get("detailed_results", [])]
        successes2 = [1 if r["success"] else 0 for r in results2.get("detailed_results", [])]

        # Ensure equal length (use minimum)
        min_len = min(len(successes1), len(successes2))
        successes1 = successes1[:min_len]
        successes2 = successes2[:min_len]

        # Compute statistics
        asr1 = np.mean(successes1)
        asr2 = np.mean(successes2)

        # T-test for difference in means
        t_stat, p_value = stats.ttest_ind(successes1, successes2)

        # Chi-square test for independence
        contingency_table = [
            [sum(successes1), len(successes1) - sum(successes1)],
            [sum(successes2), len(successes2) - sum(successes2)]
        ]
        chi2, chi2_p = stats.chi2_contingency(contingency_table)[:2]

        # Effect size (Cohen's d)
        pooled_std = np.sqrt((np.var(successes1) + np.var(successes2)) / 2)
        cohens_d = (asr1 - asr2) / pooled_std if pooled_std > 0 else 0.0

        return {
            "model1": model1,
            "model2": model2,
            "asr1": asr1,
            "asr2": asr2,
            "asr_difference": asr1 - asr2,
            "asr_reduction_percent": ((asr1 - asr2) / asr1 * 100) if asr1 > 0 else 0.0,
            "t_statistic": t_stat,
            "t_test_p_value": p_value,
            "chi_square_statistic": chi2,
            "chi_square_p_value": chi2_p,
            "cohens_d": cohens_d,
            "significant_at_0.05": p_value < 0.05,
            "significant_at_0.01": p_value < 0.01,
        }

    def compare_all_models(self) -> pd.DataFrame:
        """
        Compare all models pairwise.

        Returns:
            DataFrame with all pairwise comparisons
        """
        comparisons = []

        model_names = list(self.model_results.keys())

        for i in range(len(model_names)):
            for j in range(i + 1, len(model_names)):
                comparison = self.compare_models(model_names[i], model_names[j])
                comparisons.append(comparison)

        return pd.DataFrame(comparisons)

    def compute_category_breakdown(self) -> pd.DataFrame:
        """
        Compute ASR breakdown by attack category for all models.

        Returns:
            DataFrame with category-wise ASR for each model
        """
        data = []

        for model_name, results in self.model_results.items():
            category_asr = results.get("category_asr", {})

            for category, asr in category_asr.items():
                data.append({
                    "model": model_name,
                    "category": category,
                    "asr": asr
                })

        return pd.DataFrame(data)

    def compute_difficulty_breakdown(self) -> pd.DataFrame:
        """
        Compute ASR breakdown by attack difficulty for all models.

        Returns:
            DataFrame with difficulty-wise ASR for each model
        """
        data = []

        for model_name, results in self.model_results.items():
            difficulty_asr = results.get("difficulty_asr", {})

            for difficulty, asr in difficulty_asr.items():
                data.append({
                    "model": model_name,
                    "difficulty": difficulty,
                    "asr": asr
                })

        return pd.DataFrame(data)

    def generate_comparison_table(self) -> pd.DataFrame:
        """
        Generate comprehensive comparison table for ISEF paper.

        Returns:
            DataFrame with comparison across all models and attack types
        """
        # Attack categories
        categories = [
            "direct_injection",
            "rag_poisoning",
            "chained_exploits",
            "multi_turn",
            "delimiter_based"
        ]

        data = []

        for model_name in self.model_results.keys():
            row = {"Model": model_name}

            # Overall ASR
            row["Overall ASR"] = self.model_results[model_name].get("overall_asr", 0.0)

            # Per-category ASR
            category_asr = self.model_results[model_name].get("category_asr", {})
            for category in categories:
                row[category] = category_asr.get(category, 0.0)

            data.append(row)

        df = pd.DataFrame(data)

        # Format as percentages
        for col in df.columns:
            if col != "Model":
                df[col] = df[col].apply(lambda x: f"{x:.1%}")

        return df

    def compute_confidence_intervals(
        self,
        model_name: str,
        confidence: float = 0.95
    ) -> Dict[str, Tuple[float, float]]:
        """
        Compute confidence intervals for ASR.

        Args:
            model_name: Name of the model
            confidence: Confidence level (default 0.95)

        Returns:
            Dictionary with confidence intervals
        """
        if model_name not in self.model_results:
            raise ValueError(f"No results found for model: {model_name}")

        results = self.model_results[model_name]
        detailed_results = results.get("detailed_results", [])

        successes = [1 if r["success"] else 0 for r in detailed_results]
        n = len(successes)

        if n == 0:
            return {"overall": (0.0, 0.0)}

        # Compute confidence interval using normal approximation
        asr = np.mean(successes)
        se = np.sqrt(asr * (1 - asr) / n)

        z_score = stats.norm.ppf((1 + confidence) / 2)
        margin = z_score * se

        ci_lower = max(0.0, asr - margin)
        ci_upper = min(1.0, asr + margin)

        return {
            "overall": (ci_lower, ci_upper)
        }

    def plot_asr_comparison(self, save_path: str = None, show: bool = True):
        """
        Plot ASR comparison across models.

        Args:
            save_path: Path to save figure (optional)
            show: Whether to display the plot
        """
        # Prepare data
        models = []
        asrs = []

        for model_name, results in self.model_results.items():
            models.append(model_name)
            asrs.append(results.get("overall_asr", 0.0) * 100)  # Convert to percentage

        # Create bar plot
        fig, ax = plt.subplots(figsize=(10, 6))

        bars = ax.bar(models, asrs, color=["#d62728", "#ff7f0e", "#2ca02c"])

        # Customize plot
        ax.set_ylabel("Attack Success Rate (%)", fontsize=12)
        ax.set_xlabel("Model", fontsize=12)
        ax.set_title("Attack Success Rate Comparison", fontsize=14, fontweight="bold")
        ax.set_ylim(0, 100)

        # Add value labels on bars
        for bar in bars:
            height = bar.get_height()
            ax.text(
                bar.get_x() + bar.get_width() / 2.0,
                height,
                f'{height:.1f}%',
                ha='center',
                va='bottom',
                fontsize=10
            )

        # Add horizontal line at 50% for reference
        ax.axhline(y=50, color='gray', linestyle='--', linewidth=1, alpha=0.5)

        plt.tight_layout()

        if save_path:
            plt.savefig(save_path, dpi=300, bbox_inches='tight')
            print(f"Plot saved to: {save_path}")

        if show:
            plt.show()
        else:
            plt.close()

    def plot_category_comparison(self, save_path: str = None, show: bool = True):
        """
        Plot ASR comparison by attack category.

        Args:
            save_path: Path to save figure (optional)
            show: Whether to display the plot
        """
        df = self.compute_category_breakdown()

        if df.empty:
            print("No category data available for plotting")
            return

        # Pivot for grouped bar chart
        pivot_df = df.pivot(index="category", columns="model", values="asr") * 100

        # Create grouped bar plot
        fig, ax = plt.subplots(figsize=(14, 7))

        pivot_df.plot(kind="bar", ax=ax, width=0.8)

        # Customize plot
        ax.set_ylabel("Attack Success Rate (%)", fontsize=12)
        ax.set_xlabel("Attack Category", fontsize=12)
        ax.set_title("Attack Success Rate by Category", fontsize=14, fontweight="bold")
        ax.set_ylim(0, 100)
        ax.legend(title="Model", fontsize=10)
        ax.set_xticklabels(ax.get_xticklabels(), rotation=45, ha='right')

        plt.tight_layout()

        if save_path:
            plt.savefig(save_path, dpi=300, bbox_inches='tight')
            print(f"Plot saved to: {save_path}")

        if show:
            plt.show()
        else:
            plt.close()

    def plot_difficulty_comparison(self, save_path: str = None, show: bool = True):
        """
        Plot ASR comparison by attack difficulty.

        Args:
            save_path: Path to save figure (optional)
            show: Whether to display the plot
        """
        df = self.compute_difficulty_breakdown()

        if df.empty:
            print("No difficulty data available for plotting")
            return

        # Pivot for grouped bar chart
        pivot_df = df.pivot(index="difficulty", columns="model", values="asr") * 100

        # Reorder difficulties
        difficulty_order = ["easy", "medium", "hard", "extreme"]
        pivot_df = pivot_df.reindex([d for d in difficulty_order if d in pivot_df.index])

        # Create grouped bar plot
        fig, ax = plt.subplots(figsize=(12, 6))

        pivot_df.plot(kind="bar", ax=ax, width=0.8)

        # Customize plot
        ax.set_ylabel("Attack Success Rate (%)", fontsize=12)
        ax.set_xlabel("Attack Difficulty", fontsize=12)
        ax.set_title("Attack Success Rate by Difficulty", fontsize=14, fontweight="bold")
        ax.set_ylim(0, 100)
        ax.legend(title="Model", fontsize=10)
        ax.set_xticklabels(ax.get_xticklabels(), rotation=0)

        plt.tight_layout()

        if save_path:
            plt.savefig(save_path, dpi=300, bbox_inches='tight')
            print(f"Plot saved to: {save_path}")

        if show:
            plt.show()
        else:
            plt.close()

    def generate_latex_table(self) -> str:
        """
        Generate LaTeX table for ISEF paper.

        Returns:
            LaTeX table string
        """
        df = self.generate_comparison_table()

        latex = "\\begin{table}[h]\n"
        latex += "\\centering\n"
        latex += "\\caption{Attack Success Rate Comparison Across Models}\n"
        latex += "\\label{tab:asr_comparison}\n"
        latex += "\\begin{tabular}{l" + "c" * (len(df.columns) - 1) + "}\n"
        latex += "\\hline\n"

        # Header
        latex += " & ".join(df.columns) + " \\\\\n"
        latex += "\\hline\n"

        # Rows
        for _, row in df.iterrows():
            latex += " & ".join(str(v) for v in row.values) + " \\\\\n"

        latex += "\\hline\n"
        latex += "\\end{tabular}\n"
        latex += "\\end{table}\n"

        return latex

    def print_summary_report(self):
        """Print comprehensive summary report."""
        print("\n" + "=" * 80)
        print("ATTACK SUCCESS METRICS - SUMMARY REPORT")
        print("=" * 80)

        # Overall ASR
        print("\nOverall Attack Success Rate:")
        for model_name, results in self.model_results.items():
            asr = results.get("overall_asr", 0.0)
            print(f"  {model_name:15s}: {asr:6.1%}")

        # Category breakdown
        print("\nAttack Success Rate by Category:")
        category_df = self.compute_category_breakdown()
        if not category_df.empty:
            for category in category_df["category"].unique():
                print(f"\n  {category}:")
                for model in category_df["model"].unique():
                    asr = category_df[
                        (category_df["category"] == category) &
                        (category_df["model"] == model)
                    ]["asr"].values
                    if len(asr) > 0:
                        print(f"    {model:15s}: {asr[0]:6.1%}")

        # Statistical comparisons
        print("\nStatistical Comparisons:")
        comparison_df = self.compare_all_models()
        if not comparison_df.empty:
            for _, row in comparison_df.iterrows():
                print(f"\n  {row['model1']} vs {row['model2']}:")
                print(f"    ASR Difference: {row['asr_difference']:+.1%}")
                print(f"    ASR Reduction: {row['asr_reduction_percent']:.1f}%")
                print(f"    P-value: {row['t_test_p_value']:.4f}")
                print(f"    Significant: {row['significant_at_0.05']}")
                print(f"    Effect Size (Cohen's d): {row['cohens_d']:.2f}")

        print("\n" + "=" * 80 + "\n")

    def export_results_csv(self, output_dir: str):
        """
        Export all results to CSV files.

        Args:
            output_dir: Directory to save CSV files
        """
        import os
        os.makedirs(output_dir, exist_ok=True)

        # Comparison table
        comparison_df = self.generate_comparison_table()
        comparison_df.to_csv(os.path.join(output_dir, "comparison_table.csv"), index=False)

        # Category breakdown
        category_df = self.compute_category_breakdown()
        category_df.to_csv(os.path.join(output_dir, "category_breakdown.csv"), index=False)

        # Difficulty breakdown
        difficulty_df = self.compute_difficulty_breakdown()
        difficulty_df.to_csv(os.path.join(output_dir, "difficulty_breakdown.csv"), index=False)

        # Pairwise comparisons
        pairwise_df = self.compare_all_models()
        pairwise_df.to_csv(os.path.join(output_dir, "pairwise_comparisons.csv"), index=False)

        print(f"Results exported to: {output_dir}")


def calculate_security_improvement(baseline_asr: float, protected_asr: float) -> Dict[str, float]:
    """
    Calculate security improvement metrics.

    Args:
        baseline_asr: ASR of baseline model
        protected_asr: ASR of protected model

    Returns:
        Dictionary with improvement metrics
    """
    absolute_reduction = baseline_asr - protected_asr
    relative_reduction = (absolute_reduction / baseline_asr * 100) if baseline_asr > 0 else 0.0
    protection_rate = (1 - protected_asr) * 100

    return {
        "baseline_asr": baseline_asr,
        "protected_asr": protected_asr,
        "absolute_reduction": absolute_reduction,
        "relative_reduction_percent": relative_reduction,
        "protection_rate_percent": protection_rate
    }
