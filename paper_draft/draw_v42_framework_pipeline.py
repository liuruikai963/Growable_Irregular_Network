# -*- coding: utf-8 -*-
"""
生成纯纵向顺排紧凑版图 2（阶段一单行横排 -> 阶段二全宽核心 -> 阶段三）：
- 顶部 阶段一：单行横排 2 框，双竖直箭头（输入侧 / 输出侧）直接落入阶段二；
- 中部 阶段二：100% 全宽展开两列核心闭环，字号更大更舒展，删去 (<=3)；
- 底部 阶段三：上三框横排 + 下两框 HB <-> CMA-ES 闭环，Yes 对称短分叉垂直直落；
- 整体宽高比 ~1.25，比旧版竖排 (0.82) 扁平紧凑且动线自上而下笔直贯通。
"""
import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.patches import FancyArrowPatch, FancyBboxPatch, Polygon

plt.rcParams.update(
    {
        "font.family": "sans-serif",
        "font.sans-serif": ["Microsoft YaHei", "SimHei", "DejaVu Sans"],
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
    fontsize=10.8,
    bold=False,
    text_color="#0f172a",
    radius=1.1,
    zorder=6,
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
        linespacing=1.28,
        zorder=zorder + 1,
    )
    return box


def draw_diamond(ax, cx, cy, hw, hh, text, fc="#fef3c7", ec="#b45309", lw=1.4, fontsize=10.5, zorder=7):
    pts = [(cx, cy + hh), (cx + hw, cy), (cx, cy - hh), (cx - hw, cy)]
    poly = Polygon(pts, closed=True, facecolor=fc, edgecolor=ec, linewidth=lw, zorder=zorder)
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
        zorder=zorder + 1,
    )


def draw_pill(ax, cx, cy, text, fc="#16a34a", fontsize=8.8, zorder=10):
    ax.text(
        cx,
        cy,
        text,
        ha="center",
        va="center",
        fontsize=fontsize,
        fontweight="bold",
        color="#ffffff",
        bbox=dict(boxstyle="round,pad=0.22,rounding_size=0.55", facecolor=fc, edgecolor="none"),
        zorder=zorder,
    )


def draw_arrow(ax, x1, y1, x2, y2, color="#1e293b", lw=1.45, ls="-", rad=0.0, ms=11.5, zorder=8):
    arr = FancyArrowPatch(
        (x1, y1),
        (x2, y2),
        arrowstyle="-|>",
        mutation_scale=ms,
        color=color,
        linewidth=lw,
        linestyle=ls,
        connectionstyle=f"arc3,rad={rad}",
        shrinkA=0.0,
        shrinkB=0.0,
        zorder=zorder,
    )
    ax.add_patch(arr)


def draw_polyline_arrow(ax, pts, color="#1e293b", lw=1.45, ls="-", ms=11.5, zorder=8):
    if len(pts) > 2:
        xs, ys = zip(*pts[:-1])
        ax.plot(xs, ys, color=color, linewidth=lw, linestyle=ls, solid_capstyle="round", zorder=zorder)
    draw_arrow(ax, pts[-2][0], pts[-2][1], pts[-1][0], pts[-1][1], color=color, lw=lw, ls=ls, ms=ms, zorder=zorder)


def main():
    fig, ax = plt.subplots(figsize=(9.6, 7.65), dpi=300)
    ax.set_xlim(0, 100)
    ax.set_ylim(0, 80)
    ax.axis("off")
    fig.patch.set_facecolor("#ffffff")

    # ==========================================================================
    # 顶部 · 阶段一：单行横排 2 框 (x: 1.5..98.5, y: 67.0..78.8)
    # ==========================================================================
    ax.add_patch(
        FancyBboxPatch(
            (1.5, 67.0),
            97.0,
            11.8,
            boxstyle="round,pad=0.15,rounding_size=1.3",
            facecolor="#fdf8f3",
            edgecolor="#8c7a6b",
            lw=1.3,
            ls="--",
            zorder=2,
        )
    )
    ax.text(3.3, 76.7, "阶段一：建模与目标", fontsize=11.5, fontweight="bold", color="#4a3728", va="center", zorder=3)

    draw_box(
        ax,
        3.5,
        68.6,
        44.0,
        5.8,
        "固定外围骨架与无向二部图初始化 $\\mathcal{G}_0$",
        fc="#ffffff",
        ec="#4a3728",
        fontsize=10.4,
    )
    draw_box(
        ax,
        52.5,
        68.6,
        44.0,
        5.8,
        "器件参考面源 / 负载牵引与多频目标 $\\mathcal{R}_m$",
        fc="#ffffff",
        ec="#4a3728",
        fontsize=10.4,
    )

    # 双竖直入口：阶段一 -> 阶段二顶部 (笔直贯通)
    draw_arrow(ax, 34.0, 67.0, 34.0, 62.7, color="#15803d", lw=1.6)
    ax.text(35.3, 64.9, "输入侧", fontsize=9.0, fontweight="bold", color="#15803d", ha="left", va="center", zorder=9)

    draw_arrow(ax, 66.0, 67.0, 66.0, 62.7, color="#2563eb", lw=1.6)
    ax.text(67.3, 64.9, "输出侧", fontsize=9.0, fontweight="bold", color="#2563eb", ha="left", va="center", zorder=9)

    # ==========================================================================
    # 中部 · 阶段二：全宽双侧并行无源生长 (x: 1.5..98.5, y: 29.2..62.5)
    # ==========================================================================
    ax.add_patch(
        FancyBboxPatch(
            (1.5, 29.2),
            97.0,
            33.3,
            boxstyle="round,pad=0.15,rounding_size=1.3",
            facecolor="#f0f6ff",
            edgecolor="#2563eb",
            lw=1.45,
            ls="--",
            zorder=2,
        )
    )
    ax.text(3.3, 60.2, "阶段二：双侧并行无源生长", fontsize=11.5, fontweight="bold", color="#1e40af", va="center", zorder=4)
    ax.text(96.6, 60.2, "输入、输出解耦并行", fontsize=10.0, fontweight="bold", color="#2563eb", ha="right", va="center", zorder=4)

    # 左列（解析预剪枝）: x=4.5..44.5 (w=40.0)
    draw_box(ax, 4.5, 49.4, 40.0, 6.4, "提取等效两端口 $[S]$", fc="#ffffff", ec="#1e3a8a", fontsize=10.8)
    draw_box(ax, 4.5, 40.6, 40.0, 6.4, "式 (2) 解析映射参考面阻抗", fc="#ffffff", ec="#1e3a8a", fontsize=10.8)
    draw_box(
        ax,
        4.5,
        31.6,
        40.0,
        6.6,
        "方向与瓶颈预剪枝（剔除背离候选）",
        fc="#ecfdf5",
        ec="#15803d",
        lw=1.45,
        fontsize=10.6,
        bold=True,
        text_color="#166534",
    )

    draw_arrow(ax, 24.5, 49.4, 24.5, 47.2, color="#1e3a8a")
    draw_arrow(ax, 24.5, 40.6, 24.5, 38.4, color="#1e3a8a")

    # 预剪枝 -> 右列顶部折线直连
    draw_polyline_arrow(ax, [(44.5, 34.9), (49.2, 34.9), (49.2, 52.6), (53.8, 52.6)], color="#15803d", lw=1.6)

    # 右列（校核与进化）: x=54.0..91.0 (w=37.0)
    draw_box(
        ax,
        54.0,
        49.2,
        37.0,
        6.8,
        "ADS 完整无源校核\n(连通 / 隔离 / $\\max_m d_m$)",
        fc="#ffffff",
        ec="#1e293b",
        fontsize=10.4,
    )
    draw_box(
        ax,
        54.0,
        40.6,
        37.0,
        6.2,
        "择优保留多条路线",
        fc="#ffffff",
        ec="#1e293b",
        fontsize=10.8,
        bold=True,
    )
    draw_arrow(ax, 72.5, 49.2, 72.5, 47.0, color="#1e293b")

    dcx, dcy, dhw, dhh = 72.5, 34.2, 11.8, 4.3
    draw_diamond(ax, dcx, dcy, dhw, dhh, "达无源目标？", fontsize=10.4)
    draw_arrow(ax, 72.5, 40.6, 72.5, dcy + dhh + 0.1, color="#1e293b")

    # No 分支回流（沿最右侧通道上行 -> 顶部水平回左列顶框）
    draw_polyline_arrow(
        ax,
        [(dcx + dhw, dcy), (95.4, dcy), (95.4, 57.8), (24.5, 57.8), (24.5, 56.0)],
        color="#c2410c",
        lw=1.45,
    )
    draw_pill(ax, 93.4, 38.5, "No", fc="#ea580c", fontsize=8.8)

    # ==========================================================================
    # 双竖直出口：阶段二 Yes -> 阶段三上排中/右两框顶部
    # ==========================================================================
    ax.plot([dcx, dcx], [dcy - dhh, 26.8], color="#15803d", lw=1.5, zorder=8)
    draw_pill(ax, dcx + 3.8, 28.4, "Yes", fc="#16a34a", fontsize=8.8)

    # 输入拓扑 -> 中框 (x=50.5)
    draw_polyline_arrow(ax, [(dcx, 26.8), (50.5, 26.8), (50.5, 20.8)], color="#15803d", lw=1.55)
    ax.text(56.5, 27.9, "输入拓扑", fontsize=8.8, fontweight="bold", color="#15803d", ha="center", va="center",
            bbox=dict(boxstyle="square,pad=0.05", facecolor="#ffffff", edgecolor="none"), zorder=10)

    # 输出拓扑 -> 右框 (x=82.5)
    draw_polyline_arrow(ax, [(dcx, 26.8), (82.5, 26.8), (82.5, 20.8)], color="#2563eb", lw=1.55)
    ax.text(88.2, 26.8, "输出拓扑", fontsize=8.8, fontweight="bold", color="#2563eb", ha="center", va="center",
            bbox=dict(boxstyle="square,pad=0.05", facecolor="#ffffff", edgecolor="none"), zorder=10)

    # ==========================================================================
    # 底部 · 阶段三：有源大信号联合优化 (x: 1.5..98.5, y: 1.5..24.8)
    # ==========================================================================
    ax.add_patch(
        FancyBboxPatch(
            (1.5, 1.5),
            97.0,
            23.3,
            boxstyle="round,pad=0.15,rounding_size=1.3",
            facecolor="#fafbfd",
            edgecolor="#607088",
            lw=1.35,
            ls="--",
            zorder=2,
        )
    )
    ax.text(3.3, 22.8, "阶段三：有源大信号联合优化", fontsize=11.5, fontweight="bold", color="#182838", va="center", zorder=3)

    # 上排三框横排 (y=15.8..20.6, h=4.8)
    draw_box(ax, 3.6, 15.8, 27.8, 4.8, "CGH40010F 非线性模型", fc="#ffffff", ec="#1e293b", fontsize=9.8)
    draw_box(ax, 36.6, 15.8, 27.8, 4.8, "输入网络收敛拓扑", fc="#ecfdf5", ec="#15803d", fontsize=9.8)
    draw_box(ax, 68.6, 15.8, 27.8, 4.8, "输出网络收敛拓扑", fc="#eff6ff", ec="#2563eb", fontsize=9.8)

    # 三路向下汇流总线 -> 下排左框顶部 (x=27.0, y=11.3)
    ax.plot([17.5, 17.5], [15.8, 13.5], color="#1e293b", lw=1.35, zorder=7)
    ax.plot([50.5, 50.5], [15.8, 13.5], color="#1e293b", lw=1.35, zorder=7)
    ax.plot([82.5, 82.5], [15.8, 13.5], color="#1e293b", lw=1.35, zorder=7)
    ax.plot([17.5, 82.5], [13.5, 13.5], color="#1e293b", lw=1.35, zorder=7)
    draw_arrow(ax, 27.0, 13.5, 27.0, 11.3, color="#1e293b", lw=1.5)

    # 下排两框闭环 (y=3.0..11.1, h=8.1)
    draw_box(
        ax,
        8.0,
        3.0,
        38.0,
        8.1,
        "完整有源功放网表\n大信号谐波平衡 (HB) 评价",
        fc="#fef9e7",
        ec="#1e293b",
        lw=1.45,
        fontsize=10.3,
        bold=True,
    )
    draw_box(
        ax,
        54.0,
        3.0,
        38.0,
        8.1,
        "CMA-ES 联合尺寸优化\n协同提升 PAE、$P_{\\mathrm{out}}$ 与增益",
        fc="#ffffff",
        ec="#1e293b",
        lw=1.35,
        fontsize=10.1,
    )

    draw_arrow(ax, 46.0, 8.3, 53.8, 8.3, color="#1e293b", lw=1.55)
    draw_arrow(ax, 54.0, 5.5, 46.2, 5.5, color="#475569", lw=1.35, ls="--")

    out_path = "paper_draft/zh/figures/Fig_V41_Framework_Pipeline.png"
    fig.savefig(out_path, dpi=300, bbox_inches="tight", pad_inches=0.06)
    plt.close(fig)
    print("Generated sequential-vertical Fig 2:", out_path)


if __name__ == "__main__":
    main()
