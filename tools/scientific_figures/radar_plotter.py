"""
Multi-Metric Radar Comparison Chart Generator for RF/Microwave Power Amplifiers.
Adapted from Yale Chen Liu's figures4papers framework with publication aesthetics.
"""
import os
import sys
import numpy as np
import matplotlib.pyplot as plt

# Handle both relative package import and standalone script execution
try:
    from .palette import PALETTE, apply_publication_style
except (ImportError, ValueError):
    # Ensure current directory is in sys.path
    curr_dir = os.path.dirname(os.path.abspath(__file__))
    if curr_dir not in sys.path:
        sys.path.insert(0, curr_dir)
    from palette import PALETTE, apply_publication_style

def plot_benchmark_radar(output_path="paper_draft/figures/Fig10_Radar_Benchmark.png", show=False):
    """
    Plots a multi-dimensional radar comparison across 5 benchmark works and This Work.
    
    Metrics:
    1. Fractional Bandwidth FBW (%)
    2. Saturated Output Power Psat (dBm)
    3. Peak Power-Added Efficiency PAE (%)
    4. In-Band Return Loss |S11| (dB)
    5. Transmission Efficiency (Low S21 loss)
    6. Supply RF Isolation |S31| (dB)
    """
    apply_publication_style(font_family="Times New Roman", base_fontsize=10)
    
    categories = [
        "Fractional BW\nFBW (%)",
        "Saturated Power\n$P_{\\mathrm{sat}}$ (dBm)",
        "Peak PAE / DE\n(%)",
        "Matching Depth\n$|S_{11}|$ (dB)",
        "Low Trans. Loss\n$|S_{21}|$ (dB)",
        "RF Isolation\n$|S_{31}|$ (dB)"
    ]
    num_vars = len(categories)
    
    # Raw Physical Data from research/对照与评价矩阵.md
    # [FBW(%), Psat(dBm), Peak PAE(%), |S11|(dB), |S21|(dB loss), |S31|(dB)]
    raw_data = {
        "This Work (Proposed)":   [66.7,  43.39, 76.18, 27.35, 0.12, 24.15],
        "Chen et al. [8] (2026)": [70.0,  41.90, 68.40, 12.00, 0.30, 10.00],
        "He et al. [9] (2026)":   [111.1, 41.80, 75.10, 14.00, 0.25, 15.00],
        "Pablo et al. [10] (2024)":[40.0, 41.60, 64.50, 11.00, 0.35, 10.00],
        "Expert Design (EFJ3)":   [54.5,  42.50, 67.50, 20.00, 0.20, 20.00],
    }
    
    # Normalization bounds: [min_val, max_val] where higher normalized value = better
    # Note: for S21 loss, lower loss is better, so we invert
    bounds = [
        (30.0, 120.0),  # FBW: 30% to 120%
        (40.0, 44.0),   # Psat: 40 dBm (10W) to 44 dBm (25W)
        (55.0, 80.0),   # PAE: 55% to 80%
        (8.0,  30.0),   # |S11|: 8 dB to 30 dB
        (0.50, 0.08),   # |S21| loss: 0.50 dB (worst) to 0.08 dB (best)
        (8.0,  28.0),   # |S31|: 8 dB to 28 dB
    ]
    
    def normalize_vector(vec):
        norm = []
        for v, (b_min, b_max) in zip(vec, bounds):
            val = (v - b_min) / (b_max - b_min)
            norm.append(np.clip(val, 0.05, 1.0))
        return norm

    # Compute angle for each axis
    angles = np.linspace(0, 2 * np.pi, num_vars, endpoint=False).tolist()
    angles += angles[:1]  # Complete loop
    
    fig, ax = plt.subplots(figsize=(6.8, 6.2), subplot_kw=dict(polar=True))
    
    # Configure polar layout
    ax.set_theta_offset(np.pi / 2)
    ax.set_theta_direction(-1)
    
    # Axis ticks & grid lines
    plt.xticks(angles[:-1], categories, size=9.5, weight="bold", color=PALETTE["text_main"])
    ax.tick_params(pad=14)
    
    ax.set_rscale('linear')
    ax.set_rticks([0.25, 0.50, 0.75, 1.0])
    ax.set_yticklabels(["25%", "50%", "75%", "100%"], color=PALETTE["text_muted"], size=8)
    ax.set_ylim(0, 1.05)
    ax.grid(color=PALETTE["grid_major"], linestyle="--", linewidth=0.7, alpha=0.7)
    ax.spines['polar'].set_color(PALETTE["axis_edge"])
    ax.spines['polar'].set_linewidth(1.0)
    
    # Plot benchmark competitors first (background context)
    competitor_styles = [
        ("Chen et al. [8] (2026)", PALETTE["chen_2026"], "--", "s", 5),
        ("He et al. [9] (2026)",   PALETTE["he_2026"],   "-.", "^", 5),
        ("Pablo et al. [10] (2024)", PALETTE["pablo_2024"], ":", "d", 4.5),
        ("Expert Design (EFJ3)",   PALETTE["expert_baseline"], "-", "o", 4.5),
    ]
    
    for name, color, ls, marker, msize in competitor_styles:
        vals = normalize_vector(raw_data[name])
        vals += vals[:1]
        ax.plot(angles, vals, color=color, linewidth=1.4, linestyle=ls,
                marker=marker, markersize=msize, label=name, alpha=0.85, zorder=3)
        ax.fill(angles, vals, color=color, alpha=0.06, zorder=2)
        
    # Plot Proposed (Hero: Front and Center)
    prop_vals = normalize_vector(raw_data["This Work (Proposed)"])
    prop_vals += prop_vals[:1]
    ax.plot(angles, prop_vals, color=PALETTE["proposed"], linewidth=2.6,
            marker="o", markersize=7, label="This Work (Integrated CSTL)",
            zorder=5)
    ax.fill(angles, prop_vals, color=PALETTE["proposed_fill"], alpha=0.22, zorder=4)
    
    # Legend
    ax.legend(loc="upper right", bbox_to_anchor=(1.28, 1.12),
              frameon=True, framealpha=0.92, facecolor="white",
              edgecolor="#D0D0D0", fontsize=8.5)
    
    # Save figure
    os.makedirs(os.path.dirname(os.path.abspath(output_path)), exist_ok=True)
    plt.savefig(output_path, dpi=300, bbox_inches="tight")
    print(f"[SUCCESS] Radar benchmark figure generated at: {output_path}")
    
    # Also save a copy to results/
    alt_path = os.path.join("results", "Fig10_Radar_Benchmark.png")
    os.makedirs("results", exist_ok=True)
    plt.savefig(alt_path, dpi=300, bbox_inches="tight")
    print(f"[SUCCESS] Copy saved to: {alt_path}")
    
    if show:
        plt.show()
    plt.close()
    return output_path

if __name__ == "__main__":
    plot_benchmark_radar()
