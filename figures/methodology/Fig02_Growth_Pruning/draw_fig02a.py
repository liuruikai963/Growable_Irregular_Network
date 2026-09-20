# -*- coding: utf-8 -*-
"""
Figure 2a Generator: Physics-Guided Step Fission Mechanism
IEEE Transactions on Microwave Theory and Techniques Publication-Ready Figure 2a
Top-down evolution emphasis: from single transmission line to 3-cascade sections
Author: 柳锐凯 (Ruikai Liu)
"""
from pathlib import Path
import matplotlib.pyplot as plt
import matplotlib.patches as patches
import numpy as np

plt.rcParams['font.sans-serif'] = ['Microsoft YaHei', 'Arial', 'DejaVu Sans']
plt.rcParams['mathtext.fontset'] = 'cm'
plt.rcParams['axes.unicode_minus'] = False

OUT_DIR = Path(r"d:\study\research\project\HFSS\Growable_Irregular_Network\figures\methodology\Fig02_Growth_Pruning")
OUT_DIR.mkdir(parents=True, exist_ok=True)

C_NODE_TL = '#0F172A'       # 墨黑
C_NODE_NET = '#DC2626'      # 鲜红节点
C_LINE = '#0F172A'          # 边连接线
C_COPPER = '#E67324'        # 微带覆铜橙色
C_COPPER_EDGE = '#000000'   # 轮廓线
C_BRACKET = '#034E7B'       # 尺寸标注深蓝
C_TEXT = '#0F172A'          # 正文字体

def draw_bracket_h(ax, x1, x2, y, h=0.08, tick=0.06, label='', text_offset=0.14, color=C_BRACKET, lw=1.2):
    xm = (x1 + x2) / 2.0
    xs = [x1, x1, xm, x2, x2]
    ys = [y - h, y, y + tick, y, y - h]
    ax.plot(xs, ys, color=color, lw=lw, solid_capstyle='round', zorder=10)
    if label:
        ax.text(xm, y + tick + text_offset, label, fontsize=9.0, fontweight='bold', color=C_TEXT, ha='center', va='bottom', zorder=11)

def draw_bracket_v(ax, y1, y2, x, w=0.08, tick=0.06, label='', text_offset=0.14, side='left', color=C_BRACKET, lw=1.2):
    ym = (y1 + y2) / 2.0
    if side == 'left':
        xs = [x + w, x, x - tick, x, x + w]
        ys = [y2, y2, ym, y1, y1]
        ax.plot(xs, ys, color=color, lw=lw, solid_capstyle='round', zorder=10)
        if label:
            ax.text(x - tick - text_offset, ym, label, fontsize=9.0, fontweight='bold', color=C_TEXT, ha='right', va='center', zorder=11)
    else:
        xs = [x - w, x, x + tick, x, x - w]
        ys = [y2, y2, ym, y1, y1]
        ax.plot(xs, ys, color=color, lw=lw, solid_capstyle='round', zorder=10)
        if label:
            ax.text(x + tick + text_offset, ym, label, fontsize=9.0, fontweight='bold', color=C_TEXT, ha='left', va='center', zorder=11)

def draw_fig02a():
    fig, ax = plt.subplots(figsize=(11.5, 6.2), dpi=300)
    fig.subplots_adjust(left=0.03, right=0.97, top=0.96, bottom=0.04)
    ax.set_xlim(0, 11.5)
    ax.set_ylim(0, 6.2)
    ax.axis('off')

    # 背景纯白
    ax.add_patch(patches.Rectangle((0, 0), 11.5, 6.2, facecolor='#FFFFFF', edgecolor='none', zorder=0))

    # --------------------------------------------------------------------------
    # (a) 裂变前：原始单段均匀微带传输线 (y = 4.7)
    # --------------------------------------------------------------------------
    y_a = 4.7
    node_r = 0.20

    # 左侧紧凑二部图
    ax.plot([0.8, 2.4], [y_a, y_a], color=C_LINE, lw=1.5, zorder=2)
    ax.add_patch(patches.Circle((0.8, y_a), node_r, facecolor=C_NODE_NET, edgecolor='none', zorder=4))
    ax.text(0.8, y_a, 'N1', fontsize=8.0, fontweight='bold', color='#FFFFFF', ha='center', va='center', zorder=5)

    ax.add_patch(patches.Circle((1.6, y_a), node_r, facecolor=C_NODE_TL, edgecolor='none', zorder=4))
    ax.text(1.6, y_a, 'TL0', fontsize=7.5, fontweight='bold', color='#FFFFFF', ha='center', va='center', zorder=5)
    ax.text(1.6, y_a + 0.32, r'${\bf W_0, L_0}$', fontsize=8.5, fontweight='bold', color=C_TEXT, ha='center', va='bottom', zorder=6)

    ax.add_patch(patches.Circle((2.4, y_a), node_r, facecolor=C_NODE_NET, edgecolor='none', zorder=4))
    ax.text(2.4, y_a, 'N2', fontsize=8.0, fontweight='bold', color='#FFFFFF', ha='center', va='center', zorder=5)

    # 极简连接小箭头
    ax.annotate('', xy=(3.3, y_a), xytext=(2.8, y_a), arrowprops=dict(arrowstyle='->', lw=1.5, color='#64748B'))

    # 右侧微带物理几何 (带有裂变切割虚线与驻波极值标识)
    x_strip = 3.6
    w0 = 1.30
    l0 = 6.80
    ax.add_patch(patches.Rectangle((x_strip, y_a - w0/2.0), l0, w0, facecolor=C_COPPER, edgecolor=C_COPPER_EDGE, lw=1.5, zorder=3))
    ax.plot([x_strip, x_strip + l0], [y_a, y_a], color='#000000', lw=1.0, ls=':', zorder=4)
    ax.text(x_strip + l0/2.0, y_a, 'TL0 (Single Uniform Line)', fontsize=9.5, fontweight='bold', color='#FFFFFF', ha='center', va='center', zorder=5)

    # 在 L0 上标出驻波极值点切割虚线
    split1 = x_strip + 2.2
    split2 = x_strip + 4.6
    ax.plot([split1, split1], [y_a - w0/2.0 - 0.25, y_a + w0/2.0 + 0.25], color='#DC2626', lw=1.8, ls='--', zorder=6)
    ax.plot([split2, split2], [y_a - w0/2.0 - 0.25, y_a + w0/2.0 + 0.25], color='#DC2626', lw=1.8, ls='--', zorder=6)
    ax.text(split1, y_a + w0/2.0 + 0.32, 'Fission Plane 1\n(VSWR Peak)', fontsize=7.2, color='#DC2626', fontweight='bold', ha='center')
    ax.text(split2, y_a + w0/2.0 + 0.32, 'Fission Plane 2\n(VSWR Peak)', fontsize=7.2, color='#DC2626', fontweight='bold', ha='center')

    draw_bracket_h(ax, x1=x_strip, x2=x_strip + l0, y=y_a - w0/2.0 - 0.12, h=0.08, tick=0.06, label=r'${\bf L_0 \geq 2.0 mm}$', text_offset=-0.28)
    draw_bracket_v(ax, y1=y_a - w0/2.0, y2=y_a + w0/2.0, x=x_strip + l0 + 0.15, w=0.08, tick=0.06, label=r'${\bf W_0}$', side='right')

    ax.text(0.5, 5.8, '(a) 裂变前：原始单段长微带与内部驻波电压极大值定位 (Single TL before Fission)', fontsize=9.5, fontweight='bold', color=C_TEXT, ha='left')

    # --------------------------------------------------------------------------
    # 核心：自上而下的纵向演化驱动大箭头 (突出纵向演化，消除横向误导)
    # --------------------------------------------------------------------------
    ax.annotate('', xy=(7.0, 2.85), xytext=(7.0, 3.65),
                arrowprops=dict(arrowstyle='simple,head_width=9,head_length=10', facecolor='#2563EB', edgecolor='none', lw=0.5))
    ax.text(7.2, 3.25, "Physics-Guided Node Fission\nat Standing-Wave Voltage Peak ($V_{max}$)\n[Constraint: $L \\geq 2.0$ mm, $l_i \\geq 1.0$ mm]",
            fontsize=8.2, fontweight='bold', color='#1D4ED8', va='center')

    # --------------------------------------------------------------------------
    # (b) 裂变后：一分为三阶梯阻抗变换网络 (y = 1.4)
    # --------------------------------------------------------------------------
    y_b = 1.4

    # 左侧二部图链 (N1-TL1-N2-TL2-N3-TL3-N4)
    xs_b = np.linspace(0.5, 2.7, 7)
    ax.plot([xs_b[0], xs_b[-1]], [y_b, y_b], color=C_LINE, lw=1.5, zorder=2)
    labels_nodes = ['N1', 'TL1', 'N2', 'TL2', 'N3', 'TL3', 'N4']
    types_nodes = ['N', 'TL', 'N', 'TL', 'N', 'TL', 'N']
    for i in range(7):
        xi = xs_b[i]
        color = C_NODE_NET if types_nodes[i] == 'N' else C_NODE_TL
        ax.add_patch(patches.Circle((xi, y_b), 0.16, facecolor=color, edgecolor='none', zorder=4))
        ax.text(xi, y_b, labels_nodes[i], fontsize=6.5, fontweight='bold', color='#FFFFFF', ha='center', va='center', zorder=5)

    ax.annotate('', xy=(3.3, y_b), xytext=(2.9, y_b), arrowprops=dict(arrowstyle='->', lw=1.5, color='#64748B'))

    # 右侧阶梯微带
    w1, l1 = 1.55, 2.20
    w2, l2 = 1.15, 2.40
    w3, l3 = 0.85, 2.20

    # 段 1
    ax.add_patch(patches.Rectangle((x_strip, y_b - w1/2.0), l1, w1, facecolor=C_COPPER, edgecolor=C_COPPER_EDGE, lw=1.5, zorder=3))
    ax.text(x_strip + l1/2.0, y_b, 'TL1', fontsize=9.0, fontweight='bold', color='#FFFFFF', ha='center', va='center', zorder=5)
    draw_bracket_h(ax, x1=x_strip, x2=x_strip + l1, y=y_b + w1/2.0 + 0.10, h=0.08, tick=0.06, label=r'${\bf L_1 \geq 1.0mm}$')

    # 段 2
    x2 = x_strip + l1
    ax.add_patch(patches.Rectangle((x2, y_b - w2/2.0), l2, w2, facecolor=C_COPPER, edgecolor=C_COPPER_EDGE, lw=1.5, zorder=3))
    ax.text(x2 + l2/2.0, y_b, 'TL2', fontsize=9.0, fontweight='bold', color='#FFFFFF', ha='center', va='center', zorder=5)
    draw_bracket_h(ax, x1=x2, x2=x2 + l2, y=y_b + w2/2.0 + 0.10, h=0.08, tick=0.06, label=r'${\bf L_2 \geq 1.0mm}$')

    # 段 3
    x3 = x2 + l2
    ax.add_patch(patches.Rectangle((x3, y_b - w3/2.0), l3, w3, facecolor=C_COPPER, edgecolor=C_COPPER_EDGE, lw=1.5, zorder=3))
    ax.text(x3 + l3/2.0, y_b, 'TL3', fontsize=9.0, fontweight='bold', color='#FFFFFF', ha='center', va='center', zorder=5)
    draw_bracket_h(ax, x1=x3, x2=x3 + l3, y=y_b + w3/2.0 + 0.10, h=0.08, tick=0.06, label=r'${\bf L_3 \geq 1.0mm}$')

    # 中心点线贯穿
    ax.plot([x_strip, x3 + l3], [y_b, y_b], color='#000000', lw=1.0, ls=':', zorder=4)

    # 宽度标注
    draw_bracket_v(ax, y1=y_b - w1/2.0, y2=y_b + w1/2.0, x=x_strip - 0.12, w=0.08, tick=0.06, label=r'${\bf W_1}$', side='left')
    draw_bracket_v(ax, y1=y_b - w3/2.0, y2=y_b + w3/2.0, x=x3 + l3 + 0.12, w=0.08, tick=0.06, label=r'${\bf W_3}$', side='right')

    ax.text(0.5, 2.5, '(b) 裂变后：自适应裂变生成的级联多段阶梯阻抗变换网络 (Stepped Fission into 3 Cascade Sections)',
            fontsize=9.5, fontweight='bold', color=C_TEXT, ha='left')

    png_path = OUT_DIR / "Fig02a_Growth_Fission.png"
    pdf_path = OUT_DIR / "Fig02a_Growth_Fission.pdf"
    plt.savefig(png_path, dpi=300, bbox_inches='tight')
    plt.savefig(pdf_path, dpi=300, bbox_inches='tight')

    # 同步覆盖各引用目录
    for copy_dest in [
        Path(r"d:\study\research\project\HFSS\Growable_Irregular_Network\paper_draft\figures\Fig02a_Growth_Fission.png"),
        Path(r"d:\study\research\project\HFSS\Growable_Irregular_Network\paper_draft\zh\figures\Fig02a_Growth_Fission.png")
    ]:
        copy_dest.parent.mkdir(parents=True, exist_ok=True)
        import shutil
        shutil.copyfile(png_path, copy_dest)

    plt.close()
    print(f"[SUCCESS] 图 2a 纵向演化对比强化版已生成: {png_path}")

if __name__ == '__main__':
    draw_fig02a()
