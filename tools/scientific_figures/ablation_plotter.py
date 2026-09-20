"""
Ablation Study Multi-Metric Bar Plot Generator.
Follows IEEE Transactions and figures4papers publication styling.
"""
import os
import sys
import numpy as np
import matplotlib.pyplot as plt

try:
    from .palette import PALETTE, apply_publication_style, strip_spines
except (ImportError, ValueError):
    curr_dir = os.path.dirname(os.path.abspath(__file__))
    if curr_dir not in sys.path:
        sys.path.insert(0, curr_dir)
    from palette import PALETTE, apply_publication_style, strip_spines

def plot_ablation_metrics(output_path="paper_draft/figures/Fig09_Ablation_Study.png", show=False):
    """
    Generates a dual-panel publication bar chart comparing the proposed method
    against three ablation setups:
    - Ablation A: Without Physics Guidance (Blind Random Mutation)
    - Ablation B: Without CSTL Continuous Smoothing (Stepped Microstrip)
    - Ablation C: Without Lamarckian Parameter Fine-Tuning
    - Proposed: Full Synergy Framework
    """
    apply_publication_style(font_family="Times New Roman", base_fontsize=10)
    
    labels = [
        "Ablation A\n(Blind Mutation)",
        "Ablation B\n(Stepped MS)",
        "Ablation C\n(w/o Tuning)",
        "Proposed\n(Full Synergy)"
    ]
    
    # Real measured / simulated data from Section IV.D
    pae_weighted = [48.3, 62.4, 61.2, 68.08]
    pae_peak =     [54.2, 67.1, 68.5, 76.18]
    s21_loss =     [0.45, 0.38, 0.22, 0.12]
    
    x = np.arange(len(labels))
    width = 0.35
    
    fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(7.6, 3.4), gridspec_kw={'width_ratios': [1.25, 1.0]})
    
    # --- Left Panel: PAE Performance ---
    colors_weighted = [PALETTE["traditional"], PALETTE["chen_2026"], PALETTE["pablo_2024"], PALETTE["proposed"]]
    colors_peak =     ["#A6ACAF", "#E6B0AA", "#EDBB99", PALETTE["proposed_fill"]]
    
    rects1 = ax1.bar(x - width/2, pae_weighted, width, label='Weighted PAE (%)',
                     color=colors_weighted, edgecolor="#333333", linewidth=0.8, hatch='///', alpha=0.9)
    rects2 = ax1.bar(x + width/2, pae_peak, width, label='Peak PAE (%)',
                     color=colors_peak, edgecolor="#333333", linewidth=0.8, alpha=0.9)
    
    ax1.set_ylabel('Power-Added Efficiency (%)', weight='bold', color=PALETTE["text_main"])
    ax1.set_title('(a) Efficiency Degradation Under Ablations', weight='bold', fontsize=10.5, pad=10)
    ax1.set_xticks(x)
    ax1.set_xticklabels(labels, fontsize=8.5)
    ax1.set_ylim(35, 85)
    ax1.grid(axis='y', linestyle='--', alpha=0.6)
    strip_spines(ax1)
    
    # Add value annotations
    for rect in rects2:
        h = rect.get_height()
        ax1.annotate(f'{h:.1f}%',
                     xy=(rect.get_x() + rect.get_width() / 2, h),
                     xytext=(0, 3), textcoords="offset points",
                     ha='center', va='bottom', fontsize=8, weight='bold')
                     
    ax1.legend(loc='upper left', framealpha=0.9, fontsize=8.5)
    
    # --- Right Panel: Transmission Insertion Loss ---
    rects3 = ax2.bar(x, s21_loss, width=0.48,
                     color=colors_weighted, edgecolor="#333333", linewidth=0.8, alpha=0.9)
    ax2.set_ylabel('Passband Loss $|S_{21}|$ (dB)', weight='bold', color=PALETTE["text_main"])
    ax2.set_title('(b) Insertion Loss Mitigation', weight='bold', fontsize=10.5, pad=10)
    ax2.set_xticks(x)
    ax2.set_xticklabels(labels, fontsize=8.5)
    ax2.set_ylim(0, 0.55)
    ax2.grid(axis='y', linestyle='--', alpha=0.6)
    strip_spines(ax2)
    
    for rect in rects3:
        h = rect.get_height()
        ax2.annotate(f'-{h:.2f}dB',
                     xy=(rect.get_x() + rect.get_width() / 2, h),
                     xytext=(0, 3), textcoords="offset points",
                     ha='center', va='bottom', fontsize=8, weight='bold')
                     
    plt.tight_layout(pad=1.2)
    
    os.makedirs(os.path.dirname(os.path.abspath(output_path)), exist_ok=True)
    plt.savefig(output_path, dpi=300, bbox_inches="tight")
    print(f"[SUCCESS] Ablation study figure generated at: {output_path}")
    
    alt_path = os.path.join("results", "Fig09_Ablation_Study.png")
    os.makedirs("results", exist_ok=True)
    plt.savefig(alt_path, dpi=300, bbox_inches="tight")
    print(f"[SUCCESS] Copy saved to: {alt_path}")
    
    if show:
        plt.show()
    plt.close()
    return output_path

if __name__ == "__main__":
    plot_ablation_metrics()
