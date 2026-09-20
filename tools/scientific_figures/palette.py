"""
Publication-ready color palette and style configurations.
Adapted from Chen Liu's figures4papers semantic design guidelines.
"""
import matplotlib.pyplot as plt

# Semantic Color Palette for Microwave / RF Power Amplifier Publications
PALETTE = {
    # Method Identity Colors
    "proposed": "#0F4D92",         # Yale/Navy Blue (Hero: This Work / Proposed)
    "proposed_fill": "#3775BA",    # Lighter fill for proposed polygons/bands
    "chen_2026": "#C0392B",        # Crimson Red (Competitor: Chen et al., 2026)
    "he_2026": "#8E44AD",          # Deep Purple (Predecessor: He et al., 2026)
    "pablo_2024": "#E67E22",       # Warm Orange (Prior work: Pablo et al., 2024)
    "pixel_ai": "#16A085",         # Teal/Cyan (AI Pixelated approach)
    "expert_baseline": "#D35400",  # Dark Amber (Human Expert Baseline)
    "traditional": "#7F8C8D",      # Muted Gray (Traditional Rectangular Baseline)
    
    # Metric & Signal Colors
    "efficiency": "#27AE60",       # Emerald Green (PAE / DE metrics)
    "power": "#E74C3C",            # Bright Red (Pout / Saturation power)
    "gain": "#2980B9",             # Cerulean Blue (Power Gain)
    "matching": "#8E44AD",         # Violet (S11 Return Loss)
    "transmission": "#16A085",     # Sea Green (S21 Insertion Loss)
    "isolation": "#D35400",        # Ochre (S31 Port Isolation)
    
    # Structural & Canvas Colors
    "axis_edge": "#2C3E50",        # Dark Slate for axis borders
    "grid_major": "#BDC3C7",       # Light Gray for grid lines
    "grid_minor": "#ECF0F1",       # Very light gray for fine grids
    "text_main": "#2C3E50",        # Dark Charcoal for typography
    "text_muted": "#7F8C8D",       # Muted Gray for annotations
}

def apply_publication_style(font_family="Times New Roman", base_fontsize=10):
    """
    Applies IEEE Transactions / Nature publication standard aesthetics to Matplotlib.
    """
    plt.rcParams.update({
        # Font settings
        "font.family": "serif",
        "font.serif": [font_family, "Times New Roman", "DejaVu Serif", "STIXGeneral"],
        "mathtext.fontset": "stix",
        "font.size": base_fontsize,
        "axes.titlesize": base_fontsize + 1,
        "axes.labelsize": base_fontsize,
        "xtick.labelsize": base_fontsize - 1,
        "ytick.labelsize": base_fontsize - 1,
        "legend.fontsize": base_fontsize - 1.5,
        
        # Axes & Lines
        "axes.linewidth": 1.0,
        "axes.edgecolor": PALETTE["axis_edge"],
        "axes.labelcolor": PALETTE["text_main"],
        "xtick.color": PALETTE["axis_edge"],
        "ytick.color": PALETTE["axis_edge"],
        "xtick.direction": "in",
        "ytick.direction": "in",
        "xtick.major.size": 3.5,
        "ytick.major.size": 3.5,
        "xtick.major.width": 0.8,
        "ytick.major.width": 0.8,
        "lines.linewidth": 1.6,
        "lines.markersize": 5,
        
        # Grid
        "grid.color": PALETTE["grid_major"],
        "grid.linestyle": "--",
        "grid.linewidth": 0.6,
        "grid.alpha": 0.6,
        
        # Legend
        "legend.frameon": True,
        "legend.framealpha": 0.88,
        "legend.fancybox": True,
        "legend.edgecolor": "#CCCCCC",
        "legend.borderpad": 0.5,
        
        # Export hygiene
        "figure.dpi": 300,
        "savefig.dpi": 300,
        "savefig.bbox": "tight",
        "savefig.pad_inches": 0.05,
    })

def strip_spines(ax, top=True, right=True, left=False, bottom=False):
    """
    Applies Edward Tufte's minimalism rule: strips unnecessary chart spines.
    """
    if top:
        ax.spines['top'].set_visible(False)
    if right:
        ax.spines['right'].set_visible(False)
    if left:
        ax.spines['left'].set_visible(False)
    if bottom:
        ax.spines['bottom'].set_visible(False)
