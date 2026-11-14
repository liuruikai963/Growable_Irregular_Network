# -*- coding: utf-8 -*-
"""
Figure: Optimal Evolved Three-Port Circuit Topology & Layout (左右并列对比图)
(a) 无向二部图 (Undirected Bipartite Graph)
(b) 对应真实微带物理版图 (Physical Microstrip Layout)

IEEE Transactions on Microwave Theory and Techniques Publication-Ready Standard
Author: 柳锐凯 (Ruikai Liu)
"""
import os
import shutil
from pathlib import Path
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
import matplotlib.patches as patches
from matplotlib.patches import FancyBboxPatch, Circle, Polygon, Rectangle
import numpy as np

# 字体与排版设置
plt.rcParams['font.sans-serif'] = ['Microsoft YaHei', 'SimHei', 'Arial', 'DejaVu Sans']
plt.rcParams['mathtext.fontset'] = 'cm'
plt.rcParams['axes.unicode_minus'] = False

# 调色盘 (严格遵循 IEEE Transactions 顶刊与 Chen 2026 规范)
C_BG = '#FFFFFF'
C_FRAME = '#E2E8F0'
C_PANEL_BG = '#F8FAFC'
C_TEXT_MAIN = '#0F172A'
C_TEXT_MUTED = '#475569'
C_TEXT_ACCENT = '#1E293B'

# (a) 二部图配色 (严格对标 Fig02 算法图与 Chen 2026 Fig. 13a)
C_NODE_N = '#BE123C'        # 典雅暗深红: 汇流节点 N (与 Fig02 100% 绝对一致)
C_NODE_TL = '#1E293B'       # 深板岩纯黑: 微带传输线 TL (与 Fig02 100% 绝对一致)
C_PORT_P1 = '#2563EB'       # 皇家蓝: 漏极输入端口 Port 1
C_PORT_P2 = '#16A34A'       # 森林绿: 射频输出端口 Port 2
C_PORT_P3 = '#9333EA'       # 紫色: 直流供电端口 Port 3
C_CAP_NODE = '#EA580C'      # 橙色: 电容节点
C_GND_NODE = '#3B82F6'      # 蓝色: 接地节点
C_OPEN_NODE = '#F43F5E'     # 浅红粉圈: 开路端
C_EDGE_GRAPH = '#334155'    # 稳重深板岩灰走线 (与 Fig02 100% 绝对一致)

# (b) 微带版图配色 (严格对标 Fig02 覆铜图与 Chen 2026 Fig. 13c)
C_COPPER = '#D97706'        # 质感覆铜琥珀金 (与 Fig02 100% 绝对一致)
C_COPPER_EDGE = '#78350F'   # 覆铜边界暗金 (与 Fig02 100% 绝对一致)
C_JUNCTION = '#B45309'      # 汇流过渡区深金
C_CAP_BODY = '#E2E8F0'      # 0402 电容瓷体浅灰
C_CAP_TERM = '#64748B'      # 0402 电容电极深银灰
C_PORT_MARKER = '#0F172A'   # 端口三角标纯黑

# 输出目录
OUT_DIR = Path(r"d:\study\research\project\HFSS\Growable_Irregular_Network\My_Optimizer\results\proposed_dual_fidelity")
OUT_DIR.mkdir(parents=True, exist_ok=True)
PAPER_FIG_DIR = Path(r"d:\study\research\project\HFSS\Growable_Irregular_Network\paper_draft\figures")
PAPER_FIG_ZH_DIR = Path(r"d:\study\research\project\HFSS\Growable_Irregular_Network\paper_draft\zh\figures")
PAPER_FIG_DIR.mkdir(parents=True, exist_ok=True)
PAPER_FIG_ZH_DIR.mkdir(parents=True, exist_ok=True)


def draw_side_by_side_topology():
    # 建立 15.6 x 7.4 英寸超宽画布，DPI 300
    fig = plt.figure(figsize=(15.6, 7.4), dpi=300)
    fig.patch.set_facecolor(C_BG)

    # 左右两个并列子图，留出充裕边界
    ax_left = fig.add_axes([0.02, 0.03, 0.46, 0.93])
    ax_right = fig.add_axes([0.52, 0.03, 0.46, 0.93])

    for ax in [ax_left, ax_right]:
        ax.set_facecolor(C_PANEL_BG)
        for spine in ax.spines.values():
            spine.set_edgecolor(C_FRAME)
            spine.set_linewidth(1.2)

    # =========================================================================
    # 左图: (a) 演化最优三端口无向二部图 (Undirected Bipartite Graph)
    # =========================================================================
    ax = ax_left
    ax.set_xlim(-1.2, 11.6)
    ax.set_ylim(-4.2, 8.4)
    ax.set_aspect('equal')
    ax.axis('off')

    # 子图大标题与说明
    ax.text(-0.8, 8.0, "(a) 演化最优三端口无向二部图",
            fontsize=12.5, fontweight='bold', color=C_TEXT_MAIN, ha='left', va='top')
    ax.text(-0.8, 7.48, "Undirected Bipartite Graph $\\mathcal{G}(V_N, V_{TL}, E)$ | 严格 6 根微带传输线 + 2 颗电容",
            fontsize=8.5, color=C_TEXT_MUTED, ha='left', va='top')

    # 主干水平线在 y = 0.0
    y_m = 0.0
    
    # 节点坐标定义 (主干流线从左到右: P1 -> N1 -> TL2 -> N2 -> TL5 -> N3 -> C_Block -> P2)
    pos_p1 = (0.2, y_m)            # Port 1
    pos_n1 = (1.8, y_m)            # N1
    pos_tl2 = (3.4, y_m)           # TL2
    pos_n2 = (5.0, y_m)            # N2
    pos_tl5 = (6.6, y_m)           # TL5
    pos_n3 = (8.2, y_m)            # N3
    pos_cblock = (9.6, y_m)        # C_Block
    pos_p2 = (11.0, y_m)           # Port 2

    # 偏置垂直分支 (严格约束在 x = 0.2 ~ 1.8 列区，绝不干扰右侧支节)
    pos_tl1 = (1.8, 2.0)           # TL1 (Bias choke)
    pos_nbias = (1.8, 4.0)         # N_bias
    pos_p3 = (0.3, 4.0)            # Port 3 (VDD, 向左水平引出)
    pos_cbyp = (1.8, 5.5)          # C_Bypass (向上垂直引出)
    pos_gnd = (1.8, 6.8)           # GND (向上接地)

    # N2 十字分支 (TL3 向上, TL4 向下)
    pos_tl3 = (5.0, 2.0)           # TL3 (Top stub)
    pos_open3 = (5.0, 3.5)         # Open 3
    pos_tl4 = (5.0, -1.8)          # TL4 (Bottom stub)
    pos_open4 = (5.0, -3.2)        # Open 4

    # N3 分支 (TL6 向上)
    pos_tl6 = (8.2, 2.0)           # TL6 (Top stub)
    pos_open6 = (8.2, 3.5)         # Open 6

    # 绘制无向图边 (Edges)
    edges = [
        # 主干
        (pos_p1, pos_n1),
        (pos_n1, pos_tl2),
        (pos_tl2, pos_n2),
        (pos_n2, pos_tl5),
        (pos_tl5, pos_n3),
        (pos_n3, pos_cblock),
        (pos_cblock, pos_p2),
        # 偏置
        (pos_n1, pos_tl1),
        (pos_tl1, pos_nbias),
        (pos_nbias, pos_p3),
        (pos_nbias, pos_cbyp),
        (pos_cbyp, pos_gnd),
        # 支节
        (pos_n2, pos_tl3),
        (pos_tl3, pos_open3),
        (pos_n2, pos_tl4),
        (pos_tl4, pos_open4),
        (pos_n3, pos_tl6),
        (pos_tl6, pos_open6),
    ]

    for p_start, p_end in edges:
        ax.plot([p_start[0], p_end[0]], [p_start[1], p_end[1]],
                color=C_EDGE_GRAPH, lw=2.0, zorder=2)

    # 节点绘制函数
    def draw_node(pos, r, color, text, text_color='#FFFFFF', fontsize=9.0, is_circle_open=False):
        if is_circle_open:
            c = Circle(pos, r, facecolor='#FFFFFF', edgecolor=color, lw=2.2, zorder=5)
            ax.add_patch(c)
            ax.text(pos[0], pos[1], text, color=color, fontsize=fontsize,
                    fontweight='bold', ha='center', va='center', zorder=6)
        else:
            c = Circle(pos, r, facecolor=color, edgecolor='#FFFFFF', lw=1.5, zorder=5)
            ax.add_patch(c)
            ax.text(pos[0], pos[1], text, color=text_color, fontsize=fontsize,
                    fontweight='bold', ha='center', va='center', zorder=6)

    # 1. 端口节点 (绿色/蓝色/紫色)
    draw_node(pos_p1, 0.42, C_PORT_P1, "P1", fontsize=9.5)
    draw_node(pos_p2, 0.42, C_PORT_P2, "P2", fontsize=9.5)
    draw_node(pos_p3, 0.42, C_PORT_P3, "P3", fontsize=9.5)

    ax.text(pos_p1[0], pos_p1[1] - 0.70, "Port 1 (Drain)\n$Z_{\\mathrm{opt}}(f_0)$",
            fontsize=8.0, color=C_PORT_P1, ha='center', va='top', fontweight='bold')
    ax.text(pos_p2[0], pos_p2[1] - 0.70, "Port 2 (RF)\n$50\\ \\Omega$ 负载",
            fontsize=8.0, color=C_PORT_P2, ha='center', va='top', fontweight='bold')
    ax.text(pos_p3[0] - 0.15, pos_p3[1] + 0.65, "Port 3 (VDD)\n+28V 供电",
            fontsize=8.0, color=C_PORT_P3, ha='center', va='bottom', fontweight='bold')

    # 2. 物理汇流节点 N (红点)
    draw_node(pos_n1, 0.36, C_NODE_N, "$N_1$", fontsize=9.0)
    draw_node(pos_n2, 0.36, C_NODE_N, "$N_2$", fontsize=9.0)
    draw_node(pos_n3, 0.36, C_NODE_N, "$N_3$", fontsize=9.0)
    draw_node(pos_nbias, 0.36, C_NODE_N, "$N_{\\mathrm{b}}$", fontsize=8.0)

    # 3. 微带传输线节点 TL (纯黑点，附注 W, L)
    r_tl = 0.38
    draw_node(pos_tl1, r_tl, C_NODE_TL, "TL1", fontsize=8.5)
    draw_node(pos_tl2, r_tl, C_NODE_TL, "TL2", fontsize=8.5)
    draw_node(pos_tl3, r_tl, C_NODE_TL, "TL3", fontsize=8.5)
    draw_node(pos_tl4, r_tl, C_NODE_TL, "TL4", fontsize=8.5)
    draw_node(pos_tl5, r_tl, C_NODE_TL, "TL5", fontsize=8.5)
    draw_node(pos_tl6, r_tl, C_NODE_TL, "TL6", fontsize=8.5)

    # 标注 TL 参数 (W, L 严格来自最优网表)
    ax.text(pos_tl1[0] - 0.55, pos_tl1[1], "W=0.41\nL=12.05", fontsize=7.5,
            color=C_TEXT_MAIN, ha='right', va='center', fontweight='bold')
    ax.text(pos_tl2[0], pos_tl2[1] + 0.58, "W=2.64\nL=5.87", fontsize=7.5,
            color=C_TEXT_MAIN, ha='center', va='bottom', fontweight='bold')
    ax.text(pos_tl3[0] + 0.55, pos_tl3[1], "W=1.82\nL=7.00", fontsize=7.5,
            color=C_TEXT_MAIN, ha='left', va='center', fontweight='bold')
    ax.text(pos_tl4[0] + 0.55, pos_tl4[1], "W=0.72\nL=4.61", fontsize=7.5,
            color=C_TEXT_MAIN, ha='left', va='center', fontweight='bold')
    ax.text(pos_tl5[0], pos_tl5[1] + 0.58, "W=2.26\nL=8.09", fontsize=7.5,
            color=C_TEXT_MAIN, ha='center', va='bottom', fontweight='bold')
    ax.text(pos_tl6[0] + 0.55, pos_tl6[1], "W=1.70\nL=4.43", fontsize=7.5,
            color=C_TEXT_MAIN, ha='left', va='center', fontweight='bold')

    # 4. 电容节点 (橙色)
    draw_node(pos_cblock, 0.38, C_CAP_NODE, "C1", fontsize=8.5)
    ax.text(pos_cblock[0], pos_cblock[1] + 0.58, "$C_{\\mathrm{Block}}$\n15.0 pF",
            fontsize=7.5, color=C_CAP_NODE, ha='center', va='bottom', fontweight='bold')

    draw_node(pos_cbyp, 0.38, C_CAP_NODE, "C2", fontsize=8.5)
    ax.text(pos_cbyp[0] + 0.55, pos_cbyp[1], "$C_{\\mathrm{Bypass}}$\n15.0 pF",
            fontsize=7.5, color=C_CAP_NODE, ha='left', va='center', fontweight='bold')

    # 5. GND 与 Open 节点
    draw_node(pos_gnd, 0.36, C_GND_NODE, "GND", fontsize=7.5)
    draw_node(pos_open3, 0.28, C_OPEN_NODE, "O", fontsize=7.0, is_circle_open=True)
    draw_node(pos_open4, 0.28, C_OPEN_NODE, "O", fontsize=7.0, is_circle_open=True)
    draw_node(pos_open6, 0.28, C_OPEN_NODE, "O", fontsize=7.0, is_circle_open=True)

    # 图例卡片 (纯净图论图例)
    legend_y = -3.8
    ax.add_patch(FancyBboxPatch((-0.8, -4.0), 12.0, 1.2, boxstyle="Round,pad=0.08,rounding_size=0.1",
                                facecolor='#FFFFFF', edgecolor='#CBD5E1', lw=1.0, zorder=3))
    
    items = [
        (C_NODE_TL, "微带传输线 ($V_{TL}$)", False),
        (C_NODE_N, "电路物理节点 ($V_N$)", False),
        (C_PORT_P1, "外部端口 ($P_1, P_2, P_3$)", False),
        (C_CAP_NODE, "集总电容 ($C$)", False),
        (C_OPEN_NODE, "开路终端 (Open)", True),
    ]
    x_cur = -0.5
    for c_color, label, is_op in items:
        if is_op:
            ax.add_patch(Circle((x_cur, legend_y), 0.16, facecolor='#FFFFFF', edgecolor=c_color, lw=1.8, zorder=5))
        else:
            ax.add_patch(Circle((x_cur, legend_y), 0.16, facecolor=c_color, edgecolor='none', zorder=5))
        ax.text(x_cur + 0.28, legend_y, label, fontsize=7.2, color=C_TEXT_MAIN, va='center')
        x_cur += 2.45


    # =========================================================================
    # 右图: (b) 对应真实微带物理版图 (Physical Microstrip Layout)
    # =========================================================================
    ax = ax_right
    # 毫米物理坐标映射:
    # X 轴: -4.0 mm 到 22.0 mm
    # Y 轴: -12.5 mm 到 21.0 mm (高度充分展开，避免任何文本与标题冲突)
    ax.set_xlim(-4.0, 22.0)
    ax.set_ylim(-12.5, 21.0)
    ax.set_aspect('equal')
    ax.axis('off')

    # 子图标题 (放置在 y = 20.0，与图形顶部保持安全距离)
    ax.text(-3.0, 20.2, "(b) 对应实际物理微带线版图",
            fontsize=12.5, fontweight='bold', color=C_TEXT_MAIN, ha='left', va='top')
    ax.text(-3.0, 19.3, "Physical Microstrip Layout | 真实毫米物理尺度比例与三端口连接",
            fontsize=8.5, color=C_TEXT_MUTED, ha='left', va='top')

    # 物理尺寸 (mm)
    w_tl1, l_tl1 = 0.408, 12.052
    w_tl2, l_tl2 = 2.639, 5.874
    w_tl3, l_tl3 = 1.815, 6.996
    w_tl4, l_tl4 = 0.719, 4.607
    w_tl5, l_tl5 = 2.259, 8.086
    w_tl6, l_tl6 = 1.704, 4.429

    x_n1 = 0.0
    x_n2 = l_tl2
    x_n3 = l_tl2 + l_tl5

    def draw_copper_rect(x, y, w, h, zorder=4):
        rect = Rectangle((x, y), w, h, facecolor=C_COPPER, edgecolor=C_COPPER_EDGE,
                         lw=1.2, zorder=zorder)
        ax.add_patch(rect)

    # 1. 绘制主干微带线 TL2 与 TL5 (水平矩形，中心线 y = 0)
    draw_copper_rect(x_n1, -w_tl2/2, l_tl2, w_tl2)
    draw_copper_rect(x_n2, -w_tl5/2, l_tl5, w_tl5)

    # 2. 绘制偏置扼流线 TL1 (从 N1 向上延伸)
    y_bias_start = w_tl2 / 2
    draw_copper_rect(x_n1 - w_tl1/2, y_bias_start, w_tl1, l_tl1)

    # 3. 绘制 N2 十字开路支节 TL3 (向上) 与 TL4 (向下)
    y_stub3_start = w_tl2 / 2
    draw_copper_rect(x_n2 - w_tl3/2, y_stub3_start, w_tl3, l_tl3)

    y_stub4_start = -w_tl2 / 2 - l_tl4
    draw_copper_rect(x_n2 - w_tl4/2, y_stub4_start, w_tl4, l_tl4)

    # 4. 绘制 N3 开路支节 TL6 (向上延伸)
    y_stub6_start = w_tl5 / 2
    draw_copper_rect(x_n3 - w_tl6, y_stub6_start, w_tl6, l_tl6)

    # 5. 绘制 C_Block 隔直电容 (0402 封装焊盘与本体)
    x_cblock_start = x_n3
    l_cap_body = 1.0
    w_cap_body = 0.5
    # 焊盘 1
    draw_copper_rect(x_cblock_start, -w_tl5/2, 0.4, w_tl5)
    # 电容本体 (浅灰色)
    x_cb_center = x_cblock_start + 0.4 + l_cap_body/2
    rect_cbody = Rectangle((x_cb_center - l_cap_body/2, -w_cap_body/2), l_cap_body, w_cap_body,
                           facecolor=C_CAP_BODY, edgecolor=C_CAP_TERM, lw=1.0, zorder=6)
    ax.add_patch(rect_cbody)
    # 电容端电极 (两侧银色)
    ax.add_patch(Rectangle((x_cb_center - l_cap_body/2, -w_cap_body/2), 0.25, w_cap_body,
                           facecolor=C_CAP_TERM, edgecolor='none', zorder=7))
    ax.add_patch(Rectangle((x_cb_center + l_cap_body/2 - 0.25, -w_cap_body/2), 0.25, w_cap_body,
                           facecolor=C_CAP_TERM, edgecolor='none', zorder=7))
    # 焊盘 2 (通往 Port 2 50欧标准微带)
    x_p2_line = x_cb_center + l_cap_body/2
    l_p2_ext = 2.0
    w_50ohm = 1.68
    draw_copper_rect(x_p2_line, -w_50ohm/2, l_p2_ext, w_50ohm)

    # 6. 绘制 VDD 供电焊盘与 C_Bypass 旁路电容 (TL1 顶端)
    y_bias_top = y_bias_start + l_tl1
    w_vdd_pad = 2.4
    h_vdd_pad = 1.5
    x_vdd_pad = x_n1 - w_vdd_pad/2
    draw_copper_rect(x_vdd_pad, y_bias_top, w_vdd_pad, h_vdd_pad)

    # 旁路电容 (水平放置于焊盘右侧)
    x_cbyp_start = x_vdd_pad + w_vdd_pad
    y_cbyp_mid = y_bias_top + h_vdd_pad/2
    ax.add_patch(Rectangle((x_cbyp_start, y_cbyp_mid - w_cap_body/2), l_cap_body, w_cap_body,
                           facecolor=C_CAP_BODY, edgecolor=C_CAP_TERM, lw=1.0, zorder=6))
    ax.add_patch(Rectangle((x_cbyp_start, y_cbyp_mid - w_cap_body/2), 0.25, w_cap_body,
                           facecolor=C_CAP_TERM, edgecolor='none', zorder=7))
    ax.add_patch(Rectangle((x_cbyp_start + l_cap_body - 0.25, y_cbyp_mid - w_cap_body/2), 0.25, w_cap_body,
                           facecolor=C_CAP_TERM, edgecolor='none', zorder=7))
    # 接地过孔焊盘
    x_via_pad = x_cbyp_start + l_cap_body
    w_via_pad = 1.5
    draw_copper_rect(x_via_pad, y_bias_top, w_via_pad, h_vdd_pad)
    # 接地过孔孔洞 (深灰底)
    circle_via = Circle((x_via_pad + w_via_pad/2, y_cbyp_mid), 0.45,
                        facecolor='#334155', edgecolor='#0F172A', lw=1.0, zorder=8)
    ax.add_patch(circle_via)
    ax.text(x_via_pad + w_via_pad/2, y_cbyp_mid - 1.05, "GND Via",
            fontsize=7.0, color='#334155', ha='center', va='top', fontweight='bold')

    # 7. 端口标注三角标 (纯黑标准三角标，指明能量流向)
    # Port 1 (Drain 注入)
    p1_tip_x = x_n1 - 0.1
    p1_poly = Polygon([[p1_tip_x - 1.2, -0.6], [p1_tip_x, 0], [p1_tip_x - 1.2, 0.6]],
                      facecolor=C_PORT_P1, edgecolor='#FFFFFF', lw=1.0, zorder=9)
    ax.add_patch(p1_poly)
    ax.text(p1_tip_x - 1.4, 0, "Port 1 (Drain)\nCGH40010F 芯片漏极",
            fontsize=8.0, color=C_PORT_P1, ha='right', va='center', fontweight='bold')

    # Port 2 (RF 输出)
    p2_tip_x = x_p2_line + l_p2_ext + 0.1
    p2_poly = Polygon([[p2_tip_x + 1.2, -0.6], [p2_tip_x, 0], [p2_tip_x + 1.2, 0.6]],
                      facecolor=C_PORT_P2, edgecolor='#FFFFFF', lw=1.0, zorder=9)
    ax.add_patch(p2_poly)
    ax.text(p2_tip_x + 1.4, 0, "Port 2 (RF Out)\n50 Ω 标准射频负载",
            fontsize=8.0, color=C_PORT_P2, ha='left', va='center', fontweight='bold')

    # Port 3 (VDD 直流供电，箭头向下指向供电焊盘)
    p3_tip_y = y_bias_top + h_vdd_pad + 0.1
    p3_poly = Polygon([[x_vdd_pad + w_vdd_pad/2 - 0.6, p3_tip_y + 1.2],
                       [x_vdd_pad + w_vdd_pad/2, p3_tip_y],
                       [x_vdd_pad + w_vdd_pad/2 + 0.6, p3_tip_y + 1.2]],
                      facecolor=C_PORT_P3, edgecolor='#FFFFFF', lw=1.0, zorder=9)
    ax.add_patch(p3_poly)
    ax.text(x_vdd_pad + w_vdd_pad/2, p3_tip_y + 1.4, "Port 3 (+28V VDD)\n大电流直流供电",
            fontsize=8.0, color=C_PORT_P3, ha='center', va='bottom', fontweight='bold')

    # 8. 微带元件名称与物理参数高精度浮标 (杜绝重叠)
    # TL1: 偏置线
    ax.text(x_n1 + 0.75, y_bias_start + l_tl1/2,
            "TL1 (TL_bias)\n$W=0.41$ mm\n$L=12.05$ mm",
            fontsize=7.5, color=C_TEXT_MAIN, ha='left', va='center',
            bbox=dict(boxstyle="square,pad=0.2", fc='#FEF3C7', ec='#F59E0B', lw=0.8, alpha=0.95), zorder=10)

    # TL2: 主干级联 1 (放在主干下方)
    ax.text(x_n1 + l_tl2/2, -2.2,
            "TL2 (TL_main)\n$W=2.64$ mm, $L=5.87$ mm",
            fontsize=7.5, color=C_TEXT_MAIN, ha='center', va='top',
            bbox=dict(boxstyle="square,pad=0.2", fc='#FEF3C7', ec='#F59E0B', lw=0.8, alpha=0.95), zorder=10)

    # TL3: N2 上支节 (2f0 陷阱)
    ax.text(x_n2, y_stub3_start + l_tl3 + 0.4,
            "TL3 (TL_dstub_top_6)\n$W=1.82$ mm, $L=7.00$ mm\n[$\\lambda/4$ 二次谐波短路陷阱]",
            fontsize=7.2, color='#B45309', ha='center', va='bottom',
            bbox=dict(boxstyle="square,pad=0.2", fc='#FFFBEB', ec='#D97706', lw=0.8, alpha=0.95), zorder=10)

    # TL4: N2 下支节 (虚部补偿)
    ax.text(x_n2, y_stub4_start - 0.4,
            "TL4 (TL_dstub_bot_7)\n$W=0.72$ mm, $L=4.61$ mm\n[非对称非谐振微调支节]",
            fontsize=7.2, color='#B45309', ha='center', va='top',
            bbox=dict(boxstyle="square,pad=0.2", fc='#FFFBEB', ec='#D97706', lw=0.8, alpha=0.95), zorder=10)

    # TL5: 主干级联 2 (放在主干下方)
    ax.text(x_n2 + l_tl5/2, -2.2,
            "TL5 (TL_ser_5)\n$W=2.26$ mm, $L=8.09$ mm",
            fontsize=7.5, color=C_TEXT_MAIN, ha='center', va='top',
            bbox=dict(boxstyle="square,pad=0.2", fc='#FEF3C7', ec='#F59E0B', lw=0.8, alpha=0.95), zorder=10)

    # TL6: N3 上支节 (高频边带调谐)
    ax.text(x_n3, y_stub6_start + l_tl6 + 0.4,
            "TL6 (TL_dstub_top_3)\n$W=1.70$ mm, $L=4.43$ mm\n[带内高频边缘微调支节]",
            fontsize=7.2, color='#B45309', ha='center', va='bottom',
            bbox=dict(boxstyle="square,pad=0.2", fc='#FFFBEB', ec='#D97706', lw=0.8, alpha=0.95), zorder=10)

    # C_Block 标注 (放置在主干下方，与 TL6 彻底错开)
    ax.text(x_cb_center + 0.3, -1.8,
            "$C_{\\mathrm{Block}}$ (15 pF)\n0402 超低损隔直",
            fontsize=7.2, color=C_CAP_NODE, ha='center', va='top', fontweight='bold')

    # C_Bypass 标注 (放置在电容正右侧，彻底避开 VDD 端口箭头)
    ax.text(x_via_pad + w_via_pad + 0.5, y_cbyp_mid,
            "$C_{\\mathrm{Bypass}}$ (15 pF)\n高频虚拟虚地",
            fontsize=7.2, color=C_CAP_NODE, ha='left', va='center', fontweight='bold')

    # 9. 物理比例标尺 (Scale Bar: 5 mm) 放置在右下角
    scale_x = 13.5
    scale_y = -10.5
    scale_len = 5.0  # 5 mm
    ax.plot([scale_x, scale_x + scale_len], [scale_y, scale_y], color='#0F172A', lw=2.5, zorder=10)
    ax.plot([scale_x, scale_x], [scale_y - 0.4, scale_y + 0.4], color='#0F172A', lw=2.0, zorder=10)
    ax.plot([scale_x + scale_len, scale_x + scale_len], [scale_y - 0.4, scale_y + 0.4], color='#0F172A', lw=2.0, zorder=10)
    ax.text(scale_x + scale_len/2, scale_y - 0.7, "5 mm (物理真实尺度)",
            fontsize=7.5, color='#0F172A', ha='center', va='top', fontweight='bold')

    # 基板说明标签 (放置在左下角，与 TL4 错开)
    ax.text(-3.0, -10.5,
            "基板参数: Rogers RO4350B ($\\varepsilon_r=3.66, H=0.762$ mm, $T=35\\ \\mu$m)\n"
            "主通路传输损耗: $S_{21}=-0.37$ dB | 电源高频隔离: $S_{31}=-30.59$ dB\n"
            "直流通路电阻: $R_{\\mathrm{dc}}=0.0145\\ \\Omega$ | 大信号加权 PAE: $69.27\\%$",
            fontsize=7.2, color='#475569', ha='left', va='center',
            bbox=dict(boxstyle="round,pad=0.35", fc='#FFFFFF', ec='#CBD5E1', lw=0.9))

    # 保存与同步
    out_png = OUT_DIR / "最优电路结构原理图.png"
    out_pdf = OUT_DIR / "最优电路结构原理图.pdf"
    plt.savefig(out_png, dpi=300, bbox_inches='tight', facecolor=C_BG)
    plt.savefig(out_pdf, bbox_inches='tight', facecolor=C_BG)
    plt.close(fig)

    print(f"[OK] 生成最优电路结构图: {out_png}")

    # 同步至论文目录
    shutil.copyfile(out_png, PAPER_FIG_DIR / "Fig04_Optimal_Topology_Schematic.png")
    shutil.copyfile(out_pdf, PAPER_FIG_DIR / "Fig04_Optimal_Topology_Schematic.pdf")
    shutil.copyfile(out_png, PAPER_FIG_ZH_DIR / "Fig04_Optimal_Topology_Schematic.png")
    shutil.copyfile(out_pdf, PAPER_FIG_ZH_DIR / "Fig04_Optimal_Topology_Schematic.pdf")
    print(f"[OK] 同步至论文目录: Fig04_Optimal_Topology_Schematic.png/pdf")


if __name__ == "__main__":
    draw_side_by_side_topology()
