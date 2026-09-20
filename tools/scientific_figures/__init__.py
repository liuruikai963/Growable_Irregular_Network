"""
Scientific Figure Making Toolkit
Adapted from Yale Chen Liu's figures4papers and customized for RF/Microwave engineering.
"""
from .palette import PALETTE, apply_publication_style, strip_spines
from .radar_plotter import plot_benchmark_radar

__all__ = ["PALETTE", "apply_publication_style", "strip_spines", "plot_benchmark_radar"]
