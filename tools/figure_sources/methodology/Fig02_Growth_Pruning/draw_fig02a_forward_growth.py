# -*- coding: utf-8 -*-
"""
Figure 1a (Fig02a) Generator: Forward Cascade Growth Operator (主干前向顺延生长算子)
IEEE Transactions on Microwave Theory and Techniques 标准单栏排版 (左右放置)
左侧 (a): 拓扑图论域 (二部图)
右侧 (b): 物理微带域 (版图)
调整优化：
1. 节点微调 r=0.22 增强饱满度；
2. TL1/TL2 字体精修至 5.6pt，彻底消除字体过大与贴边/超出圆圈问题；N 节点设置 7.0pt 保证呼吸感与居中平衡；
3. 绝对正圆保证：锁定 ax.set_aspect('equal')。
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

def draw_fig02a_forward_growth():
    fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(3.8, 2.2), dpi=300)
    fig.subplots_adjust(left=0.03, right=0.97, top=0.92, bottom=0.08, wspace=0.18)

    # =========================================================================
    # 左侧 (a): 拓扑图论域 (Circuit-Graph Domain)
    # =========================================================================
    ax1.set_xlim(0, 4.4)
    ax1.set_ylim(0, 2.7)
    ax1.set_aspect('equal', adjustable='box')
    ax1.axis('off')

    ax1.text(0.1, 2.55, "(a)", fontsize=10.0, fontweight='bold', color=C_TEXT, va='top', ha='left')

    # 生长前 (Before)
    y_before = 1.95
    r = 0.22  # 微调节点半径
    ax1.plot([1.0, 3.4], [y_before, y_before], color=C_LINE, lw=1.8, zorder=2)
    # N1
    ax1.add_patch(patches.Circle((1.0, y_before), r, facecolor=C_NODE_NET, edgecolor='#9F1239', lw=1.1, zorder=4))
    ax1.text(1.0, y_before, 'N1', fontsize=7.0, fontweight='bold', color='#FFFFFF', ha='center', va='center', zorder=5)
    # TL1 (精修字号 5.6pt，彻底留出边距，绝不溢出)
    ax1.add_patch(patches.Circle((2.2, y_before), r, facecolor=C_NODE_TL, edgecolor='#0F172A', lw=1.1, zorder=4))
    ax1.text(2.2, y_before, 'TL1', fontsize=5.6, fontweight='bold', color='#FFFFFF', ha='center', va='center', zorder=5)
    # N2
    ax1.add_patch(patches.Circle((3.4, y_before), r, facecolor=C_NODE_NET, edgecolor='#9F1239', lw=1.1, zorder=4))
    ax1.text(3.4, y_before, 'N2', fontsize=7.0, fontweight='bold', color='#FFFFFF', ha='center', va='center', zorder=5)

    # 导向箭头 (向下)
    ax1.annotate('', xy=(2.2, 1.05), xytext=(2.2, 1.45),
                 arrowprops=dict(arrowstyle='-|> ,head_width=0.32,head_length=0.45', color=C_ACCENT_BLUE, lw=1.8))

    # 生长后 (After)
    y_after = 0.55
    xs = [0.4, 1.3, 2.2, 3.1, 4.0]
    ax1.plot([xs[0], xs[-1]], [y_after, y_after], color=C_LINE, lw=1.8, zorder=2)
    # N1
    ax1.add_patch(patches.Circle((xs[0], y_after), r, facecolor=C_NODE_NET, edgecolor='#9F1239', lw=1.1, zorder=4))
    ax1.text(xs[0], y_after, 'N1', fontsize=7.0, fontweight='bold', color='#FFFFFF', ha='center', va='center', zorder=5)
    # TL1
    ax1.add_patch(patches.Circle((xs[1], y_after), r, facecolor=C_NODE_TL, edgecolor='#0F172A', lw=1.1, zorder=4))
    ax1.text(xs[1], y_after, 'TL1', fontsize=5.6, fontweight='bold', color='#FFFFFF', ha='center', va='center', zorder=5)
    # N2
    ax1.add_patch(patches.Circle((xs[2], y_after), r, facecolor=C_NODE_NET, edgecolor='#9F1239', lw=1.1, zorder=4))
    ax1.text(xs[2], y_after, 'N2', fontsize=7.0, fontweight='bold', color='#FFFFFF', ha='center', va='center', zorder=5)
    # TL2 (新长出)
    ax1.add_patch(patches.Circle((xs[3], y_after), r + 0.01, facecolor=C_COPPER_NEW, edgecolor=C_COPPER_EDGE, lw=1.3, zorder=4))
    ax1.text(xs[3], y_after, 'TL2', fontsize=5.6, fontweight='bold', color='#FFFFFF', ha='center', va='center', zorder=5)
    # N3 (新长出)
    ax1.add_patch(patches.Circle((xs[4], y_after), r, facecolor=C_NODE_NET, edgecolor='#9F1239', lw=1.1, zorder=4))
    ax1.text(xs[4], y_after, 'N3', fontsize=7.0, fontweight='bold', color='#FFFFFF', ha='center', va='center', zorder=5)

    # =========================================================================
    # 右侧 (b): 物理微带域 (Physical Layout Domain)
    # =========================================================================
    ax2.set_xlim(0, 4.4)
    ax2.set_ylim(0, 2.7)
    ax2.set_aspect('equal', adjustable='box')
    ax2.axis('off')

    ax2.text(0.1, 2.55, "(b)", fontsize=10.0, fontweight='bold', color=C_TEXT, va='top', ha='left')

    # 生长前 (Before)
    y_m_before = 1.95
    w1_h = 0.46
    l1_w = 1.80
    x1_start = 1.30
    ax2.add_patch(patches.Rectangle((x1_start, y_m_before - w1_h/2), l1_w, w1_h,
                                    facecolor=C_COPPER, edgecolor=C_COPPER_EDGE, lw=1.2, zorder=3))
    ax2.text(x1_start + l1_w/2, y_m_before, r'$\mathrm{TL}_1$',
             fontsize=7.8, fontweight='bold', color='#FFFFFF', ha='center', va='center', zorder=5)

    # 导向箭头 (向下)
    ax2.annotate('', xy=(2.2, 1.05), xytext=(2.2, 1.45),
                 arrowprops=dict(arrowstyle='-|> ,head_width=0.32,head_length=0.45', color=C_ACCENT_BLUE, lw=1.8))

    # 生长后 (After)
    y_m_after = 0.55
    w2_h = 0.32
    l2_w = 1.45
    x1_after = 0.75
    x2_start = x1_after + l1_w
    # TL1
    ax2.add_patch(patches.Rectangle((x1_after, y_m_after - w1_h/2), l1_w, w1_h,
                                    facecolor=C_COPPER, edgecolor=C_COPPER_EDGE, lw=1.2, zorder=3))
    ax2.text(x1_after + l1_w/2, y_m_after, r'$\mathrm{TL}_1$',
             fontsize=7.8, fontweight='bold', color='#FFFFFF', ha='center', va='center', zorder=5)
    # TL2 (新长出)
    ax2.add_patch(patches.Rectangle((x2_start, y_m_after - w2_h/2), l2_w, w2_h,
                                    facecolor=C_COPPER_NEW, edgecolor=C_COPPER_EDGE, lw=1.3, zorder=3))
    ax2.text(x2_start + l2_w/2, y_m_after, r'$\mathrm{TL}_2$',
             fontsize=7.8, fontweight='bold', color='#FFFFFF', ha='center', va='center', zorder=5)

    # 保存
    png_path = OUT_DIR / "Fig02a_Growth_Cascade.png"
    pdf_path = OUT_DIR / "Fig02a_Growth_Cascade.pdf"
    plt.savefig(png_path, dpi=300, bbox_inches='tight')
    plt.savefig(pdf_path, bbox_inches='tight')
    plt.close()

    shutil.copy2(png_path, ZH_FIG_DIR / "Fig02a_Growth_Cascade.png")
    shutil.copy2(png_path, PAPER_FIG_DIR / "Fig02a_Growth_Cascade.png")
    print(f"Fig02a generated successfully: {png_path}")

if __name__ == '__main__':
    draw_fig02a_forward_growth()
