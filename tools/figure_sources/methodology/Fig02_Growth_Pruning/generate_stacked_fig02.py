# -*- coding: utf-8 -*-
"""
Figure 2: Three Core Physical Directional Growth Operators Stacked (三大核心物理定向生长算子垂直三联图)
IEEE Transactions / Letters 标准单栏排版 (宽度严格锁定 3.5 英寸 / 88.9 mm)
版本二十五重构要求：
1. 彻底解除 set_aspect('equal') 机械锁死，消除画布左右超 60% 死白虚空；
2. 紧贴微带外轮廓与二部图节点边界，大幅放大微带铜皮块与拓扑节点；
3. 左右分栏紧凑撑满单栏 3.5 英寸宽度，呈现顶刊高密度密实工科质感。

自上而下顺序严格对齐正文：
(a) 偏置低通扼流支路定向生成 (Bias Choke Adaptive Growth)
(b) 谐波与去电抗支路定向挂载 (Harmonic Stub Adaptive Mounting)
(c) 主干阻抗阶梯自由顺延 (Mainline Cascade Growth)
每一行左侧为【拓扑图论域 (二部图)】，右侧为【物理微带域 (版图)】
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
ZH_FIG_DIR.mkdir(parents=True, exist_ok=True)
PAPER_FIG_DIR = Path(r"d:\study\research\project\HFSS\Growable_Irregular_Network\paper_draft\figures")
PAPER_FIG_DIR.mkdir(parents=True, exist_ok=True)

# 顶刊经典微波配色
C_NODE_TL = '#1E293B'       # 深板岩黑 (元件节点 TL)
C_NODE_NET = '#BE123C'      # 典雅暗深红 (网络连接节点 N)
C_NODE_CAP = '#C2410C'      # 经典深橙 (电容元件 C)
C_LINE = '#334155'          # 稳重深灰走线
C_TEXT = '#0F172A'          # 正文字体深黑
C_ACCENT_BLUE = '#1D4ED8'   # 导向蓝
C_COPPER = '#D97706'        # 质感覆铜琥珀金
C_COPPER_NEW = '#F59E0B'    # 新生微带亮琥珀金
C_COPPER_EDGE = '#78350F'   # 覆铜边界暗金

def generate_stacked_fig02():
    # 3行2列，高度 4.8 英寸，宽度严格 3.5 英寸 (88.9 mm)，消除大面积空白
    fig, axes = plt.subplots(3, 2, figsize=(3.5, 4.8), dpi=300)
    fig.patch.set_facecolor('#FFFFFF')
    # 极紧凑边距，将内容推满四周边界
    fig.subplots_adjust(left=0.01, right=0.99, top=0.96, bottom=0.02, hspace=0.20, wspace=0.04)

    for r_idx in range(3):
        for c_idx in range(2):
            ax = axes[r_idx, c_idx]
            ax.set_facecolor('#FFFFFF')
            # 彻底去除 set_aspect('equal')，使用满屏坐标系
            ax.axis('off')

    # =========================================================================
    # 第一行: (a) 偏置低通扼流支路定向生成
    # =========================================================================
    ax_a1, ax_a2 = axes[0, 0], axes[0, 1]

    # --- 左侧 (a) 图论域 ---
    ax_a1.set_xlim(0, 10.0)
    ax_a1.set_ylim(0, 10.0)
    ax_a1.text(0.1, 9.7, "(a) 偏置扼流 (二部图)", fontsize=7.2, fontweight='bold', color=C_TEXT, va='top', ha='left')

    r_node = 0.58
    y_before_a = 8.2
    # 初始单线状态：N1 - TL1 - N2
    xs_a = [1.5, 5.0, 8.5]
    ax_a1.plot([xs_a[0], xs_a[-1]], [y_before_a, y_before_a], color=C_LINE, lw=1.8, zorder=2)
    ax_a1.add_patch(patches.Circle((xs_a[0], y_before_a), r_node, facecolor=C_NODE_NET, edgecolor='#9F1239', lw=1.1, zorder=4))
    ax_a1.text(xs_a[0], y_before_a, 'N1', fontsize=6.2, fontweight='bold', color='#FFFFFF', ha='center', va='center', zorder=5)
    ax_a1.add_patch(patches.Circle((xs_a[1], y_before_a), r_node, facecolor=C_NODE_TL, edgecolor='#0F172A', lw=1.1, zorder=4))
    ax_a1.text(xs_a[1], y_before_a, 'TL1', fontsize=5.2, fontweight='bold', color='#FFFFFF', ha='center', va='center', zorder=5)
    ax_a1.add_patch(patches.Circle((xs_a[2], y_before_a), r_node, facecolor=C_NODE_NET, edgecolor='#9F1239', lw=1.1, zorder=4))
    ax_a1.text(xs_a[2], y_before_a, 'N2', fontsize=6.2, fontweight='bold', color='#FFFFFF', ha='center', va='center', zorder=5)

    # 导向箭头 (短粗饱满)
    ax_a1.annotate('', xy=(7.2, 3.8), xytext=(7.2, 6.6),
                   arrowprops=dict(arrowstyle='-|> ,head_width=0.26,head_length=0.38', color=C_ACCENT_BLUE, lw=1.6))

    # 生长后状态
    y_after_a = 1.4
    y_tl_b = 3.8
    y_p3 = 6.2
    x_c = 1.5
    x_cbp = 3.7
    x_gnd = 5.8

    ax_a1.plot([xs_a[0], xs_a[-1]], [y_after_a, y_after_a], color=C_LINE, lw=1.8, zorder=2)
    ax_a1.plot([x_c, x_c], [y_after_a, y_p3], color=C_LINE, lw=1.8, zorder=2)
    ax_a1.plot([x_c, x_gnd], [y_p3, y_p3], color=C_LINE, lw=1.8, zorder=2)

    ax_a1.add_patch(patches.Circle((x_c, y_after_a), r_node, facecolor=C_NODE_NET, edgecolor='#9F1239', lw=1.1, zorder=4))
    ax_a1.text(x_c, y_after_a, 'N1', fontsize=6.2, fontweight='bold', color='#FFFFFF', ha='center', va='center', zorder=5)
    ax_a1.add_patch(patches.Circle((xs_a[1], y_after_a), r_node, facecolor=C_NODE_TL, edgecolor='#0F172A', lw=1.1, zorder=4))
    ax_a1.text(xs_a[1], y_after_a, 'TL1', fontsize=5.2, fontweight='bold', color='#FFFFFF', ha='center', va='center', zorder=5)
    ax_a1.add_patch(patches.Circle((xs_a[2], y_after_a), r_node, facecolor=C_NODE_NET, edgecolor='#9F1239', lw=1.1, zorder=4))
    ax_a1.text(xs_a[2], y_after_a, 'N2', fontsize=6.2, fontweight='bold', color='#FFFFFF', ha='center', va='center', zorder=5)

    ax_a1.add_patch(patches.Circle((x_c, y_tl_b), r_node + 0.05, facecolor=C_COPPER_NEW, edgecolor=C_COPPER_EDGE, lw=1.3, zorder=4))
    ax_a1.text(x_c, y_tl_b, r'$\mathrm{TL}_b$', fontsize=5.2, fontweight='bold', color='#FFFFFF', ha='center', va='center', zorder=5)
    ax_a1.add_patch(patches.Circle((x_c, y_p3), r_node, facecolor=C_NODE_NET, edgecolor='#9F1239', lw=1.1, zorder=4))
    ax_a1.text(x_c, y_p3, 'P3', fontsize=6.0, fontweight='bold', color='#FFFFFF', ha='center', va='center', zorder=5)

    ax_a1.add_patch(patches.Circle((x_cbp, y_p3), r_node - 0.05, facecolor=C_NODE_CAP, edgecolor='#9A3412', lw=1.1, zorder=4))
    ax_a1.text(x_cbp, y_p3, r'$C_{\mathrm{bp}}$', fontsize=4.8, fontweight='bold', color='#FFFFFF', ha='center', va='center', zorder=5)

    ax_a1.add_patch(patches.Circle((x_gnd, y_p3), r_node - 0.1, facecolor='#334155', edgecolor='#0F172A', lw=1.1, zorder=4))
    ax_a1.text(x_gnd, y_p3, 'GND', fontsize=4.6, fontweight='bold', color='#FFFFFF', ha='center', va='center', zorder=5)

    # --- 右侧 (a) 微带版图域 ---
    ax_a2.set_xlim(0, 10.0)
    ax_a2.set_ylim(0, 10.0)
    ax_a2.text(0.1, 9.7, "微带物理实体", fontsize=7.2, fontweight='bold', color=C_TEXT, va='top', ha='left')

    # 生长前微带 TL1
    l_m1 = 7.5
    w_m1 = 1.3
    x_m1 = 1.2
    ax_a2.add_patch(patches.Rectangle((x_m1, y_before_a - w_m1/2), l_m1, w_m1,
                                      facecolor=C_COPPER, edgecolor=C_COPPER_EDGE, lw=1.2, zorder=3))
    ax_a2.text(x_m1 + l_m1/2, y_before_a, r'$\mathrm{TL}_1$', fontsize=7.5, fontweight='bold', color='#FFFFFF', ha='center', va='center', zorder=5)

    ax_a2.annotate('', xy=(7.2, 3.8), xytext=(7.2, 6.6),
                   arrowprops=dict(arrowstyle='-|> ,head_width=0.26,head_length=0.38', color=C_ACCENT_BLUE, lw=1.6))

    # 生长后微带与偏置分支
    ax_a2.add_patch(patches.Rectangle((x_m1, y_after_a - w_m1/2), l_m1, w_m1,
                                      facecolor=C_COPPER, edgecolor=C_COPPER_EDGE, lw=1.2, zorder=3))
    ax_a2.text(x_m1 + l_m1/2, y_after_a, r'$\mathrm{TL}_1$', fontsize=7.5, fontweight='bold', color='#FFFFFF', ha='center', va='center', zorder=5)

    w_b1 = 0.55
    l_b1 = 3.2
    x_b1 = x_m1 + 0.35
    y_b1 = y_after_a + w_m1/2
    ax_a2.add_patch(patches.Rectangle((x_b1, y_b1), w_b1, l_b1,
                                      facecolor=C_COPPER_NEW, edgecolor=C_COPPER_EDGE, lw=1.2, zorder=4))

    w_b2 = 1.1
    l_b2 = 2.5
    x_b2 = x_b1
    y_b2 = y_b1 + l_b1
    ax_a2.add_patch(patches.Rectangle((x_b2, y_b2), l_b2, w_b2,
                                      facecolor=C_COPPER_NEW, edgecolor=C_COPPER_EDGE, lw=1.2, zorder=4))

    # 电容与过孔
    x_cap = x_b2 + l_b2
    y_cap = y_b2 - 0.1
    w_cap = 1.3
    h_cap = 1.3
    ax_a2.add_patch(patches.Rectangle((x_cap, y_cap), w_cap, h_cap,
                                      facecolor='#E2E8F0', edgecolor='#64748B', lw=1.1, zorder=4))
    ax_a2.text(x_cap + w_cap/2, y_cap + h_cap/2, r'$C_{\mathrm{bp}}$',
               fontsize=6.0, fontweight='bold', color='#1E293B', ha='center', va='center', zorder=6)

    r_via = 0.36
    x_via = x_cap + w_cap/2
    y_via = y_cap - 0.9
    ax_a2.plot([x_via, x_via], [y_cap, y_via], color='#64748B', lw=1.2, zorder=3)
    ax_a2.add_patch(patches.Circle((x_via, y_via), r_via, facecolor='#334155', edgecolor='#0F172A', lw=1.1, zorder=5))
    ax_a2.text(x_via + 0.6, y_via, 'GND', fontsize=5.0, fontweight='bold', color='#334155', va='center')


    # =========================================================================
    # 第二行: (b) 谐波与去电抗支路定向挂载
    # =========================================================================
    ax_b1, ax_b2 = axes[1, 0], axes[1, 1]

    # --- 左侧 (b) 图论域 ---
    ax_b1.set_xlim(0, 10.0)
    ax_b1.set_ylim(0, 10.0)
    ax_b1.text(0.1, 9.7, "(b) 谐波支节 (二部图)", fontsize=7.2, fontweight='bold', color=C_TEXT, va='top', ha='left')

    y_before_b = 8.0
    xs_hb = [1.2, 3.7, 6.2, 8.8]
    ax_b1.plot([xs_hb[0], xs_hb[-1]], [y_before_b, y_before_b], color=C_LINE, lw=1.8, zorder=2)
    for idx, (x_pos, name, col) in enumerate([(xs_hb[0], 'N1', C_NODE_NET), (xs_hb[1], 'TL1', C_NODE_TL),
                                              (xs_hb[2], 'N2', C_NODE_NET), (xs_hb[3], 'TL2', C_NODE_TL)]):
        ax_b1.add_patch(patches.Circle((x_pos, y_before_b), r_node, facecolor=col, edgecolor='#0F172A' if col==C_NODE_TL else '#9F1239', lw=1.1, zorder=4))
        ax_b1.text(x_pos, y_before_b, name, fontsize=5.6, fontweight='bold', color='#FFFFFF', ha='center', va='center', zorder=5)

    ax_b1.annotate('', xy=(3.7, 3.8), xytext=(3.7, 6.4),
                   arrowprops=dict(arrowstyle='-|> ,head_width=0.26,head_length=0.38', color=C_ACCENT_BLUE, lw=1.6))

    y_after_b = 1.4
    y_stub_tl = 3.8
    y_stub_net = 6.0
    ax_b1.plot([xs_hb[0], xs_hb[-1]], [y_after_b, y_after_b], color=C_LINE, lw=1.8, zorder=2)
    ax_b1.plot([xs_hb[2], xs_hb[2]], [y_after_b, y_stub_net], color=C_LINE, lw=1.8, zorder=2)

    for idx, (x_pos, name, col) in enumerate([(xs_hb[0], 'N1', C_NODE_NET), (xs_hb[1], 'TL1', C_NODE_TL),
                                              (xs_hb[2], 'N2', C_NODE_NET), (xs_hb[3], 'TL2', C_NODE_TL)]):
        ax_b1.add_patch(patches.Circle((x_pos, y_after_b), r_node, facecolor=col, edgecolor='#0F172A' if col==C_NODE_TL else '#9F1239', lw=1.1, zorder=4))
        ax_b1.text(x_pos, y_after_b, name, fontsize=5.6, fontweight='bold', color='#FFFFFF', ha='center', va='center', zorder=5)

    ax_b1.add_patch(patches.Circle((xs_hb[2], y_stub_tl), r_node + 0.05, facecolor=C_COPPER_NEW, edgecolor=C_COPPER_EDGE, lw=1.3, zorder=4))
    ax_b1.text(xs_hb[2], y_stub_tl, r'$\mathrm{TL}_s$', fontsize=5.5, fontweight='bold', color='#FFFFFF', ha='center', va='center', zorder=5)
    ax_b1.add_patch(patches.Circle((xs_hb[2], y_stub_net), 0.40, facecolor='#475569', edgecolor='#1E293B', lw=1.1, zorder=4))

    # --- 右侧 (b) 微带版图域 ---
    ax_b2.set_xlim(0, 10.0)
    ax_b2.set_ylim(0, 10.0)
    ax_b2.text(0.1, 9.7, "微带物理实体", fontsize=7.2, fontweight='bold', color=C_TEXT, va='top', ha='left')

    x_hm1 = 1.0
    l_hm1 = 4.0
    w_hm1 = 1.5
    x_hm2 = x_hm1 + l_hm1
    l_hm2 = 4.0
    w_hm2 = 1.1

    ax_b2.add_patch(patches.Rectangle((x_hm1, y_before_b - w_hm1/2), l_hm1, w_hm1,
                                      facecolor=C_COPPER, edgecolor=C_COPPER_EDGE, lw=1.2, zorder=3))
    ax_b2.text(x_hm1 + l_hm1/2, y_before_b, r'$\mathrm{TL}_1$', fontsize=7.5, fontweight='bold', color='#FFFFFF', ha='center', va='center', zorder=5)
    ax_b2.add_patch(patches.Rectangle((x_hm2, y_before_b - w_hm2/2), l_hm2, w_hm2,
                                      facecolor=C_COPPER, edgecolor=C_COPPER_EDGE, lw=1.2, zorder=3))
    ax_b2.text(x_hm2 + l_hm2/2, y_before_b, r'$\mathrm{TL}_2$', fontsize=7.5, fontweight='bold', color='#FFFFFF', ha='center', va='center', zorder=5)

    ax_b2.annotate('', xy=(3.7, 3.8), xytext=(3.7, 6.4),
                   arrowprops=dict(arrowstyle='-|> ,head_width=0.26,head_length=0.38', color=C_ACCENT_BLUE, lw=1.6))

    ax_b2.add_patch(patches.Rectangle((x_hm1, y_after_b - w_hm1/2), l_hm1, w_hm1,
                                      facecolor=C_COPPER, edgecolor=C_COPPER_EDGE, lw=1.2, zorder=3))
    ax_b2.text(x_hm1 + l_hm1/2, y_after_b, r'$\mathrm{TL}_1$', fontsize=7.5, fontweight='bold', color='#FFFFFF', ha='center', va='center', zorder=5)
    ax_b2.add_patch(patches.Rectangle((x_hm2, y_after_b - w_hm2/2), l_hm2, w_hm2,
                                      facecolor=C_COPPER, edgecolor=C_COPPER_EDGE, lw=1.2, zorder=3))
    ax_b2.text(x_hm2 + l_hm2/2, y_after_b, r'$\mathrm{TL}_2$', fontsize=7.5, fontweight='bold', color='#FFFFFF', ha='center', va='center', zorder=5)

    # 挂载垂直谐波支节
    w_s = 1.0
    l_s = 3.6
    x_s = x_hm2 - w_s/2
    y_s = y_after_b + w_hm1/2
    ax_b2.add_patch(patches.Rectangle((x_s, y_s), w_s, l_s,
                                      facecolor=C_COPPER_NEW, edgecolor=C_COPPER_EDGE, lw=1.3, zorder=4))
    ax_b2.text(x_s + w_s/2, y_s + l_s/2, r'$\mathrm{TL}_s$', fontsize=7.5, fontweight='bold', color='#FFFFFF', ha='center', va='center', zorder=5)


    # =========================================================================
    # 第三行: (c) 主干阻抗阶梯自由顺延
    # =========================================================================
    ax_c1, ax_c2 = axes[2, 0], axes[2, 1]

    # --- 左侧 (c) 图论域 ---
    ax_c1.set_xlim(0, 10.0)
    ax_c1.set_ylim(0, 10.0)
    ax_c1.text(0.1, 9.7, "(c) 主干顺延 (二部图)", fontsize=7.2, fontweight='bold', color=C_TEXT, va='top', ha='left')

    y_before_c = 7.5
    ax_c1.plot([2.5, 7.5], [y_before_c, y_before_c], color=C_LINE, lw=1.8, zorder=2)
    for x_pos, name, col in [(2.5, 'N1', C_NODE_NET), (5.0, 'TL1', C_NODE_TL), (7.5, 'N2', C_NODE_NET)]:
        ax_c1.add_patch(patches.Circle((x_pos, y_before_c), r_node, facecolor=col, edgecolor='#0F172A' if col==C_NODE_TL else '#9F1239', lw=1.1, zorder=4))
        ax_c1.text(x_pos, y_before_c, name, fontsize=5.6, fontweight='bold', color='#FFFFFF', ha='center', va='center', zorder=5)

    ax_c1.annotate('', xy=(5.0, 3.2), xytext=(5.0, 5.8),
                   arrowprops=dict(arrowstyle='-|> ,head_width=0.26,head_length=0.38', color=C_ACCENT_BLUE, lw=1.6))

    y_after_c = 1.8
    xs_c = [1.0, 3.0, 5.0, 7.0, 9.0]
    ax_c1.plot([xs_c[0], xs_c[-1]], [y_after_c, y_after_c], color=C_LINE, lw=1.8, zorder=2)
    for x_pos, name, col in [(xs_c[0], 'N1', C_NODE_NET), (xs_c[1], 'TL1', C_NODE_TL),
                             (xs_c[2], 'N2', C_NODE_NET), (xs_c[3], 'TL2', C_COPPER_NEW), (xs_c[4], 'N3', C_NODE_NET)]:
        edge_c = C_COPPER_EDGE if col==C_COPPER_NEW else ('#0F172A' if col==C_NODE_TL else '#9F1239')
        ax_c1.add_patch(patches.Circle((x_pos, y_after_c), r_node + (0.05 if col==C_COPPER_NEW else 0), facecolor=col, edgecolor=edge_c, lw=1.2, zorder=4))
        ax_c1.text(x_pos, y_after_c, name, fontsize=5.6, fontweight='bold', color='#FFFFFF', ha='center', va='center', zorder=5)

    # --- 右侧 (c) 微带版图域 ---
    ax_c2.set_xlim(0, 10.0)
    ax_c2.set_ylim(0, 10.0)
    ax_c2.text(0.1, 9.7, "微带物理实体", fontsize=7.2, fontweight='bold', color=C_TEXT, va='top', ha='left')

    w1_h = 1.5
    l1_w = 4.8
    x1_start = 2.6
    ax_c2.add_patch(patches.Rectangle((x1_start, y_before_c - w1_h/2), l1_w, w1_h,
                                      facecolor=C_COPPER, edgecolor=C_COPPER_EDGE, lw=1.2, zorder=3))
    ax_c2.text(x1_start + l1_w/2, y_before_c, r'$\mathrm{TL}_1$', fontsize=7.5, fontweight='bold', color='#FFFFFF', ha='center', va='center', zorder=5)

    ax_c2.annotate('', xy=(5.0, 3.2), xytext=(5.0, 5.8),
                   arrowprops=dict(arrowstyle='-|> ,head_width=0.26,head_length=0.38', color=C_ACCENT_BLUE, lw=1.6))

    w2_h = 1.05
    l2_w = 4.0
    x1_after = 0.8
    x2_start = x1_after + l1_w
    ax_c2.add_patch(patches.Rectangle((x1_after, y_after_c - w1_h/2), l1_w, w1_h,
                                      facecolor=C_COPPER, edgecolor=C_COPPER_EDGE, lw=1.2, zorder=3))
    ax_c2.text(x1_after + l1_w/2, y_after_c, r'$\mathrm{TL}_1$', fontsize=7.5, fontweight='bold', color='#FFFFFF', ha='center', va='center', zorder=5)
    ax_c2.add_patch(patches.Rectangle((x2_start, y_after_c - w2_h/2), l2_w, w2_h,
                                      facecolor=C_COPPER_NEW, edgecolor=C_COPPER_EDGE, lw=1.3, zorder=3))
    ax_c2.text(x2_start + l2_w/2, y_after_c, r'$\mathrm{TL}_2$', fontsize=7.5, fontweight='bold', color='#FFFFFF', ha='center', va='center', zorder=5)

    # 保存文件
    png_path = OUT_DIR / "Fig02_Growth_Operators_Stacked.png"
    pdf_path = OUT_DIR / "Fig02_Growth_Operators_Stacked.pdf"
    plt.savefig(png_path, dpi=300, bbox_inches='tight', facecolor='#FFFFFF')
    plt.savefig(pdf_path, bbox_inches='tight', facecolor='#FFFFFF')
    plt.close()

    shutil.copy2(png_path, ZH_FIG_DIR / "Fig02_Growth_Operators_Stacked.png")
    shutil.copy2(pdf_path, ZH_FIG_DIR / "Fig02_Growth_Operators_Stacked.pdf")
    shutil.copy2(png_path, PAPER_FIG_DIR / "Fig02_Growth_Operators_Stacked.png")
    shutil.copy2(pdf_path, PAPER_FIG_DIR / "Fig02_Growth_Operators_Stacked.pdf")
    print(f"[成功] 满版紧凑消白单栏垂直三联图 Fig02 已重构并部署全库: {png_path}")

if __name__ == '__main__':
    generate_stacked_fig02()
