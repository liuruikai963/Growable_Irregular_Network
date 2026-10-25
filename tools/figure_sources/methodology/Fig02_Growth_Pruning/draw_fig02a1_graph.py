# -*- coding: utf-8 -*-
"""
Figure 2a1 Generator: Circuit Graph Fission (Bipartite Graph Domain)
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

# 顶刊经典低饱和高质感配色 (Chen Liu / figures4papers 规范)
C_NODE_TL = '#1E293B'       # 深板岩黑 (元件节点 TL)
C_NODE_NET = '#BE123C'      # 典雅暗深红 (网络连接节点 N)
C_LINE = '#334155'          # 稳重深灰走线
C_TEXT = '#0F172A'          # 标注文档黑
C_ACCENT_BLUE = '#1D4ED8'   # 演化导向皇家蓝
C_BG_CARD = '#F8FAFC'       # 浅灰底衬

def draw_fig02a_graph():
    fig, ax = plt.subplots(figsize=(5.5, 4.8), dpi=300)
    fig.subplots_adjust(left=0.04, right=0.96, top=0.94, bottom=0.04)
    ax.set_xlim(0, 5.5)
    ax.set_ylim(0, 4.8)
    ax.axis('off')

    # 背景纯白
    ax.add_patch(patches.Rectangle((0, 0), 5.5, 4.8, facecolor='#FFFFFF', edgecolor='none', zorder=0))

    # 外围极细微学术卡片框
    ax.add_patch(patches.FancyBboxPatch((0.15, 0.15), 5.2, 4.5, boxstyle="Round,pad=0.05,rounding_size=0.15",
                                        facecolor='#FAFAFA', edgecolor='#E2E8F0', lw=1.0, zorder=1))

    # 子图标题 (正统 IEEE 顶刊规范)
    ax.text(0.35, 4.45, "(a) 拓扑图论域：节点自适应裂变演化\n    (Circuit-Graph Fission Evolution)", 
            fontsize=9.2, fontweight='bold', color=C_TEXT, va='top', zorder=10)

    # --------------------------------------------------------------------------
    # 上部：裂变前单微带二部图 (y = 3.15)
    # --------------------------------------------------------------------------
    y_top = 3.15
    node_r = 0.24

    ax.text(0.35, 3.82, "裂变前 (Before Fission): 1-TL Initial Graph", fontsize=8.0, fontweight='bold', color='#475569', zorder=10)

    # 绘制连接线
    ax.plot([1.2, 4.2], [y_top, y_top], color=C_LINE, lw=2.0, zorder=2)

    # N1 节点
    ax.add_patch(patches.Circle((1.2, y_top), node_r, facecolor=C_NODE_NET, edgecolor='#9F1239', lw=1.2, zorder=4))
    ax.text(1.2, y_top, 'N1', fontsize=8.5, fontweight='bold', color='#FFFFFF', ha='center', va='center', zorder=5)

    # TL0 节点
    ax.add_patch(patches.Circle((2.7, y_top), node_r, facecolor=C_NODE_TL, edgecolor='#0F172A', lw=1.2, zorder=4))
    ax.text(2.7, y_top, 'TL0', fontsize=8.0, fontweight='bold', color='#FFFFFF', ha='center', va='center', zorder=5)
    ax.text(2.7, y_top + 0.35, r'${\bf [W_0, L_0]}$', fontsize=8.2, fontweight='bold', color='#1E293B', ha='center', va='bottom', zorder=6)

    # N2 节点
    ax.add_patch(patches.Circle((4.2, y_top), node_r, facecolor=C_NODE_NET, edgecolor='#9F1239', lw=1.2, zorder=4))
    ax.text(4.2, y_top, 'N2', fontsize=8.5, fontweight='bold', color='#FFFFFF', ha='center', va='center', zorder=5)

    # --------------------------------------------------------------------------
    # 中间演化过渡箭头 (顶刊经典典雅箭头，拒绝大粗倒三角)
    # --------------------------------------------------------------------------
    y_mid = 2.45
    ax.annotate('', xy=(2.7, 2.05), xytext=(2.7, 2.75),
                arrowprops=dict(arrowstyle='-|> ,head_width=0.4,head_length=0.6', 
                                color=C_ACCENT_BLUE, lw=2.2, mutation_scale=12))
    
    # 演化算子文字标注 (两翼精致排版)
    ax.text(2.95, y_mid + 0.12, "Graph Fission Operator", fontsize=8.2, fontweight='bold', color=C_ACCENT_BLUE, ha='left', va='center', zorder=10)
    ax.text(2.95, y_mid - 0.12, r"$\mathcal{G}_{\mathrm{init}} \longrightarrow \mathcal{G}_{\mathrm{stepped}}$", fontsize=8.2, color='#3B82F6', ha='left', va='center', zorder=10)

    # --------------------------------------------------------------------------
    # 下部：裂变后三段阶梯级联二部图 (y = 1.15)
    # --------------------------------------------------------------------------
    y_bot = 1.15
    ax.text(0.35, 1.72, "裂变后 (After Fission): 3-TL Cascaded Graph", fontsize=8.0, fontweight='bold', color='#475569', zorder=10)

    xs_bot = np.linspace(0.65, 4.75, 7)
    ax.plot([xs_bot[0], xs_bot[-1]], [y_bot, y_bot], color=C_LINE, lw=2.0, zorder=2)
    labels_nodes = ['N1', 'TL1', 'N2', 'TL2', 'N3', 'TL3', 'N4']
    types_nodes = ['N', 'TL', 'N', 'TL', 'N', 'TL', 'N']

    r_bot = 0.21
    for i in range(7):
        xi = xs_bot[i]
        if types_nodes[i] == 'N':
            ax.add_patch(patches.Circle((xi, y_bot), r_bot, facecolor=C_NODE_NET, edgecolor='#9F1239', lw=1.1, zorder=4))
            ax.text(xi, y_bot, labels_nodes[i], fontsize=7.2, fontweight='bold', color='#FFFFFF', ha='center', va='center', zorder=5)
        else:
            ax.add_patch(patches.Circle((xi, y_bot), r_bot, facecolor=C_NODE_TL, edgecolor='#0F172A', lw=1.1, zorder=4))
            ax.text(xi, y_bot, labels_nodes[i], fontsize=6.8, fontweight='bold', color='#FFFFFF', ha='center', va='center', zorder=5)
            # 标注子段尺寸标识
            sub_id = labels_nodes[i][-1]
            lbl = r'${\bf L_' + sub_id + r'}$'
            ax.text(xi, y_bot - 0.36, lbl, fontsize=7.5, color='#475569', ha='center', va='top', zorder=6)

    # 图例说明 (底部紧凑对齐)
    ax.add_patch(patches.Circle((1.5, 0.42), 0.12, facecolor=C_NODE_NET, edgecolor='none', zorder=10))
    ax.text(1.7, 0.42, "Net Junction (N)", fontsize=7.2, color='#475569', va='center', zorder=10)
    ax.add_patch(patches.Circle((3.2, 0.42), 0.12, facecolor=C_NODE_TL, edgecolor='none', zorder=10))
    ax.text(3.4, 0.42, "Microstrip Element (TL)", fontsize=7.2, color='#475569', va='center', zorder=10)

    png_path = OUT_DIR / "Fig02a1_Graph_Fission.png"
    pdf_path = OUT_DIR / "Fig02a1_Graph_Fission.pdf"
    plt.savefig(png_path, dpi=300, bbox_inches='tight')
    plt.savefig(pdf_path, dpi=300, bbox_inches='tight')
    plt.close()
    print(f"[SUCCESS] Fig02a1 生成完毕: {png_path}")

if __name__ == '__main__':
    draw_fig02a_graph()
