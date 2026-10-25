# -*- coding: utf-8 -*-
"""
generate_5step_dual_domain_lifecycle.py —— 生成正统 5 步双域自适应自生长全生命周期演进图
严格落实柳锐凯【方案 A】：剔除无拓扑物理增量的原第 3 步（虚假标记），精炼为 5 步真自适应生长：
1. 初始单主干 (Initial 1-TL Trunk)
2. 自适应生长直流偏置低通扼流支路 (Grow DC Bias Low-Pass Choke)
3. 端面自适应生长二次谐波 SIR 支节 (Grow Harmonic SIR Stub)
4. 前向自由顺延第 2 节主干阻抗阶梯 TL2 (Forward Cascade TL2 via SRFT)
5. 前向自由顺延第 3 节主干阻抗阶梯 TL3（拓扑最终收敛）(Forward Cascade TL3 to 50Ω)
"""

import os
from pathlib import Path
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
import matplotlib.patches as patches

# =============================================================================
# 顶刊经典配色体系（100% 严格对齐 Fig02b / Fig02c / IEEE Transactions 规范）
# =============================================================================
# 二部图域 (Circuit-Graph Domain) 配色
C_NODE_TL = '#1E293B'       # 深板岩黑 (已有元件节点 TL)
C_NODE_NET = '#BE123C'      # 典雅暗深红 (网络连接节点 N)
C_NODE_NEW = '#F59E0B'      # 当步新长出元件节点 (亮金橙)
C_LINE = '#334155'          # 稳重深灰走线
C_EDGE_NEW = '#78350F'      # 新生元件边框暗金
C_TERM = '#475569'          # 终端开路/接地端口小圆

# 微带物理域 (Physical Layout Domain) 配色
C_COPPER = '#D97706'        # 已有基底覆铜暖黄铜金
C_COPPER_NEW = '#F59E0B'    # 当步新长出微带亮琥珀金
C_COPPER_EDGE = '#78350F'   # 覆铜边界深邃暗金轮廓
C_CAP_PAD = '#C2410C'       # 供电焊盘沉稳橙

# 通用导向箭头
C_ARROW = '#1D4ED8'         # 连续演进粗箭头经典皇家蓝

plt.rcParams['mathtext.fontset'] = 'cm'
plt.rcParams['font.sans-serif'] = ['Microsoft YaHei', 'Arial', 'DejaVu Sans']
plt.rcParams['axes.unicode_minus'] = False


def draw_5step_dual_domain_lifecycle():
    # 画布尺寸: 20.0 x 5.6 英寸 (高保真宽幅，上下双联垂直精准一一映射)
    fig, (ax_graph, ax_layout) = plt.subplots(2, 1, figsize=(20.0, 5.6), dpi=300)

    x_lim = (0.2, 24.8)
    for ax in (ax_graph, ax_layout):
        ax.set_xlim(x_lim)
        ax.axis('off')

    ax_graph.set_ylim(-1.8, 3.0)
    ax_graph.set_aspect('equal', adjustable='box')

    ax_layout.set_ylim(-1.7, 2.65)
    ax_layout.set_aspect('equal', adjustable='box')

    # 基准水平参考线
    y_g_base = 0.50
    y_l_base = 0.40

    r_node = 0.22  # 二部图节点半径

    # 微带通用几何参数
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

    # -------------------------------------------------------------------------
    # 辅助绘图函数: 微带偏置支路
    # -------------------------------------------------------------------------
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

    # -------------------------------------------------------------------------
    # 辅助绘图函数: 二部图偏置支路
    # -------------------------------------------------------------------------
    def draw_graph_bias(ax, x_c, is_new=False):
        y_tlb1 = y_g_base + 0.65
        y_nb = y_g_base + 1.25
        y_tlb2 = y_g_base + 1.80
        y_vdd = y_g_base + 2.25

        ax.plot([x_c, x_c], [y_g_base, y_vdd], color=C_LINE, lw=1.8, zorder=2)

        c_tl = C_NODE_NEW if is_new else C_NODE_TL
        c_edge = C_EDGE_NEW if is_new else '#0F172A'

        # TL_b1
        ax.add_patch(patches.Circle((x_c, y_tlb1), r_node, facecolor=c_tl, edgecolor=c_edge, lw=1.2, zorder=4))
        ax.text(x_c, y_tlb1, r'$\mathrm{TL}_{b1}$', fontsize=4.8, fontweight='bold', color='#FFFFFF', ha='center', va='center', zorder=5)

        # Nb
        ax.add_patch(patches.Circle((x_c, y_nb), r_node - 0.02, facecolor=C_NODE_NET, edgecolor='#9F1239', lw=1.1, zorder=4))
        ax.text(x_c, y_nb, r'$N_b$', fontsize=5.2, fontweight='bold', color='#FFFFFF', ha='center', va='center', zorder=5)

        # TL_b2
        ax.add_patch(patches.Circle((x_c, y_tlb2), r_node, facecolor=c_tl, edgecolor=c_edge, lw=1.2, zorder=4))
        ax.text(x_c, y_tlb2, r'$\mathrm{TL}_{b2}$', fontsize=4.8, fontweight='bold', color='#FFFFFF', ha='center', va='center', zorder=5)

        # VDD 终端小圆
        ax.add_patch(patches.Circle((x_c, y_vdd), 0.12, facecolor=C_TERM, edgecolor='#0F172A', lw=1.0, zorder=4))

    # -------------------------------------------------------------------------
    # 辅助绘图函数: 微带谐波 SIR 支节 (向下生长)
    # -------------------------------------------------------------------------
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

    # -------------------------------------------------------------------------
    # 辅助绘图函数: 二部图谐波 SIR 支节 (向下分支)
    # -------------------------------------------------------------------------
    def draw_graph_sir_stub(ax, x_c, is_new=False):
        y_tls1 = y_g_base - 0.65
        y_ns = y_g_base - 1.15
        y_tls2 = y_g_base - 1.65
        y_open = y_g_base - 2.05

        ax.plot([x_c, x_c], [y_g_base, y_open], color=C_LINE, lw=1.8, zorder=2)

        c_tl = C_NODE_NEW if is_new else C_NODE_TL
        c_edge = C_EDGE_NEW if is_new else '#0F172A'

        # TL_s1
        ax.add_patch(patches.Circle((x_c, y_tls1), r_node, facecolor=c_tl, edgecolor=c_edge, lw=1.2, zorder=4))
        ax.text(x_c, y_tls1, r'$\mathrm{TL}_{s1}$', fontsize=4.6, fontweight='bold', color='#FFFFFF', ha='center', va='center', zorder=5)

        # Ns
        ax.add_patch(patches.Circle((x_c, y_ns), r_node - 0.02, facecolor=C_NODE_NET, edgecolor='#9F1239', lw=1.1, zorder=4))
        ax.text(x_c, y_ns, r'$N_s$', fontsize=5.2, fontweight='bold', color='#FFFFFF', ha='center', va='center', zorder=5)

        # TL_s2
        ax.add_patch(patches.Circle((x_c, y_tls2), r_node, facecolor=c_tl, edgecolor=c_edge, lw=1.2, zorder=4))
        ax.text(x_c, y_tls2, r'$\mathrm{TL}_{s2}$', fontsize=4.6, fontweight='bold', color='#FFFFFF', ha='center', va='center', zorder=5)

        # Open 终端小圆
        ax.add_patch(patches.Circle((x_c, y_open), 0.12, facecolor=C_TERM, edgecolor='#0F172A', lw=1.0, zorder=4))

    # =========================================================================
    # 阶段 1: 初始单主干 (Initial Trunk - 1 TL)
    # =========================================================================
    x1_start = 0.8
    # --- 二部图 ---
    x1_n1 = x1_start + 0.20
    x1_tl1 = x1_start + l1_trunk / 2
    x1_n2 = x1_start + l1_trunk - 0.20
    ax_graph.plot([x1_n1, x1_n2], [y_g_base, y_g_base], color=C_LINE, lw=1.8, zorder=2)
    ax_graph.add_patch(patches.Circle((x1_n1, y_g_base), r_node, facecolor=C_NODE_NET, edgecolor='#9F1239', lw=1.1, zorder=4))
    ax_graph.text(x1_n1, y_g_base, r'$N_1$', fontsize=6.8, fontweight='bold', color='#FFFFFF', ha='center', va='center', zorder=5)
    ax_graph.add_patch(patches.Circle((x1_tl1, y_g_base), r_node, facecolor=C_NODE_TL, edgecolor='#0F172A', lw=1.1, zorder=4))
    ax_graph.text(x1_tl1, y_g_base, r'$\mathrm{TL}_1$', fontsize=5.8, fontweight='bold', color='#FFFFFF', ha='center', va='center', zorder=5)
    ax_graph.add_patch(patches.Circle((x1_n2, y_g_base), r_node, facecolor=C_NODE_NET, edgecolor='#9F1239', lw=1.1, zorder=4))
    ax_graph.text(x1_n2, y_g_base, r'$N_2$', fontsize=6.8, fontweight='bold', color='#FFFFFF', ha='center', va='center', zorder=5)

    # --- 微带版图 ---
    ax_layout.add_patch(patches.Rectangle((x1_start, y_l_base - w1_trunk/2), l1_trunk, w1_trunk,
                                          facecolor=C_COPPER, edgecolor=C_COPPER_EDGE, lw=1.5, zorder=3))
    ax_layout.text(x1_start + l1_trunk/2, y_l_base, r'$\mathrm{TL}_1$', fontsize=9.2, fontweight='bold',
                   color='#FFFFFF', ha='center', va='center', zorder=5)

    # 箭头 1 -> 2
    ax_graph.annotate('', xy=(4.40, y_g_base), xytext=(3.65, y_g_base),
                      arrowprops=dict(arrowstyle='-|> ,head_width=0.40,head_length=0.55', color=C_ARROW, lw=2.4))
    ax_layout.annotate('', xy=(4.40, y_l_base), xytext=(3.65, y_l_base),
                       arrowprops=dict(arrowstyle='-|> ,head_width=0.40,head_length=0.55', color=C_ARROW, lw=2.4))

    # =========================================================================
    # 阶段 2: 向上长出偏置扼流支路 (Grow DC Bias Low-Pass Choke - 1 -> 3 TL)
    # =========================================================================
    x2_start = 4.90
    x2_bias = x2_start + 0.28
    # --- 二部图 ---
    x2_n1 = x2_bias
    x2_tl1 = x2_start + l1_trunk / 2 + 0.10
    x2_n2 = x2_start + l1_trunk
    ax_graph.plot([x2_n1, x2_n2], [y_g_base, y_g_base], color=C_LINE, lw=1.8, zorder=2)
    ax_graph.add_patch(patches.Circle((x2_n1, y_g_base), r_node, facecolor=C_NODE_NET, edgecolor='#9F1239', lw=1.1, zorder=4))
    ax_graph.text(x2_n1, y_g_base, r'$N_1$', fontsize=6.8, fontweight='bold', color='#FFFFFF', ha='center', va='center', zorder=5)
    ax_graph.add_patch(patches.Circle((x2_tl1, y_g_base), r_node, facecolor=C_NODE_TL, edgecolor='#0F172A', lw=1.1, zorder=4))
    ax_graph.text(x2_tl1, y_g_base, r'$\mathrm{TL}_1$', fontsize=5.8, fontweight='bold', color='#FFFFFF', ha='center', va='center', zorder=5)
    ax_graph.add_patch(patches.Circle((x2_n2, y_g_base), r_node, facecolor=C_NODE_NET, edgecolor='#9F1239', lw=1.1, zorder=4))
    ax_graph.text(x2_n2, y_g_base, r'$N_2$', fontsize=6.8, fontweight='bold', color='#FFFFFF', ha='center', va='center', zorder=5)
    draw_graph_bias(ax_graph, x2_n1, is_new=True)

    # --- 微带版图 ---
    ax_layout.add_patch(patches.Rectangle((x2_start, y_l_base - w1_trunk/2), l1_trunk, w1_trunk,
                                          facecolor=C_COPPER, edgecolor=C_COPPER_EDGE, lw=1.5, zorder=3))
    ax_layout.text(x2_start + l1_trunk/2, y_l_base, r'$\mathrm{TL}_1$', fontsize=9.2, fontweight='bold',
                   color='#FFFFFF', ha='center', va='center', zorder=5)
    draw_microstrip_bias(ax_layout, x2_bias, is_new=True)

    # 箭头 2 -> 3
    ax_graph.annotate('', xy=(8.50, y_g_base), xytext=(7.75, y_g_base),
                      arrowprops=dict(arrowstyle='-|> ,head_width=0.40,head_length=0.55', color=C_ARROW, lw=2.4))
    ax_layout.annotate('', xy=(8.50, y_l_base), xytext=(7.75, y_l_base),
                       arrowprops=dict(arrowstyle='-|> ,head_width=0.40,head_length=0.55', color=C_ARROW, lw=2.4))

    # =========================================================================
    # 阶段 3: 端面自适应向下长出二次谐波 SIR 支节 (Grow SIR Harmonic Trap)
    # =========================================================================
    x3_start = 9.00
    x3_bias = x3_start + 0.28
    x3_end = x3_start + l1_trunk
    # --- 二部图 ---
    x3_n1 = x3_bias
    x3_tl1 = x3_start + l1_trunk / 2 + 0.10
    x3_n2 = x3_end
    ax_graph.plot([x3_n1, x3_n2], [y_g_base, y_g_base], color=C_LINE, lw=1.8, zorder=2)
    ax_graph.add_patch(patches.Circle((x3_n1, y_g_base), r_node, facecolor=C_NODE_NET, edgecolor='#9F1239', lw=1.1, zorder=4))
    ax_graph.text(x3_n1, y_g_base, r'$N_1$', fontsize=6.8, fontweight='bold', color='#FFFFFF', ha='center', va='center', zorder=5)
    ax_graph.add_patch(patches.Circle((x3_tl1, y_g_base), r_node, facecolor=C_NODE_TL, edgecolor='#0F172A', lw=1.1, zorder=4))
    ax_graph.text(x3_tl1, y_g_base, r'$\mathrm{TL}_1$', fontsize=5.8, fontweight='bold', color='#FFFFFF', ha='center', va='center', zorder=5)
    ax_graph.add_patch(patches.Circle((x3_n2, y_g_base), r_node, facecolor=C_NODE_NET, edgecolor='#9F1239', lw=1.1, zorder=4))
    ax_graph.text(x3_n2, y_g_base, r'$N_2$', fontsize=6.8, fontweight='bold', color='#FFFFFF', ha='center', va='center', zorder=5)
    draw_graph_bias(ax_graph, x3_n1, is_new=False)
    draw_graph_sir_stub(ax_graph, x3_n2, is_new=True)

    # --- 微带版图 ---
    ax_layout.add_patch(patches.Rectangle((x3_start, y_l_base - w1_trunk/2), l1_trunk, w1_trunk,
                                          facecolor=C_COPPER, edgecolor=C_COPPER_EDGE, lw=1.5, zorder=3))
    ax_layout.text(x3_start + l1_trunk/2, y_l_base, r'$\mathrm{TL}_1$', fontsize=9.2, fontweight='bold',
                   color='#FFFFFF', ha='center', va='center', zorder=5)
    draw_microstrip_bias(ax_layout, x3_bias, is_new=False)
    draw_microstrip_sir_stub(ax_layout, x3_end, is_new=True)

    # 箭头 3 -> 4
    ax_graph.annotate('', xy=(12.60, y_g_base), xytext=(11.85, y_g_base),
                      arrowprops=dict(arrowstyle='-|> ,head_width=0.40,head_length=0.55', color=C_ARROW, lw=2.4))
    ax_layout.annotate('', xy=(12.60, y_l_base), xytext=(11.85, y_l_base),
                       arrowprops=dict(arrowstyle='-|> ,head_width=0.40,head_length=0.55', color=C_ARROW, lw=2.4))

    # =========================================================================
    # 阶段 4: 前向顺延第 2 节主干阻抗阶梯 TL2 (SRFT Forward Cascade TL2)
    # =========================================================================
    x4_start = 13.10
    x4_bias = x4_start + 0.28
    x4_tl1_end = x4_start + l1_trunk
    # --- 二部图 ---
    x4_n1 = x4_bias
    x4_tl1 = x4_start + l1_trunk / 2 + 0.10
    x4_n2 = x4_tl1_end
    x4_tl2 = x4_n2 + 0.75
    x4_n3 = x4_n2 + 1.50

    ax_graph.plot([x4_n1, x4_n3], [y_g_base, y_g_base], color=C_LINE, lw=1.8, zorder=2)
    ax_graph.add_patch(patches.Circle((x4_n1, y_g_base), r_node, facecolor=C_NODE_NET, edgecolor='#9F1239', lw=1.1, zorder=4))
    ax_graph.text(x4_n1, y_g_base, r'$N_1$', fontsize=6.8, fontweight='bold', color='#FFFFFF', ha='center', va='center', zorder=5)
    ax_graph.add_patch(patches.Circle((x4_tl1, y_g_base), r_node, facecolor=C_NODE_TL, edgecolor='#0F172A', lw=1.1, zorder=4))
    ax_graph.text(x4_tl1, y_g_base, r'$\mathrm{TL}_1$', fontsize=5.8, fontweight='bold', color='#FFFFFF', ha='center', va='center', zorder=5)
    ax_graph.add_patch(patches.Circle((x4_n2, y_g_base), r_node, facecolor=C_NODE_NET, edgecolor='#9F1239', lw=1.1, zorder=4))
    ax_graph.text(x4_n2, y_g_base, r'$N_2$', fontsize=6.8, fontweight='bold', color='#FFFFFF', ha='center', va='center', zorder=5)
    draw_graph_bias(ax_graph, x4_n1, is_new=False)
    draw_graph_sir_stub(ax_graph, x4_n2, is_new=False)

    # 新长出的 TL2 (亮金)
    ax_graph.add_patch(patches.Circle((x4_tl2, y_g_base), r_node, facecolor=C_NODE_NEW, edgecolor=C_EDGE_NEW, lw=1.2, zorder=4))
    ax_graph.text(x4_tl2, y_g_base, r'$\mathrm{TL}_2$', fontsize=5.8, fontweight='bold', color='#FFFFFF', ha='center', va='center', zorder=5)
    # N3 节点
    ax_graph.add_patch(patches.Circle((x4_n3, y_g_base), r_node, facecolor=C_NODE_NET, edgecolor='#9F1239', lw=1.1, zorder=4))
    ax_graph.text(x4_n3, y_g_base, r'$N_3$', fontsize=6.8, fontweight='bold', color='#FFFFFF', ha='center', va='center', zorder=5)

    # --- 微带版图 ---
    ax_layout.add_patch(patches.Rectangle((x4_start, y_l_base - w1_trunk/2), l1_trunk, w1_trunk,
                                          facecolor=C_COPPER, edgecolor=C_COPPER_EDGE, lw=1.5, zorder=3))
    ax_layout.text(x4_start + l1_trunk/2, y_l_base, r'$\mathrm{TL}_1$', fontsize=9.2, fontweight='bold',
                   color='#FFFFFF', ha='center', va='center', zorder=5)
    draw_microstrip_bias(ax_layout, x4_bias, is_new=False)
    draw_microstrip_sir_stub(ax_layout, x4_tl1_end, is_new=False)

    # 顺延长出 TL2 (亮金)
    ax_layout.add_patch(patches.Rectangle((x4_tl1_end, y_l_base - w_fwd1/2), l_fwd1, w_fwd1,
                                          facecolor=C_COPPER_NEW, edgecolor=C_COPPER_EDGE, lw=1.3, zorder=3))
    ax_layout.text(x4_tl1_end + l_fwd1/2, y_l_base, r'$\mathrm{TL}_2$', fontsize=8.2, fontweight='bold',
                   color='#FFFFFF', ha='center', va='center', zorder=5)

    # 箭头 4 -> 5 (精确放置在 Stage 4 末端与 Stage 5 起点之间，绝对杜绝碰撞)
    # Stage 4 microstrip ends at: 13.10 + 2.40 + 1.15 = 16.65
    # Stage 4 graph ends at: 13.10 + 2.40 + 1.50 = 17.00
    # Stage 5 starts at: 18.20
    # Arrow interval: 17.30 -> 17.90
    ax_graph.annotate('', xy=(17.90, y_g_base), xytext=(17.30, y_g_base),
                      arrowprops=dict(arrowstyle='-|> ,head_width=0.40,head_length=0.55', color=C_ARROW, lw=2.4))
    ax_layout.annotate('', xy=(17.90, y_l_base), xytext=(17.30, y_l_base),
                       arrowprops=dict(arrowstyle='-|> ,head_width=0.40,head_length=0.55', color=C_ARROW, lw=2.4))

    # =========================================================================
    # 阶段 5: 前向顺延第 3 节主干阻抗阶梯 TL3 收敛 (SRFT Forward Cascade TL3)
    # =========================================================================
    x5_start = 18.30
    x5_bias = x5_start + 0.28
    x5_tl1_end = x5_start + l1_trunk
    x5_tl2_end = x5_tl1_end + l_fwd1
    # --- 二部图 ---
    x5_n1 = x5_bias
    x5_tl1 = x5_start + l1_trunk / 2 + 0.10
    x5_n2 = x5_tl1_end
    x5_tl2 = x5_n2 + 0.70
    x5_n3 = x5_n2 + 1.40
    x5_tl3 = x5_n3 + 0.70
    x5_n4 = x5_n3 + 1.40

    ax_graph.plot([x5_n1, x5_n4], [y_g_base, y_g_base], color=C_LINE, lw=1.8, zorder=2)
    ax_graph.add_patch(patches.Circle((x5_n1, y_g_base), r_node, facecolor=C_NODE_NET, edgecolor='#9F1239', lw=1.1, zorder=4))
    ax_graph.text(x5_n1, y_g_base, r'$N_1$', fontsize=6.8, fontweight='bold', color='#FFFFFF', ha='center', va='center', zorder=5)
    ax_graph.add_patch(patches.Circle((x5_tl1, y_g_base), r_node, facecolor=C_NODE_TL, edgecolor='#0F172A', lw=1.1, zorder=4))
    ax_graph.text(x5_tl1, y_g_base, r'$\mathrm{TL}_1$', fontsize=5.8, fontweight='bold', color='#FFFFFF', ha='center', va='center', zorder=5)
    ax_graph.add_patch(patches.Circle((x5_n2, y_g_base), r_node, facecolor=C_NODE_NET, edgecolor='#9F1239', lw=1.1, zorder=4))
    ax_graph.text(x5_n2, y_g_base, r'$N_2$', fontsize=6.8, fontweight='bold', color='#FFFFFF', ha='center', va='center', zorder=5)
    draw_graph_bias(ax_graph, x5_n1, is_new=False)
    draw_graph_sir_stub(ax_graph, x5_n2, is_new=False)

    # 已有 TL2 (转为深板岩黑)
    ax_graph.add_patch(patches.Circle((x5_tl2, y_g_base), r_node, facecolor=C_NODE_TL, edgecolor='#0F172A', lw=1.1, zorder=4))
    ax_graph.text(x5_tl2, y_g_base, r'$\mathrm{TL}_2$', fontsize=5.8, fontweight='bold', color='#FFFFFF', ha='center', va='center', zorder=5)
    ax_graph.add_patch(patches.Circle((x5_n3, y_g_base), r_node, facecolor=C_NODE_NET, edgecolor='#9F1239', lw=1.1, zorder=4))
    ax_graph.text(x5_n3, y_g_base, r'$N_3$', fontsize=6.8, fontweight='bold', color='#FFFFFF', ha='center', va='center', zorder=5)

    # 新长出的 TL3 (亮金)
    ax_graph.add_patch(patches.Circle((x5_tl3, y_g_base), r_node, facecolor=C_NODE_NEW, edgecolor=C_EDGE_NEW, lw=1.2, zorder=4))
    ax_graph.text(x5_tl3, y_g_base, r'$\mathrm{TL}_3$', fontsize=5.8, fontweight='bold', color='#FFFFFF', ha='center', va='center', zorder=5)
    ax_graph.add_patch(patches.Circle((x5_n4, y_g_base), r_node, facecolor=C_NODE_NET, edgecolor='#9F1239', lw=1.1, zorder=4))
    ax_graph.text(x5_n4, y_g_base, r'$N_4$', fontsize=6.8, fontweight='bold', color='#FFFFFF', ha='center', va='center', zorder=5)

    # --- 微带版图 ---
    ax_layout.add_patch(patches.Rectangle((x5_start, y_l_base - w1_trunk/2), l1_trunk, w1_trunk,
                                          facecolor=C_COPPER, edgecolor=C_COPPER_EDGE, lw=1.5, zorder=3))
    ax_layout.text(x5_start + l1_trunk/2, y_l_base, r'$\mathrm{TL}_1$', fontsize=9.2, fontweight='bold',
                   color='#FFFFFF', ha='center', va='center', zorder=5)
    draw_microstrip_bias(ax_layout, x5_bias, is_new=False)
    draw_microstrip_sir_stub(ax_layout, x5_tl1_end, is_new=False)

    # 已有的 TL2 (转为铜褐色)
    ax_layout.add_patch(patches.Rectangle((x5_tl1_end, y_l_base - w_fwd1/2), l_fwd1, w_fwd1,
                                          facecolor=C_COPPER, edgecolor=C_COPPER_EDGE, lw=1.3, zorder=3))
    ax_layout.text(x5_tl1_end + l_fwd1/2, y_l_base, r'$\mathrm{TL}_2$', fontsize=8.2, fontweight='bold',
                   color='#FFFFFF', ha='center', va='center', zorder=5)

    # 新长出的 TL3 (亮金)
    ax_layout.add_patch(patches.Rectangle((x5_tl2_end, y_l_base - w_fwd2/2), l_fwd2, w_fwd2,
                                          facecolor=C_COPPER_NEW, edgecolor=C_COPPER_EDGE, lw=1.3, zorder=3))
    ax_layout.text(x5_tl2_end + l_fwd2/2, y_l_base, r'$\mathrm{TL}_3$', fontsize=8.2, fontweight='bold',
                   color='#FFFFFF', ha='center', va='center', zorder=5)

    plt.subplots_adjust(left=0.01, right=0.99, top=0.98, bottom=0.02, hspace=0.04)

    # 导出至独立评审与论文图库目录
    target_dirs = [
        Path(r"d:\study\research\project\HFSS\Growable_Irregular_Network\tools\figure_sources\standalone_growth_lifecycle"),
        Path(r"d:\study\research\project\HFSS\Growable_Irregular_Network\paper_draft\figures"),
        Path(r"d:\study\research\project\HFSS\Growable_Irregular_Network\paper_draft\zh\figures")
    ]

    for d in target_dirs:
        d.mkdir(parents=True, exist_ok=True)
        # 兼容 Fig01 与 Fig03 两种命名规范
        plt.savefig(d / "Fig01_Lifecycle_Dual_Domain.png", dpi=300, bbox_inches='tight')
        plt.savefig(d / "Fig01_Lifecycle_Dual_Domain.pdf", bbox_inches='tight')
        plt.savefig(d / "Fig03_Lifecycle_Dual_Domain.png", dpi=300, bbox_inches='tight')
        plt.savefig(d / "Fig03_Lifecycle_Dual_Domain.pdf", bbox_inches='tight')

    plt.close()
    print("[Success] 5-step dual-domain lifecycle figure generated and deployed successfully!")


if __name__ == '__main__':
    draw_5step_dual_domain_lifecycle()
