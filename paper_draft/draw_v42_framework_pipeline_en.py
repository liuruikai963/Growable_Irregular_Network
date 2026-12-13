# -*- coding: utf-8 -*-
"""
生成英文横向紧凑版图 2（总体框架流程图，仅用于英文版对照预览，不覆盖中文版）：
- 完全复刻中文横向版图 2 的构图、坐标、宽高比 (~1.43) 与配色风格；
- 采用 IEEE MWTL 地道英文术语与紧凑字号。
"""
import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.patches import FancyArrowPatch, FancyBboxPatch, Polygon

plt.rcParams.update(
    {
        "font.family": "sans-serif",
        "font.sans-serif": ["Arial", "DejaVu Sans"],
        "axes.unicode_minus": False,
    }
)


def draw_box(
    ax,
    x,
    y,
    w,
    h,
    text,
    fc="#ffffff",
    ec="#1e293b",
    lw=1.35,
    fontsize=9.8,
    bold=False,
    text_color="#0f172a",
    radius=1.1,
    zorder=4,
):
    box = FancyBboxPatch(
        (x, y),
        w,
        h,
        boxstyle=f"round,pad=0.15,rounding_size={radius}",
        facecolor=fc,
        edgecolor=ec,
        linewidth=lw,
        zorder=zorder,
    )
    ax.add_patch(box)
    ax.text(
        x + w / 2,
        y + h / 2,
        text,
        ha="center",
        va="center",
        fontsize=fontsize,
        fontweight="bold" if bold else "normal",
        color=text_color,
        linespacing=1.26,
        zorder=zorder + 1,
    )
    return box


def draw_diamond(ax, cx, cy, hw, hh, text, fc="#fef3c7", ec="#b45309", lw=1.4, fontsize=9.8):
    pts = [(cx, cy + hh), (cx + hw, cy), (cx, cy - hh), (cx - hw, cy)]
    poly = Polygon(pts, closed=True, facecolor=fc, edgecolor=ec, linewidth=lw, zorder=5)
    ax.add_patch(poly)
    ax.text(
        cx,
        cy,
        text,
        ha="center",
        va="center",
        fontsize=fontsize,
        fontweight="bold",
        color="#78350f",
        zorder=6,
    )


def draw_pill(ax, cx, cy, text, fc="#16a34a", fontsize=8.8):
    ax.text(
        cx,
        cy,
        text,
        ha="center",
        va="center",
        fontsize=fontsize,
        fontweight="bold",
        color="#ffffff",
        bbox=dict(boxstyle="round,pad=0.25,rounding_size=0.6", facecolor=fc, edgecolor="none"),
        zorder=8,
    )


def draw_arrow(ax, x1, y1, x2, y2, color="#1e293b", lw=1.45, ls="-", ms=12, zorder=6):
    arr = FancyArrowPatch(
        (x1, y1),
        (x2, y2),
        arrowstyle="-|>",
        mutation_scale=ms,
        color=color,
        linewidth=lw,
        linestyle=ls,
        shrinkA=0.0,
        shrinkB=0.0,
        zorder=zorder,
    )
    ax.add_patch(arr)


def draw_polyline_arrow(ax, pts, color="#1e293b", lw=1.45, ls="-", ms=12, zorder=6):
    if len(pts) > 2:
        xs, ys = zip(*pts[:-1])
        ax.plot(xs, ys, color=color, linewidth=lw, linestyle=ls, solid_capstyle="round", zorder=zorder)
    draw_arrow(ax, pts[-2][0], pts[-2][1], pts[-1][0], pts[-1][1], color=color, lw=lw, ls=ls, ms=ms, zorder=zorder)


def main():
    fig, ax = plt.subplots(figsize=(9.6, 6.7), dpi=300)
    ax.set_xlim(0, 100)
    ax.set_ylim(0, 70)
    ax.axis("off")
    fig.patch.set_facecolor("#ffffff")

    # ==========================================================================
    # 左上区 · Stage I: Modeling & Targets (x: 1.5..30.5, y: 24.5..68.0)
    # ==========================================================================
    ax.add_patch(
        FancyBboxPatch(
            (1.5, 24.5),
            29.0,
            43.5,
            boxstyle="round,pad=0.15,rounding_size=1.3",
            facecolor="#fdf8f3",
            edgecolor="#8c7a6b",
            lw=1.3,
            ls="--",
            zorder=1,
        )
    )
    ax.text(3.2, 65.2, "Stage I: Modeling & Targets", fontsize=11.0, fontweight="bold", color="#4a3728", va="center")

    draw_box(
        ax,
        3.0,
        49.0,
        26.0,
        11.2,
        "Fixed Interfaces &\nLumped Skeleton\nBipartite Init. $\\mathcal{G}_0$",
        fc="#ffffff",
        ec="#4a3728",
        fontsize=9.0,
    )
    draw_box(
        ax,
        3.0,
        30.5,
        26.0,
        11.2,
        "Source / Load-Pull\nat Ref. Planes\nTarget Sets $\\mathcal{R}_m$",
        fc="#ffffff",
        ec="#4a3728",
        fontsize=9.0,
    )
    draw_arrow(ax, 16.0, 49.0, 16.0, 41.9, color="#4a3728")

    # Stage I -> Stage II top-left box
    draw_polyline_arrow(ax, [(28.6, 36.1), (32.2, 36.1), (32.2, 55.2), (35.8, 55.2)], color="#1e293b")

    # ==========================================================================
    # 右上区 · Stage II: Parallel Passive Growth (Core)
    # ==========================================================================
    ax.add_patch(
        FancyBboxPatch(
            (33.5, 24.5),
            65.0,
            43.5,
            boxstyle="round,pad=0.15,rounding_size=1.3",
            facecolor="#f0f6ff",
            edgecolor="#3b6fd8",
            lw=1.4,
            ls="--",
            zorder=1,
        )
    )
    ax.text(35.3, 65.2, "Stage II: Parallel Passive Growth (Core)", fontsize=11.0, fontweight="bold", color="#1e40af", va="center")
    ax.text(97.0, 65.2, "Input & Output Decoupled", fontsize=9.2, color="#475569", ha="right", va="center")

    # Left column: analytical pre-pruning
    draw_box(ax, 36.0, 51.2, 26.5, 8.0, "Extract 2-Port $[S]$-Params", fc="#ffffff", ec="#1e3a8a", fontsize=9.8)
    draw_box(ax, 36.0, 40.0, 26.5, 8.2, "Analytical Mapping via (2)\nMulti-Freq. Ref. Impedance", fc="#ffffff", ec="#1e3a8a", fontsize=9.6)
    draw_box(ax, 36.0, 28.8, 26.5, 8.2, "Directional & Bottleneck\nPruning (Discard Divergent)", fc="#ecfdf5", ec="#15803d", lw=1.45, fontsize=9.1, bold=True, text_color="#166534")

    draw_arrow(ax, 49.25, 51.2, 49.25, 48.4, color="#1e3a8a")
    draw_arrow(ax, 49.25, 40.0, 49.25, 37.2, color="#1e3a8a")

    # Pruning -> Right column ADS verification
    draw_polyline_arrow(ax, [(62.5, 32.9), (65.8, 32.9), (65.8, 55.2), (69.0, 55.2)], color="#15803d", lw=1.55)

    # Right column: verification & evolution
    draw_box(
        ax,
        69.2,
        50.8,
        27.0,
        8.8,
        "Full-Network ADS Verification\n(DC / Isolation / $\\max_m d_m$)",
        fc="#ffffff",
        ec="#1e293b",
        fontsize=9.5,
    )
    draw_box(
        ax,
        69.2,
        40.2,
        27.0,
        7.6,
        "Select Top Routes ($\\leq 3$)",
        fc="#ffffff",
        ec="#1e293b",
        fontsize=9.8,
        bold=True,
    )
    draw_arrow(ax, 82.7, 50.8, 82.7, 48.0, color="#1e293b")

    # Decision diamond
    dcx, dcy, dhw, dhh = 82.7, 31.6, 10.6, 5.2
    draw_diamond(ax, dcx, dcy, dhw, dhh, "Targets Met?", fontsize=9.6)
    draw_arrow(ax, 82.7, 40.2, 82.7, dcy + dhh + 0.1, color="#1e293b")

    # No branch -> loop back
    draw_polyline_arrow(
        ax,
        [(dcx + dhw, dcy), (97.3, dcy), (97.3, 61.6), (49.25, 61.6), (49.25, 59.4)],
        color="#c2410c",
        lw=1.45,
    )
    draw_pill(ax, 95.2, 35.6, "No", fc="#ea580c", fontsize=8.8)

    # ==========================================================================
    # 底部通栏 · Stage III: Active Joint Optimization & Verification
    # ==========================================================================
    ax.add_patch(
        FancyBboxPatch(
            (1.5, 2.0),
            97.0,
            18.0,
            boxstyle="round,pad=0.15,rounding_size=1.3",
            facecolor="#f2faf5",
            edgecolor="#2f855a",
            lw=1.35,
            ls="--",
            zorder=1,
        )
    )
    ax.text(36.2, 17.4, "Stage III: Active Joint Optimization & Verification", fontsize=11.0, fontweight="bold", color="#166534", va="center")

    draw_box(
        ax,
        3.6,
        4.2,
        27.5,
        10.2,
        "Merge Both Topologies &\nCGH40010F Nonlinear Model",
        fc="#ffffff",
        ec="#166534",
        fontsize=9.6,
    )
    draw_box(
        ax,
        36.2,
        4.2,
        27.5,
        10.2,
        "CMA-ES Driven HB\nJoint Sizing Refinement",
        fc="#fef9e7",
        ec="#1e293b",
        lw=1.45,
        fontsize=9.8,
        bold=True,
    )
    draw_box(
        ax,
        68.8,
        4.2,
        27.5,
        10.2,
        "ADS Momentum–HB\nEM–Circuit Co-Simulation",
        fc="#ffffff",
        ec="#1e293b",
        lw=1.45,
        fontsize=9.8,
        bold=True,
    )
    draw_arrow(ax, 31.1, 9.3, 36.0, 9.3, color="#1e293b", lw=1.55)
    draw_arrow(ax, 63.7, 9.3, 68.6, 9.3, color="#1e293b", lw=1.55)

    # Yes branch -> Stage III first box
    draw_polyline_arrow(
        ax,
        [(dcx, dcy - dhh), (dcx, 22.3), (17.35, 22.3), (17.35, 14.6)],
        color="#15803d",
        lw=1.6,
    )
    draw_pill(ax, dcx + 3.8, 24.4, "Yes", fc="#16a34a", fontsize=8.8)

    out_path = "paper_draft/zh/figures/Fig_V41_Framework_Pipeline_EN.png"
    fig.savefig(out_path, dpi=300, bbox_inches="tight", pad_inches=0.06)
    plt.close(fig)
    print("Generated EN compact horizontal Fig 2:", out_path)


if __name__ == "__main__":
    main()
