from pathlib import Path
import numpy as np
import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.lines import Line2D
from matplotlib.patches import Circle, FancyArrowPatch, Polygon

plt.rcParams.update(
    {
        "font.family": "sans-serif",
        "font.sans-serif": ["Microsoft YaHei", "SimHei", "DejaVu Sans"],
        "axes.unicode_minus": False,
    }
)

OUT_PATH = Path("paper_draft/zh/figures/Fig_V41_Guided_Candidates.png")


def draw_smith(ax):
    ax.add_patch(Circle((0, 0), 1.0, fill=False, lw=1.15, color="#5c6f82", zorder=1))
    for r in [0.1, 0.2, 0.5, 1.0, 2.0, 5.0]:
        x = np.linspace(-80, 80, 1200)
        g = (r + 1j * x - 1) / (r + 1j * x + 1)
        ax.plot(g.real, g.imag, color="#dce3ea", lw=0.45, zorder=0)
    for x in [-5, -2, -1, -0.5, -0.2, 0.2, 0.5, 1, 2, 5]:
        r = np.linspace(0, 80, 1200)
        g = (r + 1j * x - 1) / (r + 1j * x + 1)
        ax.plot(g.real, g.imag, color="#dce3ea", lw=0.45, zorder=0)
    ax.plot([-1.0, 1.0], [0.0, 0.0], color="#cfd8e2", lw=0.65, zorder=0)
    ax.set_aspect("equal")
    ax.set(xlim=(-1.04, 1.04), ylim=(-1.16, 1.05))
    ax.axis("off")


def draw_trash(ax, cx, cy, scale=0.062, color="#a93b3b"):
    """简洁矢量化垃圾桶删除图标，与原图纤细风格保持一致。"""
    w = 0.72 * scale
    h = 0.85 * scale
    body = Polygon(
        [
            (cx - w * 0.55, cy + h * 0.35),
            (cx + w * 0.55, cy + h * 0.35),
            (cx + w * 0.42, cy - h * 0.55),
            (cx - w * 0.42, cy - h * 0.55),
        ],
        closed=True,
        fill=False,
        edgecolor=color,
        lw=0.95,
        zorder=7,
    )
    ax.add_patch(body)
    ax.plot(
        [cx - w * 0.68, cx + w * 0.68],
        [cy + h * 0.48, cy + h * 0.48],
        color=color,
        lw=1.05,
        zorder=7,
    )
    ax.plot(
        [cx - w * 0.24, cx - w * 0.24, cx + w * 0.24, cx + w * 0.24],
        [cy + h * 0.48, cy + h * 0.68, cy + h * 0.68, cy + h * 0.48],
        color=color,
        lw=0.95,
        zorder=7,
    )
    for dx in (-w * 0.16, w * 0.16):
        ax.plot(
            [cx + dx, cx + dx * 0.85],
            [cy + h * 0.20, cy - h * 0.38],
            color=color,
            lw=0.8,
            zorder=7,
        )


def arrow(ax, p0, p1, color, ls="-", lw=1.35, ms=8.5, zorder=5):
    ax.add_patch(
        FancyArrowPatch(
            p0,
            p1,
            arrowstyle="-|>",
            mutation_scale=ms,
            lw=lw,
            color=color,
            linestyle=ls,
            shrinkA=1.5,
            shrinkB=2.5,
            zorder=zorder,
        )
    )


def main():
    fig, axes = plt.subplots(1, 2, figsize=(9.6, 5.0))
    fig.subplots_adjust(left=0.015, right=0.985, top=0.90, bottom=0.13, wspace=0.08)

    # =========================================================
    # (a) 主干延伸：等反射系数幅度圆
    # =========================================================
    ax = axes[0]
    draw_smith(ax)
    ax.set_title("(a) 主干延伸", fontsize=14, fontweight="bold", color="#22303e", pad=5)

    # 候选轨迹圆：圆心 (0, 0)，半径增大至 R=0.42
    r_a = 0.42
    ax.add_patch(Circle((0.0, 0.0), r_a, fill=False, lw=1.35, color="#54697d", zorder=2))

    # 起点角度 -135°
    ang_p = np.deg2rad(-135.0)
    p_a = (r_a * np.cos(ang_p), r_a * np.sin(ang_p))

    # 目标区域
    t_a = (-0.38, 0.38)
    ax.add_patch(
        Circle(
            t_a,
            0.105,
            facecolor="#efe4c6",
            edgecolor="#b38834",
            lw=1.05,
            alpha=0.88,
            zorder=1,
        )
    )
    ax.text(
        -0.63,
        0.54,
        "目标区域",
        fontsize=11,
        color="#8c6216",
        ha="center",
        va="center",
        zorder=8,
    )
    t_dir_a = (t_a[0] + 0.025, t_a[1] - 0.10)
    arrow(ax, p_a, t_dir_a, color="#9b7223", ls=(0, (2.2, 2.0)), lw=1.35, ms=8.5, zorder=4)

    # 保留位移（青绿实线 + 圆点）
    keep_angles_a = [150, 112, 78, 42]
    for deg in keep_angles_a:
        rad = np.deg2rad(deg)
        dest = (r_a * np.cos(rad), r_a * np.sin(rad))
        arrow(ax, p_a, dest, color="#16796b", ls="-", lw=1.35, ms=8.5, zorder=5)
        ax.plot(*dest, "o", ms=3.6, color="#16796b", zorder=6)

    # 跳过位移（暗红虚线 + 圆点 + 垃圾桶，均满足与目标方向夹角 > 90°）
    drop_specs_a = [
        (-18, (0.50, -0.18)),
        (-48, (0.31, -0.42)),
    ]
    for deg, trash_pos in drop_specs_a:
        rad = np.deg2rad(deg)
        dest = (r_a * np.cos(rad), r_a * np.sin(rad))
        arrow(ax, p_a, dest, color="#a93b3b", ls="--", lw=1.35, ms=8.5, zorder=5)
        ax.plot(*dest, "o", ms=3.6, color="#a93b3b", zorder=6)
        draw_trash(ax, trash_pos[0], trash_pos[1], scale=0.062, color="#a93b3b")

    # 当前实际阻抗点及引线标注
    ax.plot(*p_a, "o", ms=5.0, color="#1d3549", zorder=8)
    ax.annotate(
        "当前实际阻抗",
        xy=p_a,
        xytext=(0.14, -0.66),
        ha="center",
        va="center",
        fontsize=11,
        color="#22303e",
        arrowprops=dict(
            arrowstyle="-",
            color="#22303e",
            lw=0.9,
            connectionstyle="arc3,rad=0.22",
            shrinkA=2,
            shrinkB=4,
        ),
        zorder=8,
    )
    ax.text(
        0.0,
        -1.09,
        "等反射系数幅度圆",
        fontsize=10.5,
        color="#22303e",
        ha="center",
        va="center",
    )

    # =========================================================
    # (b) 开路支路接入：等电导圆
    # =========================================================
    ax = axes[1]
    draw_smith(ax)
    ax.set_title("(b) 开路支路接入", fontsize=14, fontweight="bold", color="#22303e", pad=5)

    # 候选轨迹圆：相切 (-1, 0) 的等电导圆，圆心 (-0.52, 0)，半径增大至 0.48
    cx_b, cy_b, r_b = -0.52, 0.0, 0.48
    ax.add_patch(Circle((cx_b, cy_b), r_b, fill=False, lw=1.35, color="#54697d", zorder=2))

    # 起点角度 -32°
    ang_pb = np.deg2rad(-32.0)
    p_b = (cx_b + r_b * np.cos(ang_pb), cy_b + r_b * np.sin(ang_pb))

    # 目标区域
    t_b = (-0.20, 0.34)
    ax.add_patch(
        Circle(
            t_b,
            0.105,
            facecolor="#efe4c6",
            edgecolor="#b38834",
            lw=1.05,
            alpha=0.88,
            zorder=1,
        )
    )
    ax.text(
        -0.52,
        0.62,
        "目标区域",
        fontsize=11,
        color="#8c6216",
        ha="center",
        va="center",
        zorder=8,
    )
    t_dir_b = (t_b[0] + 0.015, t_b[1] - 0.10)
    arrow(ax, p_b, t_dir_b, color="#9b7223", ls=(0, (2.2, 2.0)), lw=1.35, ms=8.5, zorder=4)

    # 保留位移（青绿实线 + 圆点，均匀覆盖等电导圆左上半弧与右上半弧）
    keep_angles_b = [164, 132, 96, 58, 34, 10]
    for deg in keep_angles_b:
        rad = np.deg2rad(deg)
        dest = (cx_b + r_b * np.cos(rad), cy_b + r_b * np.sin(rad))
        arrow(ax, p_b, dest, color="#16796b", ls="-", lw=1.35, ms=8.5, zorder=5)
        ax.plot(*dest, "o", ms=3.6, color="#16796b", zorder=6)

    # 跳过位移（暗红虚线 + 圆点 + 垃圾桶）
    drop_specs_b = [
        (-116, (-0.79, -0.52)),
        (-84, (-0.49, -0.59)),
        (-54, (-0.18, -0.50)),
    ]
    for deg, trash_pos in drop_specs_b:
        rad = np.deg2rad(deg)
        dest = (cx_b + r_b * np.cos(rad), cy_b + r_b * np.sin(rad))
        arrow(ax, p_b, dest, color="#a93b3b", ls="--", lw=1.35, ms=8.5, zorder=5)
        ax.plot(*dest, "o", ms=3.6, color="#a93b3b", zorder=6)
        draw_trash(ax, trash_pos[0], trash_pos[1], scale=0.062, color="#a93b3b")

    # 当前实际阻抗点及引线标注
    ax.plot(*p_b, "o", ms=5.0, color="#1d3549", zorder=8)
    ax.annotate(
        "当前实际阻抗",
        xy=p_b,
        xytext=(0.35, -0.46),
        ha="center",
        va="center",
        fontsize=11,
        color="#22303e",
        arrowprops=dict(
            arrowstyle="-",
            color="#22303e",
            lw=0.9,
            connectionstyle="arc3,rad=0.22",
            shrinkA=2,
            shrinkB=4,
        ),
        zorder=8,
    )
    ax.text(
        0.0,
        -1.09,
        "等电导圆",
        fontsize=10.5,
        color="#22303e",
        ha="center",
        va="center",
    )

    # 底部单行共用图例
    handles = [
        Line2D([0], [0], color="#54697d", lw=1.4, label="候选轨迹圆"),
        Line2D([0], [0], color="#9b7223", lw=1.4, ls=(0, (2.2, 2.0)), label="目标方向"),
        Line2D([0], [0], color="#16796b", lw=1.45, ls="-", label="保留位移"),
        Line2D([0], [0], color="#a93b3b", lw=1.4, ls="--", label="跳过位移"),
    ]
    fig.legend(
        handles=handles,
        loc="lower center",
        bbox_to_anchor=(0.5, 0.015),
        ncol=4,
        frameon=False,
        fontsize=10.5,
        handlelength=2.2,
        columnspacing=2.0,
        handletextpad=0.5,
    )

    OUT_PATH.parent.mkdir(parents=True, exist_ok=True)
    fig.savefig(OUT_PATH, dpi=300, bbox_inches="tight", pad_inches=0.05)
    plt.close(fig)
    print("Saved:", OUT_PATH)


if __name__ == "__main__":
    main()
