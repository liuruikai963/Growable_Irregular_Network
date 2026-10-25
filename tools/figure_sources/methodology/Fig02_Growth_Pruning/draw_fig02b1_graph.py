# -*- coding: utf-8 -*-
"""
Figure 2b1 Generator: Circuit Graph Pruning (Bipartite Graph Domain)
IEEE Transactions on Microwave Theory and Techniques Publication-Ready Subfigure
Author: 柳锐凯 (Ruikai Liu)
"""
from pathlib import Path
import matplotlib.pyplot as plt
import matplotlib.patches as patches

plt.rcParams['font.sans-serif'] = ['Microsoft YaHei', 'Arial', 'DejaVu Sans']
plt.rcParams['mathtext.fontset'] = 'cm'
plt.rcParams['axes.unicode_minus'] = False

OUT_DIR = Path(r"d:\study\research\project\HFSS\Growable_Irregular_Network\tools\figure_sources\methodology\Fig02_Growth_Pruning")
OUT_DIR.mkdir(parents=True, exist_ok=True)

# 顶刊经典低饱和高质感配色 (与 Fig 2a 严格对齐)
C_NODE_TL = '#1E293B'       # 深板岩黑 (元件节点 TL)
C_NODE_NET = '#BE123C'      # 典雅暗深红 (网络连接节点 N)
C_LINE = '#334155'          # 稳重深灰走线
C_TEXT = '#0F172A'          # 标注文档黑
C_ACCENT_BLUE = '#1D4ED8'   # 演化导向皇家蓝
C_PRUNE_ALERT = '#D97706'   # 剪枝预警琥珀橙

def draw_fig02b_graph():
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

    # 子图标题 (全中文为主，英文为辅)
    ax.text(0.35, 4.48, "(a) 拓扑图论域：冗余支节定向修剪\n    (Circuit-Graph Directed Pruning)", 
            fontsize=9.2, fontweight='bold', color=C_TEXT, va='top', zorder=10)

    # --------------------------------------------------------------------------
    # 上部：剪枝前带有开路微带支节的二部图 (y = 2.70)
    # --------------------------------------------------------------------------
    y_top = 2.70
    node_r = 0.22

    ax.text(0.35, 3.86, "修剪前：含微弱能流冗余开路支节", fontsize=8.0, fontweight='bold', color='#475569', zorder=10)

    # 主通路节点坐标
    n1 = (0.85, y_top)
    tl1 = (1.65, y_top)
    n2 = (2.45, y_top)
    tl2 = (3.25, y_top)
    n3 = (4.05, y_top)

    # 垂直开路支节 (附着在 N2 上)
    tls = (2.45, y_top + 0.55)
    n4 = (2.45, y_top + 1.05)

    # 连线
    ax.plot([n1[0], n3[0]], [y_top, y_top], color=C_LINE, lw=2.0, zorder=2)
    ax.plot([n2[0], n4[0]], [n2[1], n4[1]], color=C_LINE, lw=2.0, zorder=2)

    # 剪枝警告虚线框 (高亮冗余支节)
    prune_box = patches.FancyBboxPatch((1.85, y_top + 0.28), 1.20, 1.05, boxstyle="Round,pad=0.04,rounding_size=0.10",
                                       facecolor='#FEF3C7', edgecolor=C_PRUNE_ALERT, ls='--', lw=1.4, zorder=1)
    ax.add_patch(prune_box)
    ax.text(3.20, y_top + 0.80, "能流死区 (ρe < 0.5%)\n触发确定性修剪", 
            fontsize=7.2, color='#B45309', fontweight='bold', ha='left', va='center', zorder=10)

    # 绘制主节点
    for pos, lbl in [(n1, 'N1'), (n2, 'N2'), (n3, 'N3'), (n4, 'N4')]:
        ax.add_patch(patches.Circle(pos, node_r, facecolor=C_NODE_NET, edgecolor='#9F1239', lw=1.1, zorder=4))
        ax.text(pos[0], pos[1], lbl, fontsize=7.5, fontweight='bold', color='#FFFFFF', ha='center', va='center', zorder=5)

    for pos, lbl in [(tl1, 'TL1'), (tl2, 'TL2'), (tls, 'TLs')]:
        ax.add_patch(patches.Circle(pos, node_r, facecolor=C_NODE_TL, edgecolor='#0F172A', lw=1.1, zorder=4))
        ax.text(pos[0], pos[1], lbl, fontsize=7.2, fontweight='bold', color='#FFFFFF', ha='center', va='center', zorder=5)

    ax.text(tl1[0], tl1[1] - 0.35, r'${\bf L_1}$', fontsize=7.5, color='#475569', ha='center', va='top', zorder=6)
    ax.text(tl2[0], tl2[1] - 0.35, r'${\bf L_2}$', fontsize=7.5, color='#475569', ha='center', va='top', zorder=6)
    ax.text(tls[0] - 0.30, tls[1], r'${\bf L_s}$', fontsize=7.5, color='#B45309', ha='right', va='center', zorder=6)

    # --------------------------------------------------------------------------
    # 中间演化过渡箭头
    # --------------------------------------------------------------------------
    y_mid = 1.95
    ax.annotate('', xy=(2.45, 1.55), xytext=(2.45, 2.25),
                arrowprops=dict(arrowstyle='-|> ,head_width=0.4,head_length=0.6', 
                                color=C_ACCENT_BLUE, lw=2.2, mutation_scale=12))

    ax.text(2.70, y_mid + 0.12, "能流灵敏度定向修剪算子", fontsize=8.2, fontweight='bold', color=C_ACCENT_BLUE, ha='left', va='center', zorder=10)
    ax.text(2.70, y_mid - 0.12, "安全剔除零能流开路支节", fontsize=7.5, color='#3B82F6', ha='left', va='center', zorder=10)

    # --------------------------------------------------------------------------
    # 下部：修剪后纯净主通路二部图 (y = 0.85)
    # --------------------------------------------------------------------------
    y_bot = 0.85
    ax.text(0.35, 1.38, "修剪后：纯净直通主阻抗变换通路", fontsize=8.0, fontweight='bold', color='#475569', zorder=10)

    n1_b = (0.85, y_bot)
    tl1_b = (1.65, y_bot)
    n2_b = (2.45, y_bot)
    tl2_b = (3.25, y_bot)
    n3_b = (4.05, y_bot)

    ax.plot([n1_b[0], n3_b[0]], [y_bot, y_bot], color=C_LINE, lw=2.0, zorder=2)

    for pos, lbl in [(n1_b, 'N1'), (n2_b, 'N2'), (n3_b, 'N3')]:
        ax.add_patch(patches.Circle(pos, node_r, facecolor=C_NODE_NET, edgecolor='#9F1239', lw=1.1, zorder=4))
        ax.text(pos[0], pos[1], lbl, fontsize=7.5, fontweight='bold', color='#FFFFFF', ha='center', va='center', zorder=5)

    for pos, lbl in [(tl1_b, 'TL1'), (tl2_b, 'TL2')]:
        ax.add_patch(patches.Circle(pos, node_r, facecolor=C_NODE_TL, edgecolor='#0F172A', lw=1.1, zorder=4))
        ax.text(pos[0], pos[1], lbl, fontsize=7.2, fontweight='bold', color='#FFFFFF', ha='center', va='center', zorder=5)

    ax.text(tl1_b[0], tl1_b[1] - 0.35, r'${\bf L_1}$', fontsize=7.5, color='#475569', ha='center', va='top', zorder=6)
    ax.text(tl2_b[0], tl2_b[1] - 0.35, r'${\bf L_2}$', fontsize=7.5, color='#475569', ha='center', va='top', zorder=6)

    # 成功标志
    ax.text(4.45, y_bot, "[已优化] 拓扑精简无损", fontsize=7.5, color='#15803D', fontweight='bold', va='center', zorder=10)

    png_path = OUT_DIR / "Fig02b1_Graph_Pruning.png"
    pdf_path = OUT_DIR / "Fig02b1_Graph_Pruning.pdf"
    plt.savefig(png_path, dpi=300, bbox_inches='tight')
    plt.savefig(pdf_path, dpi=300, bbox_inches='tight')
    plt.close()
    print(f"[SUCCESS] Fig02b1 生成完毕: {png_path}")

if __name__ == '__main__':
    draw_fig02b_graph()
