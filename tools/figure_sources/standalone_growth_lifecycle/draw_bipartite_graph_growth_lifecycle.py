# -*- coding: utf-8 -*-
"""
draw_bipartite_graph_growth_lifecycle.py —— 独立电路二部图 (Circuit-Graph Domain) 5 步自适应生长全过程演进图
严格落实柳锐凯【方案 A】：剔除无拓扑物理增量的原第 3 步（虚假标记），精炼为 5 步真自适应生长：
- Stage 1: N1 - TL1 - N2
- Stage 2: 从 N1 垂直向上长出偏置扼流 TLb1 - Nb - TLb2 - VDD
- Stage 3: 从 N2 垂直向下长出阶梯谐波支节 TLs1 - Ns - TLs2 - Open
- Stage 4: 从 N2 水平向右顺延第 1 节阶梯 TL2 - N3
- Stage 5: 从 N3 水平向右顺延第 2 节阶梯 TL3 - N4
"""

from pathlib import Path
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
import matplotlib.patches as patches

# 顶刊经典二部图配色规范 (完全对齐 Fig02b / Fig02c)
C_NODE_TL = '#1E293B'       # 深板岩黑 (已有元件节点 TL)
C_NODE_NET = '#BE123C'      # 典雅暗深红 (网络连接节点 N)
C_NODE_NEW = '#F59E0B'      # 当步新长出元件节点 (亮金橙)
C_LINE = '#334155'          # 稳重深灰走线
C_ARROW = '#1D4ED8'         # 连续演化箭头经典皇家蓝
C_EDGE_NEW = '#78350F'      # 新生元件边框暗金
C_TERM = '#475569'          # 终端开路/接地端口

plt.rcParams['mathtext.fontset'] = 'cm'
plt.rcParams['font.sans-serif'] = ['Microsoft YaHei', 'Arial', 'DejaVu Sans']
plt.rcParams['axes.unicode_minus'] = False


def draw_bipartite_lifecycle():
    fig, ax = plt.subplots(figsize=(20.0, 2.8), dpi=300)
    ax.set_xlim(0.2, 24.8)
    ax.set_ylim(-1.8, 3.0)
    ax.set_aspect('equal', adjustable='box')
    ax.axis('off')

    y_g_base = 0.50
    r_node = 0.22
    l1_trunk = 2.40

    def draw_graph_bias(ax, x_c, is_new=False):
        y_tlb1 = y_g_base + 0.65
        y_nb = y_g_base + 1.25
        y_tlb2 = y_g_base + 1.80
        y_vdd = y_g_base + 2.25

        ax.plot([x_c, x_c], [y_g_base, y_vdd], color=C_LINE, lw=1.8, zorder=2)
        c_tl = C_NODE_NEW if is_new else C_NODE_TL
        c_edge = C_EDGE_NEW if is_new else '#0F172A'

        ax.add_patch(patches.Circle((x_c, y_tlb1), r_node, facecolor=c_tl, edgecolor=c_edge, lw=1.2, zorder=4))
        ax.text(x_c, y_tlb1, r'$\mathrm{TL}_{b1}$', fontsize=4.8, fontweight='bold', color='#FFFFFF', ha='center', va='center', zorder=5)

        ax.add_patch(patches.Circle((x_c, y_nb), r_node - 0.02, facecolor=C_NODE_NET, edgecolor='#9F1239', lw=1.1, zorder=4))
        ax.text(x_c, y_nb, r'$N_b$', fontsize=5.2, fontweight='bold', color='#FFFFFF', ha='center', va='center', zorder=5)

        ax.add_patch(patches.Circle((x_c, y_tlb2), r_node, facecolor=c_tl, edgecolor=c_edge, lw=1.2, zorder=4))
        ax.text(x_c, y_tlb2, r'$\mathrm{TL}_{b2}$', fontsize=4.8, fontweight='bold', color='#FFFFFF', ha='center', va='center', zorder=5)

        ax.add_patch(patches.Circle((x_c, y_vdd), 0.12, facecolor=C_TERM, edgecolor='#0F172A', lw=1.0, zorder=4))

    def draw_graph_sir_stub(ax, x_c, is_new=False):
        y_tls1 = y_g_base - 0.65
        y_ns = y_g_base - 1.15
        y_tls2 = y_g_base - 1.65
        y_open = y_g_base - 2.05

        ax.plot([x_c, x_c], [y_g_base, y_open], color=C_LINE, lw=1.8, zorder=2)
        c_tl = C_NODE_NEW if is_new else C_NODE_TL
        c_edge = C_EDGE_NEW if is_new else '#0F172A'

        ax.add_patch(patches.Circle((x_c, y_tls1), r_node, facecolor=c_tl, edgecolor=c_edge, lw=1.2, zorder=4))
        ax.text(x_c, y_tls1, r'$\mathrm{TL}_{s1}$', fontsize=4.6, fontweight='bold', color='#FFFFFF', ha='center', va='center', zorder=5)

        ax.add_patch(patches.Circle((x_c, y_ns), r_node - 0.02, facecolor=C_NODE_NET, edgecolor='#9F1239', lw=1.1, zorder=4))
        ax.text(x_c, y_ns, r'$N_s$', fontsize=5.2, fontweight='bold', color='#FFFFFF', ha='center', va='center', zorder=5)

        ax.add_patch(patches.Circle((x_c, y_tls2), r_node, facecolor=c_tl, edgecolor=c_edge, lw=1.2, zorder=4))
        ax.text(x_c, y_tls2, r'$\mathrm{TL}_{s2}$', fontsize=4.6, fontweight='bold', color='#FFFFFF', ha='center', va='center', zorder=5)

        ax.add_patch(patches.Circle((x_c, y_open), 0.12, facecolor=C_TERM, edgecolor='#0F172A', lw=1.0, zorder=4))

    # Stage 1
    x1_start = 0.8
    x1_n1 = x1_start + 0.20
    x1_tl1 = x1_start + l1_trunk / 2
    x1_n2 = x1_start + l1_trunk - 0.20
    ax.plot([x1_n1, x1_n2], [y_g_base, y_g_base], color=C_LINE, lw=1.8, zorder=2)
    ax.add_patch(patches.Circle((x1_n1, y_g_base), r_node, facecolor=C_NODE_NET, edgecolor='#9F1239', lw=1.1, zorder=4))
    ax.text(x1_n1, y_g_base, r'$N_1$', fontsize=6.8, fontweight='bold', color='#FFFFFF', ha='center', va='center', zorder=5)
    ax.add_patch(patches.Circle((x1_tl1, y_g_base), r_node, facecolor=C_NODE_TL, edgecolor='#0F172A', lw=1.1, zorder=4))
    ax.text(x1_tl1, y_g_base, r'$\mathrm{TL}_1$', fontsize=5.8, fontweight='bold', color='#FFFFFF', ha='center', va='center', zorder=5)
    ax.add_patch(patches.Circle((x1_n2, y_g_base), r_node, facecolor=C_NODE_NET, edgecolor='#9F1239', lw=1.1, zorder=4))
    ax.text(x1_n2, y_g_base, r'$N_2$', fontsize=6.8, fontweight='bold', color='#FFFFFF', ha='center', va='center', zorder=5)

    ax.annotate('', xy=(4.40, y_g_base), xytext=(3.65, y_g_base),
                arrowprops=dict(arrowstyle='-|> ,head_width=0.40,head_length=0.55', color=C_ARROW, lw=2.4))

    # Stage 2
    x2_start = 4.90
    x2_bias = x2_start + 0.28
    x2_n1 = x2_bias
    x2_tl1 = x2_start + l1_trunk / 2 + 0.10
    x2_n2 = x2_start + l1_trunk
    ax.plot([x2_n1, x2_n2], [y_g_base, y_g_base], color=C_LINE, lw=1.8, zorder=2)
    ax.add_patch(patches.Circle((x2_n1, y_g_base), r_node, facecolor=C_NODE_NET, edgecolor='#9F1239', lw=1.1, zorder=4))
    ax.text(x2_n1, y_g_base, r'$N_1$', fontsize=6.8, fontweight='bold', color='#FFFFFF', ha='center', va='center', zorder=5)
    ax.add_patch(patches.Circle((x2_tl1, y_g_base), r_node, facecolor=C_NODE_TL, edgecolor='#0F172A', lw=1.1, zorder=4))
    ax.text(x2_tl1, y_g_base, r'$\mathrm{TL}_1$', fontsize=5.8, fontweight='bold', color='#FFFFFF', ha='center', va='center', zorder=5)
    ax.add_patch(patches.Circle((x2_n2, y_g_base), r_node, facecolor=C_NODE_NET, edgecolor='#9F1239', lw=1.1, zorder=4))
    ax.text(x2_n2, y_g_base, r'$N_2$', fontsize=6.8, fontweight='bold', color='#FFFFFF', ha='center', va='center', zorder=5)
    draw_graph_bias(ax, x2_n1, is_new=True)

    ax.annotate('', xy=(8.50, y_g_base), xytext=(7.75, y_g_base),
                arrowprops=dict(arrowstyle='-|> ,head_width=0.40,head_length=0.55', color=C_ARROW, lw=2.4))

    # Stage 3
    x3_start = 9.00
    x3_bias = x3_start + 0.28
    x3_end = x3_start + l1_trunk
    x3_n1 = x3_bias
    x3_tl1 = x3_start + l1_trunk / 2 + 0.10
    x3_n2 = x3_end
    ax.plot([x3_n1, x3_n2], [y_g_base, y_g_base], color=C_LINE, lw=1.8, zorder=2)
    ax.add_patch(patches.Circle((x3_n1, y_g_base), r_node, facecolor=C_NODE_NET, edgecolor='#9F1239', lw=1.1, zorder=4))
    ax.text(x3_n1, y_g_base, r'$N_1$', fontsize=6.8, fontweight='bold', color='#FFFFFF', ha='center', va='center', zorder=5)
    ax.add_patch(patches.Circle((x3_tl1, y_g_base), r_node, facecolor=C_NODE_TL, edgecolor='#0F172A', lw=1.1, zorder=4))
    ax.text(x3_tl1, y_g_base, r'$\mathrm{TL}_1$', fontsize=5.8, fontweight='bold', color='#FFFFFF', ha='center', va='center', zorder=5)
    ax.add_patch(patches.Circle((x3_n2, y_g_base), r_node, facecolor=C_NODE_NET, edgecolor='#9F1239', lw=1.1, zorder=4))
    ax.text(x3_n2, y_g_base, r'$N_2$', fontsize=6.8, fontweight='bold', color='#FFFFFF', ha='center', va='center', zorder=5)
    draw_graph_bias(ax, x3_n1, is_new=False)
    draw_graph_sir_stub(ax, x3_n2, is_new=True)

    ax.annotate('', xy=(12.60, y_g_base), xytext=(11.85, y_g_base),
                arrowprops=dict(arrowstyle='-|> ,head_width=0.40,head_length=0.55', color=C_ARROW, lw=2.4))

    # Stage 4
    x4_start = 13.10
    x4_bias = x4_start + 0.28
    x4_tl1_end = x4_start + l1_trunk
    x4_n1 = x4_bias
    x4_tl1 = x4_start + l1_trunk / 2 + 0.10
    x4_n2 = x4_tl1_end
    x4_tl2 = x4_n2 + 0.75
    x4_n3 = x4_n2 + 1.50

    ax.plot([x4_n1, x4_n3], [y_g_base, y_g_base], color=C_LINE, lw=1.8, zorder=2)
    ax.add_patch(patches.Circle((x4_n1, y_g_base), r_node, facecolor=C_NODE_NET, edgecolor='#9F1239', lw=1.1, zorder=4))
    ax.text(x4_n1, y_g_base, r'$N_1$', fontsize=6.8, fontweight='bold', color='#FFFFFF', ha='center', va='center', zorder=5)
    ax.add_patch(patches.Circle((x4_tl1, y_g_base), r_node, facecolor=C_NODE_TL, edgecolor='#0F172A', lw=1.1, zorder=4))
    ax.text(x4_tl1, y_g_base, r'$\mathrm{TL}_1$', fontsize=5.8, fontweight='bold', color='#FFFFFF', ha='center', va='center', zorder=5)
    ax.add_patch(patches.Circle((x4_n2, y_g_base), r_node, facecolor=C_NODE_NET, edgecolor='#9F1239', lw=1.1, zorder=4))
    ax.text(x4_n2, y_g_base, r'$N_2$', fontsize=6.8, fontweight='bold', color='#FFFFFF', ha='center', va='center', zorder=5)
    draw_graph_bias(ax, x4_n1, is_new=False)
    draw_graph_sir_stub(ax, x4_n2, is_new=False)

    ax.add_patch(patches.Circle((x4_tl2, y_g_base), r_node, facecolor=C_NODE_NEW, edgecolor=C_EDGE_NEW, lw=1.2, zorder=4))
    ax.text(x4_tl2, y_g_base, r'$\mathrm{TL}_2$', fontsize=5.8, fontweight='bold', color='#FFFFFF', ha='center', va='center', zorder=5)
    ax.add_patch(patches.Circle((x4_n3, y_g_base), r_node, facecolor=C_NODE_NET, edgecolor='#9F1239', lw=1.1, zorder=4))
    ax.text(x4_n3, y_g_base, r'$N_3$', fontsize=6.8, fontweight='bold', color='#FFFFFF', ha='center', va='center', zorder=5)

    ax.annotate('', xy=(17.90, y_g_base), xytext=(17.30, y_g_base),
                arrowprops=dict(arrowstyle='-|> ,head_width=0.40,head_length=0.55', color=C_ARROW, lw=2.4))

    # Stage 5
    x5_start = 18.30
    x5_bias = x5_start + 0.28
    x5_tl1_end = x5_start + l1_trunk
    x5_n1 = x5_bias
    x5_tl1 = x5_start + l1_trunk / 2 + 0.10
    x5_n2 = x5_tl1_end
    x5_tl2 = x5_n2 + 0.70
    x5_n3 = x5_n2 + 1.40
    x5_tl3 = x5_n3 + 0.70
    x5_n4 = x5_n3 + 1.40

    ax.plot([x5_n1, x5_n4], [y_g_base, y_g_base], color=C_LINE, lw=1.8, zorder=2)
    ax.add_patch(patches.Circle((x5_n1, y_g_base), r_node, facecolor=C_NODE_NET, edgecolor='#9F1239', lw=1.1, zorder=4))
    ax.text(x5_n1, y_g_base, r'$N_1$', fontsize=6.8, fontweight='bold', color='#FFFFFF', ha='center', va='center', zorder=5)
    ax.add_patch(patches.Circle((x5_tl1, y_g_base), r_node, facecolor=C_NODE_TL, edgecolor='#0F172A', lw=1.1, zorder=4))
    ax.text(x5_tl1, y_g_base, r'$\mathrm{TL}_1$', fontsize=5.8, fontweight='bold', color='#FFFFFF', ha='center', va='center', zorder=5)
    ax.add_patch(patches.Circle((x5_n2, y_g_base), r_node, facecolor=C_NODE_NET, edgecolor='#9F1239', lw=1.1, zorder=4))
    ax.text(x5_n2, y_g_base, r'$N_2$', fontsize=6.8, fontweight='bold', color='#FFFFFF', ha='center', va='center', zorder=5)
    draw_graph_bias(ax, x5_n1, is_new=False)
    draw_graph_sir_stub(ax, x5_n2, is_new=False)

    ax.add_patch(patches.Circle((x5_tl2, y_g_base), r_node, facecolor=C_NODE_TL, edgecolor='#0F172A', lw=1.1, zorder=4))
    ax.text(x5_tl2, y_g_base, r'$\mathrm{TL}_2$', fontsize=5.8, fontweight='bold', color='#FFFFFF', ha='center', va='center', zorder=5)
    ax.add_patch(patches.Circle((x5_n3, y_g_base), r_node, facecolor=C_NODE_NET, edgecolor='#9F1239', lw=1.1, zorder=4))
    ax.text(x5_n3, y_g_base, r'$N_3$', fontsize=6.8, fontweight='bold', color='#FFFFFF', ha='center', va='center', zorder=5)

    ax.add_patch(patches.Circle((x5_tl3, y_g_base), r_node, facecolor=C_NODE_NEW, edgecolor=C_EDGE_NEW, lw=1.2, zorder=4))
    ax.text(x5_tl3, y_g_base, r'$\mathrm{TL}_3$', fontsize=5.8, fontweight='bold', color='#FFFFFF', ha='center', va='center', zorder=5)
    ax.add_patch(patches.Circle((x5_n4, y_g_base), r_node, facecolor=C_NODE_NET, edgecolor='#9F1239', lw=1.1, zorder=4))
    ax.text(x5_n4, y_g_base, r'$N_4$', fontsize=6.8, fontweight='bold', color='#FFFFFF', ha='center', va='center', zorder=5)

    out_dir = Path(r"d:\study\research\project\HFSS\Growable_Irregular_Network\tools\figure_sources\standalone_growth_lifecycle")
    out_dir.mkdir(parents=True, exist_ok=True)
    png_path = out_dir / "Bipartite_Graph_Growth_Lifecycle.png"
    pdf_path = out_dir / "Bipartite_Graph_Growth_Lifecycle.pdf"

    plt.savefig(png_path, dpi=300, bbox_inches='tight')
    plt.savefig(pdf_path, bbox_inches='tight')
    plt.close()
    print(f"[Done] 5-step bipartite graph generated: {png_path}")


if __name__ == '__main__':
    draw_bipartite_lifecycle()
