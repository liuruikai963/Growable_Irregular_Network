# -*- coding: utf-8 -*-
"""
draw_microstrip_growth_lifecycle.py —— 独立微带线自适应自生长全过程演进图生成脚本 (5 步真自适应生长)
严格落实柳锐凯【方案 A】：剔除无拓扑物理增量的原第 3 步（虚假标记），精炼为 5 步真自适应生长：
- 阶段 1: 初始单主干 (Initial Trunk - 1 TL)
- 阶段 2: 笔直向上长出直流偏置扼流 (Grow Straight Bias Choke - 1 -> 3 TL)
- 阶段 3: 端面自适应向下长出二次谐波阶梯支节 (Grow SIR Harmonic Stub)
- 阶段 4: 前向自由顺延第 1 节阶梯 TL2 (SRFT Stage 1 - TL2)
- 阶段 5: 前向自由顺延第 2 节阶梯 TL3 闭合 (SRFT Stage 2 - TL3)
"""

from pathlib import Path
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
import matplotlib.patches as patches

# 顶刊经典微波微带配色（与 Fig02b / Fig02c 100% 严格一致）
C_COPPER = '#D97706'        # 已有基底覆铜暖黄铜金
C_COPPER_NEW = '#F59E0B'    # 当步新长出微带亮琥珀金
C_COPPER_EDGE = '#78350F'   # 覆铜边界深邃暗金轮廓
C_ARROW = '#1D4ED8'         # 连续演进粗箭头经典皇家蓝
C_CAP_PAD = '#C2410C'       # 电容焊盘沉稳橙

plt.rcParams['mathtext.fontset'] = 'cm'
plt.rcParams['font.sans-serif'] = ['Microsoft YaHei', 'Arial', 'DejaVu Sans']
plt.rcParams['axes.unicode_minus'] = False


def draw_growth_lifecycle():
    fig, ax = plt.subplots(figsize=(20.0, 2.8), dpi=300)
    ax.set_xlim(0.2, 24.8)
    ax.set_ylim(-1.7, 2.65)
    ax.set_aspect('equal', adjustable='box')
    ax.axis('off')

    y_l_base = 0.40

    w1_trunk = 0.60
    l1_trunk = 2.40

    w_b1 = 0.16   # 偏置细高阻微带宽
    l_b1 = 0.85   # 细高阻长
    w_b2 = 0.46   # 偏置粗低阻微带宽
    l_b2 = 0.60   # 粗低阻长
    w_cap = 0.40  # 焊盘宽
    h_cap = 0.28  # 焊盘高

    w_s1 = 0.20   # 谐波支节根部细高阻微带宽
    l_s1 = 0.80   # 细高阻长
    w_s2 = 0.54   # 谐波支节末端粗低阻微带宽
    l_s2 = 0.80   # 粗低阻长

    l_fwd1 = 1.15 # TL2 顺延主干长
    w_fwd1 = 0.44 # TL2 顺延主带宽
    l_fwd2 = 1.15 # TL3 顺延主干长
    w_fwd2 = 0.32 # TL3 顺延主带宽

    def draw_microstrip_bias(ax, x_anchor, is_new=False):
        c_fill = C_COPPER_NEW if is_new else C_COPPER
        x_p1 = x_anchor - w_b1 / 2
        y_p1 = y_l_base + w1_trunk / 2
        ax.add_patch(patches.Rectangle((x_p1, y_p1), w_b1, l_b1,
                                       facecolor=c_fill, edgecolor=C_COPPER_EDGE, lw=1.2, zorder=4))
        x_p2 = x_anchor - w_b2 / 2
        y_p2 = y_p1 + l_b1
        ax.add_patch(patches.Rectangle((x_p2, y_p2), w_b2, l_b2,
                                       facecolor=c_fill, edgecolor=C_COPPER_EDGE, lw=1.2, zorder=4))
        x_cp = x_anchor - w_cap / 2
        y_cp = y_p2 + l_b2
        ax.add_patch(patches.Rectangle((x_cp, y_cp), w_cap, h_cap,
                                       facecolor=C_CAP_PAD, edgecolor=C_COPPER_EDGE, lw=1.1, zorder=4))

    def draw_microstrip_sir_stub(ax, x_end, is_new=False):
        c_fill = C_COPPER_NEW if is_new else C_COPPER
        x_s1 = x_end - w_s1
        y_s1 = y_l_base - w1_trunk / 2 - l_s1
        ax.add_patch(patches.Rectangle((x_s1, y_s1), w_s1, l_s1,
                                       facecolor=c_fill, edgecolor=C_COPPER_EDGE, lw=1.3, zorder=4))
        x_s2 = x_end - w_s2
        y_s2 = y_s1 - l_s2
        ax.add_patch(patches.Rectangle((x_s2, y_s2), w_s2, l_s2,
                                       facecolor=c_fill, edgecolor=C_COPPER_EDGE, lw=1.3, zorder=4))
        ax.text(x_s2 + w_s2 / 2, y_s2 + l_s2 / 2, r'$\mathrm{TL}_s$', fontsize=7.8, fontweight='bold',
                color='#FFFFFF', ha='center', va='center', zorder=5)

    # 阶段 1
    x1_start = 0.8
    ax.add_patch(patches.Rectangle((x1_start, y_l_base - w1_trunk/2), l1_trunk, w1_trunk,
                                  facecolor=C_COPPER, edgecolor=C_COPPER_EDGE, lw=1.5, zorder=3))
    ax.text(x1_start + l1_trunk/2, y_l_base, r'$\mathrm{TL}_1$', fontsize=9.2, fontweight='bold',
            color='#FFFFFF', ha='center', va='center', zorder=5)

    ax.annotate('', xy=(4.40, y_l_base), xytext=(3.65, y_l_base),
                arrowprops=dict(arrowstyle='-|> ,head_width=0.40,head_length=0.55', color=C_ARROW, lw=2.4))

    # 阶段 2
    x2_start = 4.90
    x2_bias = x2_start + 0.28
    ax.add_patch(patches.Rectangle((x2_start, y_l_base - w1_trunk/2), l1_trunk, w1_trunk,
                                  facecolor=C_COPPER, edgecolor=C_COPPER_EDGE, lw=1.5, zorder=3))
    ax.text(x2_start + l1_trunk/2, y_l_base, r'$\mathrm{TL}_1$', fontsize=9.2, fontweight='bold',
            color='#FFFFFF', ha='center', va='center', zorder=5)
    draw_microstrip_bias(ax, x2_bias, is_new=True)

    ax.annotate('', xy=(8.50, y_l_base), xytext=(7.75, y_l_base),
                arrowprops=dict(arrowstyle='-|> ,head_width=0.40,head_length=0.55', color=C_ARROW, lw=2.4))

    # 阶段 3
    x3_start = 9.00
    x3_bias = x3_start + 0.28
    x3_end = x3_start + l1_trunk
    ax.add_patch(patches.Rectangle((x3_start, y_l_base - w1_trunk/2), l1_trunk, w1_trunk,
                                  facecolor=C_COPPER, edgecolor=C_COPPER_EDGE, lw=1.5, zorder=3))
    ax.text(x3_start + l1_trunk/2, y_l_base, r'$\mathrm{TL}_1$', fontsize=9.2, fontweight='bold',
            color='#FFFFFF', ha='center', va='center', zorder=5)
    draw_microstrip_bias(ax, x3_bias, is_new=False)
    draw_microstrip_sir_stub(ax, x3_end, is_new=True)

    ax.annotate('', xy=(12.60, y_l_base), xytext=(11.85, y_l_base),
                arrowprops=dict(arrowstyle='-|> ,head_width=0.40,head_length=0.55', color=C_ARROW, lw=2.4))

    # 阶段 4
    x4_start = 13.10
    x4_bias = x4_start + 0.28
    x4_tl1_end = x4_start + l1_trunk
    ax.add_patch(patches.Rectangle((x4_start, y_l_base - w1_trunk/2), l1_trunk, w1_trunk,
                                  facecolor=C_COPPER, edgecolor=C_COPPER_EDGE, lw=1.5, zorder=3))
    ax.text(x4_start + l1_trunk/2, y_l_base, r'$\mathrm{TL}_1$', fontsize=9.2, fontweight='bold',
            color='#FFFFFF', ha='center', va='center', zorder=5)
    draw_microstrip_bias(ax, x4_bias, is_new=False)
    draw_microstrip_sir_stub(ax, x4_tl1_end, is_new=False)

    ax.add_patch(patches.Rectangle((x4_tl1_end, y_l_base - w_fwd1/2), l_fwd1, w_fwd1,
                                  facecolor=C_COPPER_NEW, edgecolor=C_COPPER_EDGE, lw=1.3, zorder=3))
    ax.text(x4_tl1_end + l_fwd1/2, y_l_base, r'$\mathrm{TL}_2$', fontsize=8.2, fontweight='bold',
            color='#FFFFFF', ha='center', va='center', zorder=5)

    ax.annotate('', xy=(17.90, y_l_base), xytext=(17.30, y_l_base),
                arrowprops=dict(arrowstyle='-|> ,head_width=0.40,head_length=0.55', color=C_ARROW, lw=2.4))

    # 阶段 5
    x5_start = 18.30
    x5_bias = x5_start + 0.28
    x5_tl1_end = x5_start + l1_trunk
    x5_tl2_end = x5_tl1_end + l_fwd1
    ax.add_patch(patches.Rectangle((x5_start, y_l_base - w1_trunk/2), l1_trunk, w1_trunk,
                                  facecolor=C_COPPER, edgecolor=C_COPPER_EDGE, lw=1.5, zorder=3))
    ax.text(x5_start + l1_trunk/2, y_l_base, r'$\mathrm{TL}_1$', fontsize=9.2, fontweight='bold',
            color='#FFFFFF', ha='center', va='center', zorder=5)
    draw_microstrip_bias(ax, x5_bias, is_new=False)
    draw_microstrip_sir_stub(ax, x5_tl1_end, is_new=False)

    ax.add_patch(patches.Rectangle((x5_tl1_end, y_l_base - w_fwd1/2), l_fwd1, w_fwd1,
                                  facecolor=C_COPPER, edgecolor=C_COPPER_EDGE, lw=1.3, zorder=3))
    ax.text(x5_tl1_end + l_fwd1/2, y_l_base, r'$\mathrm{TL}_2$', fontsize=8.2, fontweight='bold',
            color='#FFFFFF', ha='center', va='center', zorder=5)

    ax.add_patch(patches.Rectangle((x5_tl2_end, y_l_base - w_fwd2/2), l_fwd2, w_fwd2,
                                  facecolor=C_COPPER_NEW, edgecolor=C_COPPER_EDGE, lw=1.3, zorder=3))
    ax.text(x5_tl2_end + l_fwd2/2, y_l_base, r'$\mathrm{TL}_3$', fontsize=8.2, fontweight='bold',
            color='#FFFFFF', ha='center', va='center', zorder=5)

    out_dir = Path(r"d:\study\research\project\HFSS\Growable_Irregular_Network\tools\figure_sources\standalone_growth_lifecycle")
    out_dir.mkdir(parents=True, exist_ok=True)
    png_path = out_dir / "Microstrip_Adaptive_Growth_Lifecycle.png"
    pdf_path = out_dir / "Microstrip_Adaptive_Growth_Lifecycle.pdf"

    plt.savefig(png_path, dpi=300, bbox_inches='tight')
    plt.savefig(pdf_path, bbox_inches='tight')
    plt.close()
    print(f"[Done] 5-step microstrip layout generated: {png_path}")


if __name__ == '__main__':
    draw_growth_lifecycle()
