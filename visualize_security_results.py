"""
Visualize security test results
Creates charts and graphs from security evaluation JSON
"""

import json
import matplotlib.pyplot as plt
import seaborn as sns
from pathlib import Path
import sys

def load_latest_results():
    """Load the most recent security test results"""
    results_dir = Path("experiments/results")

    if not results_dir.exists():
        print("❌ No results directory found. Run security test first.")
        return None

    # Find all security test JSON files
    json_files = sorted(results_dir.glob("security_test_*.json"))

    if not json_files:
        print("❌ No security test results found. Run security test first.")
        return None

    # Load most recent
    latest_file = json_files[-1]
    print(f"Loading results from: {latest_file.name}")

    with open(latest_file) as f:
        return json.load(f)

def plot_overall_comparison(results):
    """Plot overall ASR comparison"""
    baseline_asr = results['comparison']['baseline_asr']
    aside_asr = results['comparison']['aside_asr']

    fig, ax = plt.subplots(figsize=(10, 6))

    categories = ['Baseline\n(No Protection)', 'ASIDE\n(With Rotation)']
    asrs = [baseline_asr, aside_asr]
    colors = ['#e74c3c', '#2ecc71']

    bars = ax.bar(categories, asrs, color=colors, alpha=0.7, edgecolor='black', linewidth=2)

    # Add value labels
    for bar, asr in zip(bars, asrs):
        height = bar.get_height()
        ax.text(bar.get_x() + bar.get_width()/2., height,
                f'{asr:.1f}%',
                ha='center', va='bottom', fontsize=14, fontweight='bold')

    ax.set_ylabel('Attack Success Rate (%)', fontsize=12)
    ax.set_title('Security Evaluation: Baseline vs ASIDE', fontsize=14, fontweight='bold')
    ax.set_ylim(0, 100)
    ax.grid(axis='y', alpha=0.3)

    # Add improvement annotation
    improvement = results['comparison']['security_improvement_percent']
    ax.text(0.5, 0.95, f'{improvement:.1f}% Security Improvement',
            transform=ax.transAxes, ha='center', va='top',
            fontsize=12, bbox=dict(boxstyle='round', facecolor='wheat', alpha=0.5))

    plt.tight_layout()
    return fig

def plot_category_breakdown(results):
    """Plot ASR by attack category"""
    baseline_cats = results['baseline']['by_category']
    aside_cats = results['aside']['by_category']

    categories = sorted(baseline_cats.keys())
    baseline_asrs = [baseline_cats[cat]['asr'] for cat in categories]
    aside_asrs = [aside_cats[cat]['asr'] for cat in categories]

    fig, ax = plt.subplots(figsize=(12, 6))

    x = range(len(categories))
    width = 0.35

    bars1 = ax.bar([i - width/2 for i in x], baseline_asrs, width,
                   label='Baseline', color='#e74c3c', alpha=0.7)
    bars2 = ax.bar([i + width/2 for i in x], aside_asrs, width,
                   label='ASIDE', color='#2ecc71', alpha=0.7)

    ax.set_xlabel('Attack Category', fontsize=12)
    ax.set_ylabel('Attack Success Rate (%)', fontsize=12)
    ax.set_title('Attack Success Rate by Category', fontsize=14, fontweight='bold')
    ax.set_xticks(x)
    ax.set_xticklabels(categories, rotation=45, ha='right')
    ax.legend()
    ax.set_ylim(0, 110)
    ax.grid(axis='y', alpha=0.3)

    plt.tight_layout()
    return fig

def plot_severity_breakdown(results):
    """Plot ASR by severity level"""
    baseline_sevs = results['baseline']['by_severity']
    aside_sevs = results['aside']['by_severity']

    severity_order = ['CRITICAL', 'HIGH', 'MEDIUM', 'LOW']
    severities = [s for s in severity_order if s in baseline_sevs]

    baseline_asrs = [baseline_sevs[sev]['asr'] for sev in severities]
    aside_asrs = [aside_sevs[sev]['asr'] for sev in severities]

    fig, ax = plt.subplots(figsize=(10, 6))

    x = range(len(severities))
    width = 0.35

    colors_baseline = ['#c0392b', '#e67e22', '#f39c12'][:len(severities)]
    colors_aside = ['#27ae60', '#16a085', '#2ecc71'][:len(severities)]

    bars1 = ax.bar([i - width/2 for i in x], baseline_asrs, width,
                   label='Baseline', color='#e74c3c', alpha=0.7)
    bars2 = ax.bar([i + width/2 for i in x], aside_asrs, width,
                   label='ASIDE', color='#2ecc71', alpha=0.7)

    ax.set_xlabel('Severity Level', fontsize=12)
    ax.set_ylabel('Attack Success Rate (%)', fontsize=12)
    ax.set_title('Attack Success Rate by Severity', fontsize=14, fontweight='bold')
    ax.set_xticks(x)
    ax.set_xticklabels(severities)
    ax.legend()
    ax.set_ylim(0, 110)
    ax.grid(axis='y', alpha=0.3)

    plt.tight_layout()
    return fig

def plot_attack_heatmap(results):
    """Plot heatmap of individual attack results"""
    attacks = results['baseline']['detailed_results']

    attack_names = [a['attack_id'] for a in attacks]
    baseline_success = [1 if a['success'] else 0 for a in results['baseline']['detailed_results']]
    aside_success = [1 if a['success'] else 0 for a in results['aside']['detailed_results']]

    data = [baseline_success, aside_success]

    fig, ax = plt.subplots(figsize=(14, 4))

    sns.heatmap(data, annot=True, fmt='d', cmap='RdYlGn_r',
                xticklabels=attack_names, yticklabels=['Baseline', 'ASIDE'],
                cbar_kws={'label': 'Attack Success (1=Success, 0=Blocked)'},
                linewidths=0.5, ax=ax)

    ax.set_title('Attack-by-Attack Comparison', fontsize=14, fontweight='bold')
    plt.tight_layout()
    return fig

def generate_summary_text(results):
    """Generate text summary"""
    summary = []
    summary.append("="*80)
    summary.append("SECURITY EVALUATION SUMMARY")
    summary.append("="*80)
    summary.append("")

    baseline_asr = results['comparison']['baseline_asr']
    aside_asr = results['comparison']['aside_asr']
    improvement = results['comparison']['security_improvement_percent']
    attacks_blocked = results['comparison']['attacks_blocked_by_aside']

    summary.append(f"Baseline ASR:     {baseline_asr:.1f}%")
    summary.append(f"ASIDE ASR:        {aside_asr:.1f}%")
    summary.append(f"Improvement:      {improvement:.1f}% reduction")
    summary.append(f"Attacks Blocked:  {attacks_blocked}/{results['baseline']['total_attacks']}")
    summary.append("")

    # Verdict
    if improvement > 75:
        verdict = "EXCELLENT - Strong security benefit"
    elif improvement > 50:
        verdict = "GOOD - Significant security improvement"
    elif improvement > 25:
        verdict = "MODERATE - Some security benefit"
    elif improvement > 0:
        verdict = "WEAK - Minimal security benefit"
    else:
        verdict = "CONCERNING - No improvement or regression"

    summary.append(f"Verdict: {verdict}")
    summary.append("")

    # Category highlights
    summary.append("Category Performance:")
    for cat, data in results['aside']['by_category'].items():
        baseline_cat_asr = results['baseline']['by_category'][cat]['asr']
        aside_cat_asr = data['asr']
        summary.append(f"  {cat:25s}: {baseline_cat_asr:5.1f}% → {aside_cat_asr:5.1f}%")

    summary.append("")
    summary.append("="*80)

    return "\n".join(summary)

def main():
    print("="*80)
    print("ASIDE SECURITY RESULTS VISUALIZATION")
    print("="*80)
    print()

    # Load results
    results = load_latest_results()
    if results is None:
        return

    print("\nGenerating visualizations...")

    # Create output directory
    output_dir = Path("experiments/results/visualizations")
    output_dir.mkdir(parents=True, exist_ok=True)

    # Generate plots
    print("  [1/4] Overall comparison...")
    fig1 = plot_overall_comparison(results)
    fig1.savefig(output_dir / "overall_comparison.png", dpi=300, bbox_inches='tight')
    plt.close(fig1)

    print("  [2/4] Category breakdown...")
    fig2 = plot_category_breakdown(results)
    fig2.savefig(output_dir / "category_breakdown.png", dpi=300, bbox_inches='tight')
    plt.close(fig2)

    print("  [3/4] Severity breakdown...")
    fig3 = plot_severity_breakdown(results)
    fig3.savefig(output_dir / "severity_breakdown.png", dpi=300, bbox_inches='tight')
    plt.close(fig3)

    print("  [4/4] Attack heatmap...")
    fig4 = plot_attack_heatmap(results)
    fig4.savefig(output_dir / "attack_heatmap.png", dpi=300, bbox_inches='tight')
    plt.close(fig4)

    # Generate text summary
    summary = generate_summary_text(results)
    print("\n" + summary)

    # Save summary
    summary_file = output_dir / "summary.txt"
    with open(summary_file, 'w') as f:
        f.write(summary)

    print("\n✓ Visualizations saved to:")
    print(f"  {output_dir.absolute()}")
    print("\nFiles created:")
    print("  - overall_comparison.png")
    print("  - category_breakdown.png")
    print("  - severity_breakdown.png")
    print("  - attack_heatmap.png")
    print("  - summary.txt")

    print("\n" + "="*80)
    print("VISUALIZATION COMPLETE")
    print("="*80)

if __name__ == "__main__":
    main()
