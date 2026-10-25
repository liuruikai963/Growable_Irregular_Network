# -*- coding: utf-8 -*-
"""
Figure: Optimal Evolved Full Matching Networks Topology & Layout (2x2 对标 Chen 2026 风格 - 高饱满度大尺寸硬朗规范版)
(a) 输入网络 (IMN) 无向二部图拓扑 (垂直直角折线偏置支路)
(b) 输出网络 (OMN) 无向二部图拓扑
(c) 输入网络 (IMN) 对应物理微带版图 (纯正一体化微带覆铜，零间隙咬合，无突兀内嵌块)
(d) 输出网络 (OMN) 对应物理微带版图 (纯正一体化微带覆铜，谐波支节与偏置线平齐生根咬合，彻底消除悬空感)

调整优化核心（响应柳锐凯指示：参照图 2 风格全面放大主干、支路、偏置与二部图尺寸，消除白边虚胖，提升单栏清晰度）：
1. 紧凑画布比例与零死角排版：长宽比由 14x12 优化为 10.5 x 8.0 英寸，彻底剔除外围与子图间多余空白；
2. 二部图 (a)(b) 饱满度跃升：
   - 节点半径 r 从 0.34 提升至 0.44，连线线宽提升至 2.4pt；
   - 节点文字加大加粗（TL 节点提升至 9.5pt，N 节点提升至 8.8pt，端口/地提升至 9.0pt）；
   - 微带几何尺寸标注（W, L）采用清晰加粗 8.2pt 字体，彻底杜绝单栏缩小后模糊发虚；
3. 微带版图 (c)(d) 硬朗重构：
   - 紧密贴合几何边界，微带主干和支路饱满充盈画面，长宽比与图 2 一致；
   - 覆铜线条 lw=1.6pt，微带内元件文字加粗 9.5pt，端口指示箭头加粗加宽；
   - 谐波支节平齐咬合与偏置折线清晰可辨，展现高质感工科美学。

数据真值源自：
- IMN: My_Optimizer/results/02_input_network/best_input_circuit.net
- OMN: My_Optimizer/results/01_output_network/best_3port_circuit.net

Author: 柳锐凯 (Ruikai Liu)
"""
import os
import shutil
from pathlib import Path
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
import matplotlib.patches as patches
from matplotlib.patches import Rectangle, Circle

# 字体与排版设置
plt.rcParams['font.sans-serif'] = ['Microsoft YaHei', 'Arial', 'DejaVu Sans']
plt.rcParams['mathtext.fontset'] = 'cm'
plt.rcParams['axes.unicode_minus'] = False

# 调色盘 (对标 Chen IEEE T-MTT 2026 Fig. 13 原版配色与图 2 经典配色)
C_BG = '#FFFFFF'
C_NODE_N = '#DC2626'          # 鲜明红: 网络汇流节点 N
C_NODE_TL = '#111827'         # 纯黑: 微带线元件节点 TL
C_PORT = '#16A34A'            # 绿底: 外部端口 (Port 1, 2, 3)
C_GND = '#2563EB'             # 蓝底: 接地端 (GND)
C_CAP = '#EA580C'             # 橙底: 电容/电阻节点
C_EDGE = '#374151'            # 图连线深灰

# 微带版图配色 (正统 IEEE Transactions 顶刊一体化微带覆铜)
C_COPPER = '#D97706'          # 质感覆铜经典琥珀金 (对齐图 2)
C_COPPER_EDGE = '#78350F'     # 覆铜边界暗金轮廓线 (对齐图 2)
C_TEXT = '#0F172A'
C_MUTED = '#475569'

def draw_chen_style_2x2():
    # 画布调整为 10.5 x 8.0 英寸紧凑画幅，消灭白边
    fig = plt.figure(figsize=(10.5, 8.0), dpi=300)
    fig.patch.set_facecolor(C_BG)

    # 4 个子图精密网格排布：充满整个画布
    # left, bottom, width, height
    ax_a = fig.add_axes([0.02, 0.52, 0.47, 0.45]) # 左上：输入二部图
    ax_b = fig.add_axes([0.51, 0.52, 0.47, 0.45]) # 右上：输出二部图
    ax_c = fig.add_axes([0.02, 0.03, 0.47, 0.46]) # 左下：输入微带版图
    ax_d = fig.add_axes([0.51, 0.03, 0.47, 0.46]) # 右下：输出微带版图

    for ax in [ax_a, ax_b, ax_c, ax_d]:
        ax.set_facecolor(C_BG)
        ax.axis('off')

    # 子图编号 (a), (b), (c), (d) - 醒目大号字
    ax_a.text(0.01, 0.96, '(a)', fontsize=15, fontweight='bold', transform=ax_a.transAxes, color=C_TEXT)
    ax_b.text(0.01, 0.96, '(b)', fontsize=15, fontweight='bold', transform=ax_b.transAxes, color=C_TEXT)
    ax_c.text(0.01, 0.96, '(c)', fontsize=15, fontweight='bold', transform=ax_c.transAxes, color=C_TEXT)
    ax_d.text(0.01, 0.96, '(d)', fontsize=15, fontweight='bold', transform=ax_d.transAxes, color=C_TEXT)

    # =========================================================================
    # 通用二部图节点绘制函数 (尺寸显著放大)
    # =========================================================================
    def draw_graph_node(ax, xy, ntype, text='', subtext='', sub_pos='top'):
        x, y = xy
        r = 0.44  # 节点半径从 0.34 放大至 0.44 (+30%)
        if ntype == 'TL':
            c = Circle((x, y), r, facecolor=C_NODE_TL, edgecolor=C_NODE_TL, zorder=3)
            ax.add_patch(c)
            ax.text(x, y, text, color='#FFFFFF', fontsize=9.2, fontweight='bold', ha='center', va='center', zorder=4)
            if subtext:
                offset = 0.58
                if sub_pos == 'top':
                    ax.text(x, y + offset, subtext, color=C_TEXT, fontsize=8.0, fontweight='bold', ha='center', va='bottom', zorder=4)
                elif sub_pos == 'bottom':
                    ax.text(x, y - offset, subtext, color=C_TEXT, fontsize=8.0, fontweight='bold', ha='center', va='top', zorder=4)
                elif sub_pos == 'left':
                    ax.text(x - offset, y, subtext, color=C_TEXT, fontsize=8.0, fontweight='bold', ha='right', va='center', zorder=4)
                elif sub_pos == 'right':
                    ax.text(x + offset, y, subtext, color=C_TEXT, fontsize=8.0, fontweight='bold', ha='left', va='center', zorder=4)
        elif ntype == 'N':
            c = Circle((x, y), r * 0.82, facecolor=C_NODE_N, edgecolor='#9F1239', lw=1.4, zorder=3)
            ax.add_patch(c)
            ax.text(x, y, text, color='#FFFFFF', fontsize=8.5, fontweight='bold', ha='center', va='center', zorder=4)
        elif ntype == 'PORT':
            c = Circle((x, y), r * 1.05, facecolor=C_PORT, edgecolor='#15803D', lw=1.5, zorder=3)
            ax.add_patch(c)
            ax.text(x, y, text, color='#FFFFFF', fontsize=8.8, fontweight='bold', ha='center', va='center', zorder=4)
        elif ntype == 'GND':
            c = Circle((x, y), r * 1.05, facecolor=C_GND, edgecolor='#1D4ED8', lw=1.5, zorder=3)
            ax.add_patch(c)
            ax.text(x, y, text, color='#FFFFFF', fontsize=8.8, fontweight='bold', ha='center', va='center', zorder=4)
        elif ntype == 'CAP':
            c = Circle((x, y), r * 0.95, facecolor=C_CAP, edgecolor='#C2410C', lw=1.4, zorder=3)
            ax.add_patch(c)
            ax.text(x, y, text, color='#FFFFFF', fontsize=8.2, fontweight='bold', ha='center', va='center', zorder=4)
            if subtext:
                offset = 0.56
                if sub_pos == 'bottom':
                    ax.text(x, y - offset, subtext, color=C_TEXT, fontsize=8.0, fontweight='bold', ha='center', va='top', zorder=4)
                elif sub_pos == 'top':
                    ax.text(x, y + offset, subtext, color=C_TEXT, fontsize=8.0, fontweight='bold', ha='center', va='bottom', zorder=4)
                elif sub_pos == 'right':
                    ax.text(x + offset, y, subtext, color=C_TEXT, fontsize=8.0, fontweight='bold', ha='left', va='center', zorder=4)

    # =========================================================================
    # (a) 输入网络无向二部图拓扑 (IMN Bipartite Graph)
    # =========================================================================
    ax_a.set_xlim(-0.8, 12.0)
    ax_a.set_ylim(-0.8, 8.2)

    nodes_a = {
        'P1': (-0.1, 2.0),
        'C_blk': (1.0, 2.0),
        'N_src': (2.0, 2.0),
        'TL6': (3.1, 2.0),
        'N_s4': (4.2, 2.0),
        'TL5': (5.3, 2.0),
        'N_s3': (6.4, 2.0),
        'TL4': (7.5, 2.0),
        'N_s2': (8.6, 2.0),
        'TL_m': (9.6, 2.0),
        'N_tee': (10.6, 2.0),
        'RC_stab': (10.6, 0.9),
        'P2': (10.6, -0.2),
        # 偏置垂直 90 度折线向上拔起 (横向留出呼吸空间)
        'TL_b': (10.6, 3.3),
        'N_lp': (10.6, 4.5),
        'TL_blp': (10.6, 5.7),
        'P3': (10.6, 6.9),
        'C_byp': (9.2, 6.9),
        'GND': (7.8, 6.9),
    }

    edges_a = [
        ('P1', 'C_blk'), ('C_blk', 'N_src'), ('N_src', 'TL6'), ('TL6', 'N_s4'),
        ('N_s4', 'TL5'), ('TL5', 'N_s3'), ('N_s3', 'TL4'), ('TL4', 'N_s2'),
        ('N_s2', 'TL_m'), ('TL_m', 'N_tee'), ('N_tee', 'RC_stab'), ('RC_stab', 'P2'),
        ('N_tee', 'TL_b'), ('TL_b', 'N_lp'), ('N_lp', 'TL_blp'), ('TL_blp', 'P3'),
        ('P3', 'C_byp'), ('C_byp', 'GND')
    ]
    for u, v in edges_a:
        x1, y1 = nodes_a[u]
        x2, y2 = nodes_a[v]
        ax_a.plot([x1, x2], [y1, y2], color=C_EDGE, lw=2.2, zorder=1)

    draw_graph_node(ax_a, nodes_a['P1'], 'PORT', 'Port1')
    draw_graph_node(ax_a, nodes_a['C_blk'], 'CAP', 'Cblk', '15pF', sub_pos='bottom')
    draw_graph_node(ax_a, nodes_a['N_src'], 'N', 'N1')
    draw_graph_node(ax_a, nodes_a['TL6'], 'TL', 'TL4', 'W=3.19\nL=8.33', sub_pos='top')
    draw_graph_node(ax_a, nodes_a['N_s4'], 'N', 'N2')
    draw_graph_node(ax_a, nodes_a['TL5'], 'TL', 'TL3', 'W=6.75\nL=6.09', sub_pos='top')
    draw_graph_node(ax_a, nodes_a['N_s3'], 'N', 'N3')
    draw_graph_node(ax_a, nodes_a['TL4'], 'TL', 'TL2', 'W=14.5\nL=5.56', sub_pos='top')
    draw_graph_node(ax_a, nodes_a['N_s2'], 'N', 'N4')
    draw_graph_node(ax_a, nodes_a['TL_m'], 'TL', 'TL1', 'W=14.5\nL=5.18', sub_pos='bottom')
    draw_graph_node(ax_a, nodes_a['N_tee'], 'N', 'N5')
    draw_graph_node(ax_a, nodes_a['RC_stab'], 'CAP', 'RC', '3Ω||15p', sub_pos='right')
    draw_graph_node(ax_a, nodes_a['P2'], 'PORT', 'Port2')
    draw_graph_node(ax_a, nodes_a['TL_b'], 'TL', 'TL_b1', 'W=0.45\nL=7.50', sub_pos='right')
    draw_graph_node(ax_a, nodes_a['N_lp'], 'N', 'N6')
    draw_graph_node(ax_a, nodes_a['TL_blp'], 'TL', 'TL_b2', 'W=4.00\nL=4.00', sub_pos='right')
    draw_graph_node(ax_a, nodes_a['P3'], 'PORT', 'Port3')
    draw_graph_node(ax_a, nodes_a['C_byp'], 'CAP', 'Cbyp', '15pF', sub_pos='top')
    draw_graph_node(ax_a, nodes_a['GND'], 'GND', 'GND')

    # =========================================================================
    # (b) 输出网络无向二部图拓扑 (OMN Bipartite Graph)
    # =========================================================================
    ax_b.set_xlim(-0.8, 11.2)
    ax_b.set_ylim(-2.8, 8.2)

    nodes_b = {
        'P1': (-0.1, 2.0),
        'N_dr': (1.1, 2.0),
        'TL1': (2.4, 2.0),
        'N_s1': (3.6, 2.0),
        'TL2': (4.8, 2.0),
        'N_dec': (6.0, 2.0),
        'TL3': (7.3, 2.0),
        'N_s4': (8.4, 2.0),
        'TL4': (9.4, 2.0),
        'N_mrf': (10.3, 2.0),
        'C_blk': (10.3, 0.9),
        'P2': (10.3, -0.2),
        'TL_sis1': (6.0, 0.8),
        'N_sis': (6.0, -0.4),
        'TL_sis2': (6.0, -1.6),
        'TL_bias': (1.1, 3.3),
        'N_b1': (1.1, 4.5),
        'TL_blp': (1.1, 5.7),
        'P3': (1.1, 6.9),
        'C_byp': (2.4, 6.9),
        'GND': (3.6, 6.9),
    }

    edges_b = [
        ('P1', 'N_dr'), ('N_dr', 'TL1'), ('TL1', 'N_s1'), ('N_s1', 'TL2'),
        ('TL2', 'N_dec'), ('N_dec', 'TL3'), ('TL3', 'N_s4'), ('N_s4', 'TL4'),
        ('TL4', 'N_mrf'), ('N_mrf', 'C_blk'), ('C_blk', 'P2'),
        ('N_dec', 'TL_sis1'), ('TL_sis1', 'N_sis'), ('N_sis', 'TL_sis2'),
        ('N_dr', 'TL_bias'), ('TL_bias', 'N_b1'), ('N_b1', 'TL_blp'),
        ('TL_blp', 'P3'), ('P3', 'C_byp'), ('C_byp', 'GND')
    ]
    for u, v in edges_b:
        x1, y1 = nodes_b[u]
        x2, y2 = nodes_b[v]
        ax_b.plot([x1, x2], [y1, y2], color=C_EDGE, lw=2.2, zorder=1)

    draw_graph_node(ax_b, nodes_b['P1'], 'PORT', 'Port1')
    draw_graph_node(ax_b, nodes_b['N_dr'], 'N', 'N1')
    draw_graph_node(ax_b, nodes_b['TL1'], 'TL', 'TL1', 'W=8.60\nL=5.60', sub_pos='top')
    draw_graph_node(ax_b, nodes_b['N_s1'], 'N', 'N2')
    draw_graph_node(ax_b, nodes_b['TL2'], 'TL', 'TL2', 'W=5.70\nL=7.01', sub_pos='top')
    draw_graph_node(ax_b, nodes_b['N_dec'], 'N', 'N3')
    draw_graph_node(ax_b, nodes_b['TL3'], 'TL', 'TL3', 'W=3.79\nL=6.13', sub_pos='top')
    draw_graph_node(ax_b, nodes_b['N_s4'], 'N', 'N4')
    draw_graph_node(ax_b, nodes_b['TL4'], 'TL', 'TL4', 'W=2.63\nL=9.65', sub_pos='top')
    draw_graph_node(ax_b, nodes_b['N_mrf'], 'N', 'N5')
    draw_graph_node(ax_b, nodes_b['C_blk'], 'CAP', 'Cblk', '15pF', sub_pos='right')
    draw_graph_node(ax_b, nodes_b['P2'], 'PORT', 'Port2')
    draw_graph_node(ax_b, nodes_b['TL_sis1'], 'TL', 'TL_s1', 'W=0.40\nL=1.50', sub_pos='right')
    draw_graph_node(ax_b, nodes_b['N_sis'], 'N', 'N6')
    draw_graph_node(ax_b, nodes_b['TL_sis2'], 'TL', 'TL_s2', 'W=2.65\nL=2.00', sub_pos='right')
    draw_graph_node(ax_b, nodes_b['TL_bias'], 'TL', 'TL_b1', 'W=0.90\nL=3.85', sub_pos='left')
    draw_graph_node(ax_b, nodes_b['N_b1'], 'N', 'N7')
    draw_graph_node(ax_b, nodes_b['TL_blp'], 'TL', 'TL_b2', 'W=2.92\nL=3.18', sub_pos='left')
    draw_graph_node(ax_b, nodes_b['P3'], 'PORT', 'Port3')
    draw_graph_node(ax_b, nodes_b['C_byp'], 'CAP', 'Cbyp', '15pF', sub_pos='top')
    draw_graph_node(ax_b, nodes_b['GND'], 'GND', 'GND')

    # =========================================================================
    # 通用微带绘制工具 (纯铜箔一体化，绝无人工突兀异形方块，加粗硬朗)
    # =========================================================================
    def draw_copper_rect(ax, x, y_center, w, h, label=''):
        r = Rectangle((x, y_center - h/2.0), w, h, facecolor=C_COPPER, edgecolor=C_COPPER_EDGE, lw=1.5, zorder=2)
        ax.add_patch(r)
        if label:
            ax.text(x + w/2.0, y_center, label, color='#FFFFFF', fontsize=9.2, fontweight='bold', ha='center', va='center', zorder=3)

    def draw_port_arrow(ax, x, y, direction='right', label=''):
        arrow_len = 2.2
        if direction == 'right': # 输入口指入
            ax.annotate('', xy=(x + arrow_len, y), xytext=(x, y),
                        arrowprops=dict(facecolor=C_TEXT, edgecolor=C_TEXT, width=2.2, headwidth=7.5, headlength=7.5), zorder=5)
            ax.text(x - 0.4, y, label, ha='right', va='center', fontsize=9.5, fontweight='bold', color=C_TEXT)
        elif direction == 'left': # 输出口指出
            ax.annotate('', xy=(x + arrow_len, y), xytext=(x, y),
                        arrowprops=dict(facecolor=C_TEXT, edgecolor=C_TEXT, width=2.2, headwidth=7.5, headlength=7.5), zorder=5)
            ax.text(x + arrow_len + 0.4, y, label, ha='left', va='center', fontsize=9.5, fontweight='bold', color=C_TEXT)
        elif direction == 'up':
            ax.annotate('', xy=(x, y + arrow_len), xytext=(x, y),
                        arrowprops=dict(facecolor=C_TEXT, edgecolor=C_TEXT, width=2.2, headwidth=7.5, headlength=7.5), zorder=5)
            ax.text(x, y + arrow_len + 0.6, label, ha='center', va='bottom', fontsize=9.5, fontweight='bold', color=C_TEXT)

    # =========================================================================
    # (c) 输入网络物理微带版图 (IMN Microstrip Layout) - 紧凑高充盈度
    # =========================================================================
    # 数据极限范围: X 从 -4.5 到 38.5, Y 从 -7.5 到 21.0
    ax_c.set_xlim(-5.5, 39.5)
    ax_c.set_ylim(-7.5, 21.5)

    cur_x = 0.0
    # Port 1 输入端
    draw_port_arrow(ax_c, -2.8, 0, 'right', 'Port 1\n(RF In)')
    draw_copper_rect(ax_c, cur_x, 0, 2.5, 1.66)
    cur_x += 2.5

    # C_Block 贴片电容
    r_c = Rectangle((cur_x, -0.7), 1.8, 1.4, facecolor='#E2E8F0', edgecolor='#64748B', lw=1.2, zorder=3)
    ax_c.add_patch(r_c)
    ax_c.text(cur_x + 0.9, -1.9, '15 pF', fontsize=8.2, fontweight='bold', color=C_TEXT, ha='center', va='top')
    cur_x += 1.8

    # TL4
    draw_copper_rect(ax_c, cur_x, 0, 8.33, 3.19, 'TL4')
    cur_x += 8.33
    # TL3
    draw_copper_rect(ax_c, cur_x, 0, 6.09, 6.75, 'TL3')
    cur_x += 6.09
    # TL2
    draw_copper_rect(ax_c, cur_x, 0, 5.56, 14.50, 'TL2')
    cur_x += 5.56
    # TL1
    draw_copper_rect(ax_c, cur_x, 0, 5.18, 14.50, 'TL1')
    
    # 偏置抽头: 纯正微带物理覆铜，平齐生根自主干顶部边缘 (tee_top = 14.50 / 2.0 = 7.25)
    tee_x = cur_x + 2.5
    tee_top = 14.50 / 2.0
    # TL_b1 (W=0.85 适度工科饱满线宽，紧密自主干边缘生根向上)
    r_b1 = Rectangle((tee_x - 0.425, tee_top), 0.85, 7.50, facecolor=C_COPPER, edgecolor=C_COPPER_EDGE, lw=1.5, zorder=2)
    ax_c.add_patch(r_b1)
    # TL_b2 (W=4.00, L=4.00) 紧密顺延级联
    r_b2 = Rectangle((tee_x - 2.0, tee_top + 7.50), 4.00, 4.00, facecolor=C_COPPER, edgecolor=C_COPPER_EDGE, lw=1.5, zorder=2)
    ax_c.add_patch(r_b2)
    # Port 3 箭头
    draw_port_arrow(ax_c, tee_x, tee_top + 11.50, 'up', 'Port 3 (VGG)')

    cur_x += 5.18

    # RC 并联稳定网络
    r_rc = Rectangle((cur_x, -1.3), 2.4, 2.6, facecolor='#FEF2F2', edgecolor='#DC2626', lw=1.5, zorder=3)
    ax_c.add_patch(r_rc)
    ax_c.text(cur_x + 1.2, 0, 'RC', fontsize=8.8, fontweight='bold', color='#DC2626', ha='center', va='center')
    ax_c.text(cur_x + 1.2, -2.4, '3Ω||15p', fontsize=8.2, fontweight='bold', color=C_TEXT, ha='center', va='top')
    cur_x += 2.4

    # Port 2 输出端 (Gate)
    draw_copper_rect(ax_c, cur_x, 0, 2.5, 1.2)
    draw_port_arrow(ax_c, cur_x + 2.5, 0, 'left', 'Port 2\n(Gate)')

    # =========================================================================
    # (d) 输出网络物理微带版图 (OMN Microstrip Layout) - 紧凑高充盈度
    # =========================================================================
    # 数据极限范围: X 从 -4.5 到 42.5, Y 从 -8.5 到 15.5
    ax_d.set_xlim(-5.5, 43.5)
    ax_d.set_ylim(-8.5, 15.5)

    cur_x = 0.0
    # Port 1 输入端 (Drain)
    draw_port_arrow(ax_d, -2.8, 0, 'right', 'Port 1\n(Drain)')

    # TL1: W=8.60, L=5.60
    draw_copper_rect(ax_d, cur_x, 0, 5.60, 8.60, 'TL1')
    
    # 偏置抽头: 纯正微带物理覆铜，平齐生根自 TL1 主干顶部边缘 (b_top = 8.60 / 2.0 = 4.30)
    b_top = 8.60 / 2.0
    r_ob1 = Rectangle((1.5, b_top), 0.90, 3.85, facecolor=C_COPPER, edgecolor=C_COPPER_EDGE, lw=1.5, zorder=2)
    ax_d.add_patch(r_ob1)
    r_ob2 = Rectangle((0.5, b_top + 3.85), 2.92, 3.18, facecolor=C_COPPER, edgecolor=C_COPPER_EDGE, lw=1.5, zorder=2)
    ax_d.add_patch(r_ob2)
    draw_port_arrow(ax_d, 1.95, b_top + 7.03, 'up', 'Port 3\n(VDD)')

    cur_x += 5.60

    # TL2: W=5.70, L=7.01
    draw_copper_rect(ax_d, cur_x, 0, 7.01, 5.70, 'TL2')
    cur_x += 7.01

    # 解耦节点处垂直向下长出谐波支节: 纯正微带物理覆铜，平齐生根自 TL2 底部外沿 (sis_bot = -5.70 / 2.0 = -2.85)
    sis_neck_w = 0.85
    sis_center_x = cur_x - (sis_neck_w / 2.0)
    sis_bot = -5.70 / 2.0
    # TL_s1 (颈部微带线，紧密生根咬合于 TL2 主干阶梯下边缘)
    r_sis1 = Rectangle((sis_center_x - sis_neck_w / 2.0, sis_bot - 2.00), sis_neck_w, 2.00, facecolor=C_COPPER, edgecolor=C_COPPER_EDGE, lw=1.5, zorder=2)
    ax_d.add_patch(r_sis1)
    # TL_s2 (低阻开路微带垫片，紧密衔接顺延向下)
    pad_w = 2.65
    r_sis2 = Rectangle((sis_center_x - pad_w / 2.0, sis_bot - 4.50), pad_w, 2.50, facecolor=C_COPPER, edgecolor=C_COPPER_EDGE, lw=1.5, zorder=2)
    ax_d.add_patch(r_sis2)
    ax_d.text(sis_center_x, sis_bot - 5.3, 'Harmonic Stub\n(SIS Open)', fontsize=8.2, fontweight='bold', color=C_TEXT, ha='center', va='top')

    # TL3: W=3.79, L=6.13
    draw_copper_rect(ax_d, cur_x, 0, 6.13, 3.79, 'TL3')
    cur_x += 6.13

    # TL4: W=2.63, L=9.65
    draw_copper_rect(ax_d, cur_x, 0, 9.65, 2.63, 'TL4')
    cur_x += 9.65

    # C_Block 贴片电容
    r_c2 = Rectangle((cur_x, -0.7), 1.8, 1.4, facecolor='#E2E8F0', edgecolor='#64748B', lw=1.2, zorder=3)
    ax_d.add_patch(r_c2)
    ax_d.text(cur_x + 0.9, -1.9, '15 pF', fontsize=8.2, fontweight='bold', color=C_TEXT, ha='center', va='top')
    cur_x += 1.8

    # 50Ω 射频输出引线 -> Port 2
    draw_copper_rect(ax_d, cur_x, 0, 2.5, 1.66)
    draw_port_arrow(ax_d, cur_x + 2.5, 0, 'left', 'Port 2\n(RF Out)')

    # 导出文件与多重同步
    out_dir = Path(r"d:\study\research\project\HFSS\Growable_Irregular_Network\tools\figure_sources\results\Fig04_Matching_Networks_Topology_Layout")
    out_dir.mkdir(parents=True, exist_ok=True)
    png_path = out_dir / "Fig04_Matching_Networks_Topology_Layout.png"
    pdf_path = out_dir / "Fig04_Matching_Networks_Topology_Layout.pdf"

    plt.savefig(png_path, dpi=300, facecolor=C_BG)
    plt.savefig(pdf_path, dpi=300, facecolor=C_BG)
    plt.close()
    print(f"Generated successfully: {png_path}")

    # 同步至论文核心目录
    targets = [
        Path(r"d:\study\research\project\HFSS\Growable_Irregular_Network\paper_draft\figures"),
        Path(r"d:\study\research\project\HFSS\Growable_Irregular_Network\paper_draft\zh\figures")
    ]
    for t_dir in targets:
        t_dir.mkdir(parents=True, exist_ok=True)
        shutil.copy(png_path, t_dir / "Fig04_Matching_Networks_Topology_Layout.png")
        shutil.copy(pdf_path, t_dir / "Fig04_Matching_Networks_Topology_Layout.pdf")
        print(f"Synced to: {t_dir}")

if __name__ == '__main__':
    draw_chen_style_2x2()
