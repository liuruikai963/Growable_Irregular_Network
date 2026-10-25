# -*- coding: utf-8 -*-
"""
Figure 2a2 Generator: Physical Microstrip Fission (Layout Domain)
IEEE Transactions on Microwave Theory and Techniques Publication-Ready Subfigure
Author: 柳锐凯 (Ruikai Liu)
"""
from pathlib import Path
import matplotlib.pyplot as plt
import matplotlib.patches as patches
import numpy as np

plt.rcParams['font.sans-serif'] = ['Microsoft YaHei', 'Arial', 'DejaVu Sans']
plt.rcParams['mathtext.fontset'] = 'cm'
plt.rcParams['axes.unicode_minus'] = False

OUT_DIR = Path(r"d:\study\research\project\HFSS\Growable_Irregular_Network\tools\figure_sources\methodology\Fig02_Growth_Pruning")
OUT_DIR.mkdir(parents=True, exist_ok=True)

# 顶刊经典微带覆铜配色 (低饱和典雅铜金色 + 深蓝尺寸标注)
C_COPPER = '#D97706'        # 质感覆铜琥珀金
C_COPPER_EDGE = '#78350F'   # 覆铜边界暗金
C_BRACKET = '#0369A1'       # 尺寸标注沉稳蔚蓝
C_TEXT = '#0F172A'          # 正文字体深黑
C_ACCENT_BLUE = '#1D4ED8'   # 演化导向皇家蓝
C_SPLIT = '#BE123C'         # 驻波极值切割红

def draw_bracket_h(ax, x1, x2, y, h=0.06, tick=0.04, label='', text_offset=0.10, color=C_BRACKET, lw=1.1):
    xm = (x1 + x2) / 2.0
    xs = [x1, x1, xm, x2, x2]
    ys = [y - h, y, y + tick, y, y - h]
    ax.plot(xs, ys, color=color, lw=lw, solid_capstyle='round', zorder=10)
    if label:
        ax.text(xm, y + tick + text_offset, label, fontsize=7.5, fontweight='bold', color=C_TEXT, ha='center', va='bottom', zorder=11)

def draw_bracket_v(ax, y1, y2, x, w=0.06, tick=0.04, label='', text_offset=0.10, side='left', color=C_BRACKET, lw=1.1):
    ym = (y1 + y2) / 2.0
    if side == 'left':
        xs = [x + w, x, x - tick, x, x + w]
        ys = [y2, y2, ym, y1, y1]
        ax.plot(xs, ys, color=color, lw=lw, solid_capstyle='round', zorder=10)
        if label:
            ax.text(x - tick - text_offset, ym, label, fontsize=7.5, fontweight='bold', color=C_TEXT, ha='right', va='center', zorder=11)
    else:
        xs = [x - w, x, x + tick, x, x - w]
        ys = [y2, y2, ym, y1, y1]
        ax.plot(xs, ys, color=color, lw=lw, solid_capstyle='round', zorder=10)
        if label:
            ax.text(x + tick + text_offset, ym, label, fontsize=7.5, fontweight='bold', color=C_TEXT, ha='left', va='center', zorder=11)

def draw_fig02a_layout():
    fig, ax = plt.subplots(figsize=(6.0, 4.8), dpi=300)
    fig.subplots_adjust(left=0.04, right=0.96, top=0.94, bottom=0.04)
    ax.set_xlim(0, 6.0)
    ax.set_ylim(0, 4.8)
    ax.axis('off')

    # 背景纯白
    ax.add_patch(patches.Rectangle((0, 0), 6.0, 4.8, facecolor='#FFFFFF', edgecolor='none', zorder=0))

    # 外围极细微学术卡片框
    ax.add_patch(patches.FancyBboxPatch((0.15, 0.15), 5.7, 4.5, boxstyle="Round,pad=0.05,rounding_size=0.15",
                                        facecolor='#FAFAFA', edgecolor='#E2E8F0', lw=1.0, zorder=1))

    # 子图标题 (正统 IEEE 顶刊规范)
    ax.text(0.35, 4.48, "(b) 版图物理域：驻波极值引导的阶梯裂变\n    (Physical Layout Fission at VSWR Peaks)", 
            fontsize=9.2, fontweight='bold', color=C_TEXT, va='top', zorder=10)

    # --------------------------------------------------------------------------
    # 上部：裂变前单段长微带 + 驻波极值面 (y = 3.05)
    # --------------------------------------------------------------------------
    y_top = 3.05
    ax.text(0.35, 3.86, "原始单微带 (Single Uniform Line, L0 ≥ 2.0 mm)", fontsize=8.0, fontweight='bold', color='#475569', zorder=10)

    x_s = 0.85
    l0 = 4.3
    w0 = 0.72
    ax.add_patch(patches.Rectangle((x_s, y_top - w0/2.0), l0, w0, facecolor=C_COPPER, edgecolor=C_COPPER_EDGE, lw=1.2, zorder=3))
    ax.plot([x_s, x_s + l0], [y_top, y_top], color='#FFFFFF', lw=0.9, ls=':', zorder=4)
    ax.text(x_s + l0/2.0, y_top, 'TL0  (W0, L0)', fontsize=8.5, fontweight='bold', color='#FFFFFF', ha='center', va='center', zorder=5)

    # 标出两个驻波极大值切割截面
    sp1 = x_s + 1.4
    sp2 = x_s + 2.9
    ax.plot([sp1, sp1], [y_top - w0/2.0 - 0.16, y_top + w0/2.0 + 0.16], color=C_SPLIT, lw=1.6, ls='--', zorder=6)
    ax.plot([sp2, sp2], [y_top - w0/2.0 - 0.16, y_top + w0/2.0 + 0.16], color=C_SPLIT, lw=1.6, ls='--', zorder=6)

    ax.text(sp1, y_top + w0/2.0 + 0.14, 'Plane 1\n(VSWR Peak)', fontsize=6.8, color=C_SPLIT, fontweight='bold', ha='center', va='bottom', zorder=10)
    ax.text(sp2, y_top + w0/2.0 + 0.14, 'Plane 2\n(VSWR Peak)', fontsize=6.8, color=C_SPLIT, fontweight='bold', ha='center', va='bottom', zorder=10)

    # 尺寸标注
    draw_bracket_h(ax, x1=x_s, x2=x_s + l0, y=y_top - w0/2.0 - 0.08, h=0.06, tick=0.04, label=r'${\bf L_0 \geq 2.0 mm}$', text_offset=-0.22)
    draw_bracket_v(ax, y1=y_top - w0/2.0, y2=y_top + w0/2.0, x=x_s + l0 + 0.12, w=0.06, tick=0.04, label=r'${\bf W_0}$', side='right')

    # --------------------------------------------------------------------------
    # 中间演化过渡箭头 (顶刊经典典雅箭头，拒绝大粗倒三角)
    # --------------------------------------------------------------------------
    y_mid = 2.25
    ax.annotate('', xy=(3.0, 1.85), xytext=(3.0, 2.55),
                arrowprops=dict(arrowstyle='-|> ,head_width=0.4,head_length=0.6', 
                                color=C_ACCENT_BLUE, lw=2.2, mutation_scale=12))

    ax.text(3.25, y_mid + 0.12, "Adaptive Node Fission", fontsize=8.2, fontweight='bold', color=C_ACCENT_BLUE, ha='left', va='center', zorder=10)
    ax.text(3.25, y_mid - 0.12, "Insert λg/4 Stepped Transformer", fontsize=7.5, color='#3B82F6', ha='left', va='center', zorder=10)

    # --------------------------------------------------------------------------
    # 下部：裂变后 3 阶阶梯阻抗变换微带 (y = 0.78)
    # --------------------------------------------------------------------------
    y_bot = 0.78
    ax.text(0.35, 1.68, "自适应阶梯阻抗微带 (3-Cascade Stepped Sections, li ≥ 1.0 mm)", fontsize=8.0, fontweight='bold', color='#475569', zorder=10)

    l1, w1 = 1.4, 0.88
    l2, w2 = 1.5, 0.66
    l3, w3 = 1.4, 0.44

    # Section 1
    ax.add_patch(patches.Rectangle((x_s, y_bot - w1/2.0), l1, w1, facecolor=C_COPPER, edgecolor=C_COPPER_EDGE, lw=1.2, zorder=3))
    ax.text(x_s + l1/2.0, y_bot, 'TL1', fontsize=8.2, fontweight='bold', color='#FFFFFF', ha='center', va='center', zorder=5)
    draw_bracket_h(ax, x1=x_s, x2=x_s + l1, y=y_bot + w1/2.0 + 0.08, h=0.06, tick=0.04, label=r'${\bf L_1}$')

    # Section 2
    x2 = x_s + l1
    ax.add_patch(patches.Rectangle((x2, y_bot - w2/2.0), l2, w2, facecolor=C_COPPER, edgecolor=C_COPPER_EDGE, lw=1.2, zorder=3))
    ax.text(x2 + l2/2.0, y_bot, 'TL2', fontsize=8.2, fontweight='bold', color='#FFFFFF', ha='center', va='center', zorder=5)
    draw_bracket_h(ax, x1=x2, x2=x2 + l2, y=y_bot + w2/2.0 + 0.08, h=0.06, tick=0.04, label=r'${\bf L_2}$')

    # Section 3
    x3 = x2 + l2
    ax.add_patch(patches.Rectangle((x3, y_bot - w3/2.0), l3, w3, facecolor=C_COPPER, edgecolor=C_COPPER_EDGE, lw=1.2, zorder=3))
    ax.text(x3 + l3/2.0, y_bot, 'TL3', fontsize=8.2, fontweight='bold', color='#FFFFFF', ha='center', va='center', zorder=5)
    draw_bracket_h(ax, x1=x3, x2=x3 + l3, y=y_bot + w3/2.0 + 0.08, h=0.06, tick=0.04, label=r'${\bf L_3}$')

    # 中心对称虚线
    ax.plot([x_s, x3 + l3], [y_bot, y_bot], color='#FFFFFF', lw=0.9, ls=':', zorder=4)

    # 宽度与阻抗标注
    draw_bracket_v(ax, y1=y_bot - w1/2.0, y2=y_bot + w1/2.0, x=x_s - 0.08, w=0.06, tick=0.04, label=r'${\bf W_1}$', side='left')
    draw_bracket_v(ax, y1=y_bot - w3/2.0, y2=y_bot + w3/2.0, x=x3 + l3 + 0.08, w=0.06, tick=0.04, label=r'${\bf W_3}$', side='right')

    png_path = OUT_DIR / "Fig02a2_Layout_Fission.png"
    pdf_path = OUT_DIR / "Fig02a2_Layout_Fission.pdf"
    plt.savefig(png_path, dpi=300, bbox_inches='tight')
    plt.savefig(pdf_path, dpi=300, bbox_inches='tight')
    plt.close()
    print(f"[SUCCESS] Fig02a2 生成完毕: {png_path}")

if __name__ == '__main__':
    draw_fig02a_layout()
