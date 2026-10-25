# -*- coding: utf-8 -*-
"""
Figure 1b (Fig02b) Generator: Harmonic Stub Adaptive Branching (谐波支路自适应生长算子)
IEEE Transactions on Microwave Theory and Techniques 标准单栏排版 (左 a 右 b)
左侧 (a): 拓扑图论域 (二部图)
右侧 (b): 物理微带域 (版图)
调整优化：
1. 左右并排布局，纵向高度从 2.2 英寸适度放宽至 2.6 英寸（二维分支需求）；
2. 彻底删除 W 和 L 标注；
3. 纠正微带支节悬空：支节 TLs 右边缘与宽线 TL1 右截面严格平齐对齐（不悬空在窄线 TL2 上）；
4. TL1/TL2/TLs 字号 5.6pt 杜绝溢出圆圈，N 节点 7.0pt，绝对正圆锁定。
Author: 柳锐凯 (Ruikai Liu)
"""
import os
import shutil
from pathlib import Path
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
import matplotlib.patches as patches

plt.rcParams['font.sans-serif'] = ['Microsoft YaHei', 'Arial', 'DejaVu Sans']
plt.rcParams['mathtext.fontset'] = 'cm'
plt.rcParams['axes.unicode_minus'] = False

OUT_DIR = Path(r"d:\study\research\project\HFSS\Growable_Irregular_Network\tools\figure_sources\methodology\Fig02_Growth_Pruning")
OUT_DIR.mkdir(parents=True, exist_ok=True)
ZH_FIG_DIR = Path(r"d:\study\research\project\HFSS\Growable_Irregular_Network\paper_draft\zh\figures")
PAPER_FIG_DIR = Path(r"d:\study\research\project\HFSS\Growable_Irregular_Network\paper_draft\figures")

# 顶刊经典微波配色
C_NODE_TL = '#1E293B'       # 深板岩黑 (元件节点 TL)
C_NODE_NET = '#BE123C'      # 典雅暗深红 (网络连接节点 N)
C_LINE = '#334155'          # 稳重深灰走线
C_TEXT = '#0F172A'          # 正文字体深黑
C_ACCENT_BLUE = '#1D4ED8'   # 导向蓝
C_COPPER = '#D97706'        # 质感覆铜琥珀金
C_COPPER_NEW = '#F59E0B'    # 新生微带亮琥珀金
C_COPPER_EDGE = '#78350F'   # 覆铜边界暗金

def draw_fig02b_harmonic_growth():
    # 左右并排，尺寸 3.8 x 2.6 英寸，高度适度提升满足二维垂直分支需求
    fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(3.8, 2.6), dpi=300)
    fig.subplots_adjust(left=0.03, right=0.97, top=0.93, bottom=0.07, wspace=0.18)

    # =========================================================================
    # 左侧 (a): 拓扑图论域 (Circuit-Graph Domain)
    # =========================================================================
    ax1.set_xlim(0, 4.4)
    ax1.set_ylim(0, 3.2)
    ax1.set_aspect('equal', adjustable='box')
    ax1.axis('off')

    ax1.text(0.1, 3.05, "(a)", fontsize=10.0, fontweight='bold', color=C_TEXT, va='top', ha='left')

    # 生长前 (Before)
    y_before = 2.45
    r = 0.22
    xs_b = [0.6, 1.6, 2.6, 3.6]
    ax1.plot([xs_b[0], xs_b[-1]], [y_before, y_before], color=C_LINE, lw=1.8, zorder=2)
    # N1
    ax1.add_patch(patches.Circle((xs_b[0], y_before), r, facecolor=C_NODE_NET, edgecolor='#9F1239', lw=1.1, zorder=4))
    ax1.text(xs_b[0], y_before, 'N1', fontsize=7.0, fontweight='bold', color='#FFFFFF', ha='center', va='center', zorder=5)
    # TL1
    ax1.add_patch(patches.Circle((xs_b[1], y_before), r, facecolor=C_NODE_TL, edgecolor='#0F172A', lw=1.1, zorder=4))
    ax1.text(xs_b[1], y_before, 'TL1', fontsize=5.6, fontweight='bold', color='#FFFFFF', ha='center', va='center', zorder=5)
    # N2 (解耦节点)
    ax1.add_patch(patches.Circle((xs_b[2], y_before), r, facecolor=C_NODE_NET, edgecolor='#9F1239', lw=1.1, zorder=4))
    ax1.text(xs_b[2], y_before, 'N2', fontsize=7.0, fontweight='bold', color='#FFFFFF', ha='center', va='center', zorder=5)
    # TL2
    ax1.add_patch(patches.Circle((xs_b[3], y_before), r, facecolor=C_NODE_TL, edgecolor='#0F172A', lw=1.1, zorder=4))
    ax1.text(xs_b[3], y_before, 'TL2', fontsize=5.6, fontweight='bold', color='#FFFFFF', ha='center', va='center', zorder=5)

    # 导向箭头 (位于左侧空档 x=1.6，垂直居中过渡)
    ax1.annotate('', xy=(1.6, 1.45), xytext=(1.6, 1.95),
                 arrowprops=dict(arrowstyle='-|> ,head_width=0.32,head_length=0.45', color=C_ACCENT_BLUE, lw=1.8))

    # 生长后 (After: N2 垂直向上分支长出 TLs -> 开路端)
    y_after = 0.45
    y_stub_tl = 1.05
    y_stub_net = 1.55
    # 主干
    ax1.plot([xs_b[0], xs_b[-1]], [y_after, y_after], color=C_LINE, lw=1.8, zorder=2)
    # 支节垂线
    ax1.plot([xs_b[2], xs_b[2]], [y_after, y_stub_net], color=C_LINE, lw=1.8, zorder=2)

    # N1
    ax1.add_patch(patches.Circle((xs_b[0], y_after), r, facecolor=C_NODE_NET, edgecolor='#9F1239', lw=1.1, zorder=4))
    ax1.text(xs_b[0], y_after, 'N1', fontsize=7.0, fontweight='bold', color='#FFFFFF', ha='center', va='center', zorder=5)
    # TL1
    ax1.add_patch(patches.Circle((xs_b[1], y_after), r, facecolor=C_NODE_TL, edgecolor='#0F172A', lw=1.1, zorder=4))
    ax1.text(xs_b[1], y_after, 'TL1', fontsize=5.6, fontweight='bold', color='#FFFFFF', ha='center', va='center', zorder=5)
    # N2
    ax1.add_patch(patches.Circle((xs_b[2], y_after), r, facecolor=C_NODE_NET, edgecolor='#9F1239', lw=1.1, zorder=4))
    ax1.text(xs_b[2], y_after, 'N2', fontsize=7.0, fontweight='bold', color='#FFFFFF', ha='center', va='center', zorder=5)
    # TL2
    ax1.add_patch(patches.Circle((xs_b[3], y_after), r, facecolor=C_NODE_TL, edgecolor='#0F172A', lw=1.1, zorder=4))
    ax1.text(xs_b[3], y_after, 'TL2', fontsize=5.6, fontweight='bold', color='#FFFFFF', ha='center', va='center', zorder=5)

    # 垂直支节 TLs (新长出)
    ax1.add_patch(patches.Circle((xs_b[2], y_stub_tl), r + 0.01, facecolor=C_COPPER_NEW, edgecolor=C_COPPER_EDGE, lw=1.3, zorder=4))
    ax1.text(xs_b[2], y_stub_tl, r'$\mathrm{TL}_s$', fontsize=5.6, fontweight='bold', color='#FFFFFF', ha='center', va='center', zorder=5)

    # 垂直开路端
    ax1.add_patch(patches.Circle((xs_b[2], y_stub_net), 0.14, facecolor='#475569', edgecolor='#1E293B', lw=1.0, zorder=4))

    # =========================================================================
    # 右侧 (b): 物理微带域 (Physical Layout Domain)
    # =========================================================================
    ax2.set_xlim(0, 4.4)
    ax2.set_ylim(0, 3.2)
    ax2.set_aspect('equal', adjustable='box')
    ax2.axis('off')

    ax2.text(0.1, 3.05, "(b)", fontsize=10.0, fontweight='bold', color=C_TEXT, va='top', ha='left')

    # 生长前 (Before)
    y_m_before = 2.45
    x_m1 = 0.70
    l_m1 = 1.45
    w_m1 = 0.50
    x_m2 = x_m1 + l_m1
    l_m2 = 1.55
    w_m2 = 0.36
    # TL1
    ax2.add_patch(patches.Rectangle((x_m1, y_m_before - w_m1/2), l_m1, w_m1,
                                    facecolor=C_COPPER, edgecolor=C_COPPER_EDGE, lw=1.2, zorder=3))
    ax2.text(x_m1 + l_m1/2, y_m_before, r'$\mathrm{TL}_1$', fontsize=7.8, fontweight='bold', color='#FFFFFF', ha='center', va='center', zorder=5)
    # TL2
    ax2.add_patch(patches.Rectangle((x_m2, y_m_before - w_m2/2), l_m2, w_m2,
                                    facecolor=C_COPPER, edgecolor=C_COPPER_EDGE, lw=1.2, zorder=3))
    ax2.text(x_m2 + l_m2/2, y_m_before, r'$\mathrm{TL}_2$', fontsize=7.8, fontweight='bold', color='#FFFFFF', ha='center', va='center', zorder=5)

    # 导向箭头 (位于左侧空档 x=1.4，垂直居中过渡)
    ax2.annotate('', xy=(1.4, 1.45), xytext=(1.4, 1.95),
                 arrowprops=dict(arrowstyle='-|> ,head_width=0.32,head_length=0.45', color=C_ACCENT_BLUE, lw=1.8))

    # 生长后 (After)
    y_m_after = 0.45
    # TL1
    ax2.add_patch(patches.Rectangle((x_m1, y_m_after - w_m1/2), l_m1, w_m1,
                                    facecolor=C_COPPER, edgecolor=C_COPPER_EDGE, lw=1.2, zorder=3))
    ax2.text(x_m1 + l_m1/2, y_m_after, r'$\mathrm{TL}_1$', fontsize=7.8, fontweight='bold', color='#FFFFFF', ha='center', va='center', zorder=5)
    # TL2
    ax2.add_patch(patches.Rectangle((x_m2, y_m_after - w_m2/2), l_m2, w_m2,
                                    facecolor=C_COPPER, edgecolor=C_COPPER_EDGE, lw=1.2, zorder=3))
    ax2.text(x_m2 + l_m2/2, y_m_after, r'$\mathrm{TL}_2$', fontsize=7.8, fontweight='bold', color='#FFFFFF', ha='center', va='center', zorder=5)

    # 垂直开路支节 TLs：右侧紧贴 TL1 右截面（x_right = x_m2），左边缘为 x_m2 - w_s
    # 彻底杜绝任何右下角悬空！
    w_s = 0.35
    l_s = 1.15
    x_s = x_m2 - w_s
    y_s = y_m_after + w_m1/2
    ax2.add_patch(patches.Rectangle((x_s, y_s), w_s, l_s,
                                    facecolor=C_COPPER_NEW, edgecolor=C_COPPER_EDGE, lw=1.3, zorder=4))
    ax2.text(x_s + w_s/2, y_s + l_s/2, r'$\mathrm{TL}_s$', fontsize=7.6, fontweight='bold', color='#FFFFFF', ha='center', va='center', zorder=5)

    # 保存
    png_path = OUT_DIR / "Fig02b_Harmonic_Trap_Growth.png"
    pdf_path = OUT_DIR / "Fig02b_Harmonic_Trap_Growth.pdf"
    plt.savefig(png_path, dpi=300, bbox_inches='tight')
    plt.savefig(pdf_path, bbox_inches='tight')
    plt.close()

    shutil.copy2(png_path, ZH_FIG_DIR / "Fig02b_Harmonic_Trap_Growth.png")
    shutil.copy2(png_path, PAPER_FIG_DIR / "Fig02b_Harmonic_Trap_Growth.png")
    print(f"Fig02b generated successfully: {png_path}")

if __name__ == '__main__':
    draw_fig02b_harmonic_growth()
