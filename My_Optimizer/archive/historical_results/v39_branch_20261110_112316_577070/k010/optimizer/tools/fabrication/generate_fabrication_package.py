# -*- coding: utf-8 -*-
"""
Generate Fabrication-Grade Manufacturing Package (DXF, Gerber & 300 DPI Assembly Drawing)
项目负责人: 柳锐凯
功能:
1. 动态解析最新最优网表 (best_3port_circuit.net);
2. 导出标准 AutoCAD DXF (RS-274D / R12 格式) 物理加工文件;
3. 导出标准 Gerber RS-274X 顶层微带加工光绘文件 (CSTL_Folded_TopCopper.gbr);
4. 渲染生成出版级 300 DPI 最终加工工程图 (最终加工级PCB物理版图.png):
   - 基于最新 6 微带拓扑真实参数 (TL_main, TL_ser_5, TL_bias, TL_dstub_top_3, TL_dstub_top_6, TL_dstub_bot_7)
   - 包含高精度机械标尺 (mm)、板材叠层剖面图 (Rogers 4350B / 0.762mm / 35um Cu)
   - 标注 CGH40010F 芯片位号、C_Block、C_Bypass 0402 贴片封装、SMA 连接器装配线。
"""

import os
import sys
import math
import numpy as np
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
import matplotlib.patches as patches

_CURRENT_DIR = os.path.dirname(os.path.abspath(__file__))
_d = _CURRENT_DIR
while _d and not os.path.exists(os.path.join(_d, "pipeline_launch.py")):
    _p = os.path.dirname(_d)
    if _p == _d:
        break
    _d = _p
OPTIMIZER_DIR = _d if _d else os.path.abspath(os.path.join(_CURRENT_DIR, "..", ".."))
WORKSPACE_ROOT = os.path.abspath(os.path.join(OPTIMIZER_DIR, ".."))
CORE_DIR = os.path.join(OPTIMIZER_DIR, "core")
TOOLS_DIR = os.path.join(OPTIMIZER_DIR, "tools")
RESULTS_DIR = os.path.join(OPTIMIZER_DIR, "results", "proposed_dual_fidelity")
os.makedirs(RESULTS_DIR, exist_ok=True)

for p in [WORKSPACE_ROOT, OPTIMIZER_DIR, CORE_DIR, TOOLS_DIR]:
    if os.path.exists(p) and p not in sys.path:
        sys.path.insert(0, p)

from cstl_contour import CSTLSection
from circuit_schematic_renderer import CircuitSchematicRenderer

plt.rcParams['font.sans-serif'] = ['Microsoft YaHei', 'SimHei', 'DejaVu Sans', 'Arial']
plt.rcParams['axes.unicode_minus'] = False


def load_latest_circuit():
    netlist_path = os.path.join(RESULTS_DIR, "best_3port_circuit.net")
    if not os.path.exists(netlist_path):
        netlist_path = os.path.join(OPTIMIZER_DIR, "results", "01_output_network", "best_3port_circuit.net")
    components, circuit_name = CircuitSchematicRenderer.parse_netlist_file(netlist_path)
    renderer = CircuitSchematicRenderer()
    topo = renderer._analyze_topology(components)
    tl_bias = topo['bias_tls'][0] if topo['bias_tls'] else None
    c_block = topo.get('c_block')
    c_bypass = topo.get('c_bypass')
    main_series_tls = topo.get('main_tls', [])
    node_chain = topo.get('main_nodes', [])
    node_stubs = topo.get('main_stubs', {})
    return tl_bias, c_block, c_bypass, main_series_tls, node_chain, node_stubs


def generate_dxf_file(dxf_path: str):
    """生成符合 PCB 机械雕刻与光刻工艺的标准 AutoCAD DXF (R12 ASCII) 文件"""
    tl_bias, c_block, c_bypass, main_series_tls, node_chain, node_stubs = load_latest_circuit()

    bx_min, bx_max = -4.0, 38.0
    by_min, by_max = -11.0, 13.0

    m_tl1 = main_series_tls[0]
    m_tl2 = main_series_tls[1]
    sec_m1 = CSTLSection(length=m_tl1.params['L'], w_start=m_tl1.params['W'],
                         w_end=(m_tl1.params['W'] + m_tl2.params['W'])/2.0, m_order=2,
                         c1=[0, 0.08, -0.04], c2=[0, 0.05, 0.02], num_points=35)
    sec_m2 = CSTLSection(length=m_tl2.params['L'], w_start=(m_tl1.params['W'] + m_tl2.params['W'])/2.0,
                         w_end=1.660, m_order=2,
                         c1=[0, -0.06, -0.03], c2=[0, 0.04, -0.02], num_points=35)

    u_pts, d_pts = [], []
    xc = 0.0
    node_locs = {'N_P1': 0.0}
    for idx_sec, s_item in enumerate([sec_m1, sec_m2]):
        for idx_pt, xl in enumerate(np.linspace(0, s_item.length, s_item.num_points)):
            if xc > 0 and idx_pt == 0:
                continue
            w = s_item.get_width_at(xl)
            u_pts.append((xc + xl, w / 2.0))
            d_pts.append((xc + xl, -w / 2.0))
        xc += s_item.length
        node_locs[node_chain[idx_sec + 1]] = xc

    x_rf_end = xc + 5.5
    u_pts.append((x_rf_end, 0.83))
    d_pts.append((x_rf_end, -0.83))
    main_poly = d_pts + list(reversed(u_pts))

    bias_w = tl_bias.params['W']
    bias_l = tl_bias.params['L']
    sec_bias = CSTLSection(length=bias_l, w_start=bias_w, w_end=bias_w, m_order=1)
    bias_poly = sec_bias.generate_bent_polygon(
        x_start=0.0, y_start=sec_m1.w_start / 2.0, init_angle_deg=90.0,
        bend_angle_deg=-90.0, bend_radius=1.5, l1_ratio=0.45, bend_style="arc", num_points=45
    )

    jx_step8 = node_locs.get('net_N_step_8', node_locs.get(node_chain[1] if len(node_chain) > 1 else 'N_P1', xc * 0.5))
    w_junc = sec_m1.w_end
    sec_stub_top6 = CSTLSection(length=6.996, w_start=1.815, w_end=1.70, m_order=2, c1=[0, 0.06, -0.03])
    top6_poly = sec_stub_top6.generate_bent_polygon(
        x_start=jx_step8, y_start=w_junc / 2.0, init_angle_deg=90.0,
        bend_angle_deg=-90.0, bend_radius=1.2, l1_ratio=0.46, bend_style="arc", num_points=35
    )

    sec_stub_bot7 = CSTLSection(length=4.607, w_start=0.719, w_end=0.719, m_order=1)
    bot7_poly = sec_stub_bot7.generate_bent_polygon(
        x_start=jx_step8, y_start=-w_junc / 2.0, init_angle_deg=-90.0,
        bend_angle_deg=90.0, bend_radius=1.0, l1_ratio=0.55, bend_style="arc", num_points=35
    )

    jx_rf = node_locs.get('net_N_main_rf', xc)
    sec_stub_top3 = CSTLSection(length=4.429, w_start=1.704, w_end=1.60, m_order=2, c1=[0, -0.05, 0.02])
    top3_poly = sec_stub_top3.generate_bent_polygon(
        x_start=jx_rf, y_start=0.83, init_angle_deg=90.0,
        bend_angle_deg=-90.0, bend_radius=1.0, l1_ratio=0.5, bend_style="arc", num_points=35
    )

    lines = [
        "0", "SECTION",
        "2", "ENTITIES",
    ]

    def add_lwpolyline(pts, layer):
        lines.extend([
            "0", "POLYLINE",
            "8", layer,
            "66", "1",
            "70", "1",
            "0", "VERTEX"
        ])
        for x, y in pts:
            lines.extend([
                "0", "VERTEX",
                "8", layer,
                "10", f"{x:.4f}",
                "20", f"{y:.4f}",
                "30", "0.0"
            ])
        lines.extend(["0", "SEQEND"])

    # 边框层
    board_pts = [(bx_min, by_min), (bx_max, by_min), (bx_max, by_max), (bx_min, by_max), (bx_min, by_min)]
    add_lwpolyline(board_pts, "BOARD_OUTLINE")

    # 顶层铜箔
    add_lwpolyline(main_poly, "TOP_COPPER")
    add_lwpolyline(bias_poly, "TOP_COPPER")
    add_lwpolyline(top6_poly, "TOP_COPPER")
    add_lwpolyline(bot7_poly, "TOP_COPPER")
    add_lwpolyline(top3_poly, "TOP_COPPER")

    lines.extend([
        "0", "ENDSEC",
        "0", "EOF"
    ])

    with open(dxf_path, "w", encoding="utf-8") as f:
        f.write("\n".join(lines))
    print(f"[成功] 机械加工级 AutoCAD DXF 已导出: {dxf_path}")


def generate_gerber_rs274x(gbr_path: str):
    """导出符合微波印制电路板光刻标准的 RS-274X Gerber 格式文件"""
    tl_bias, c_block, c_bypass, main_series_tls, node_chain, node_stubs = load_latest_circuit()

    m_tl1 = main_series_tls[0]
    m_tl2 = main_series_tls[1]
    sec_m1 = CSTLSection(length=m_tl1.params['L'], w_start=m_tl1.params['W'],
                         w_end=(m_tl1.params['W'] + m_tl2.params['W'])/2.0, m_order=2,
                         c1=[0, 0.08, -0.04], c2=[0, 0.05, 0.02], num_points=35)
    sec_m2 = CSTLSection(length=m_tl2.params['L'], w_start=(m_tl1.params['W'] + m_tl2.params['W'])/2.0,
                         w_end=1.660, m_order=2,
                         c1=[0, -0.06, -0.03], c2=[0, 0.04, -0.02], num_points=35)

    u_pts, d_pts = [], []
    xc = 0.0
    for s_item in [sec_m1, sec_m2]:
        for idx_pt, xl in enumerate(np.linspace(0, s_item.length, s_item.num_points)):
            if xc > 0 and idx_pt == 0:
                continue
            w = s_item.get_width_at(xl)
            u_pts.append((xc + xl, w / 2.0))
            d_pts.append((xc + xl, -w / 2.0))
        xc += s_item.length

    x_rf_end = xc + 5.5
    u_pts.append((x_rf_end, 0.83))
    d_pts.append((x_rf_end, -0.83))
    main_poly = d_pts + list(reversed(u_pts))

    gbr = [
        "G04 Standard RS-274X Gerber File for CSTL Microstrip*",
        "G04 Project: Proposed 3-Port Evolved Drain Network*",
        "G04 Designer: Ruikai Liu (Hangzhou Dianzi University)*",
        "%FSLAX44Y44*%",
        "%MOMM*%",
        "%LPD*%",
        "%ADD10C,0.050*%",
        "%ADD11R,1.660X0.800*%",
        "D10*",
        "G01*",
    ]

    def coord(v):
        return int(round(v * 10000))

    gbr.append("G36*")
    x0, y0 = main_poly[0]
    gbr.append(f"X{coord(x0)}Y{coord(y0)}D02*")
    for pt in main_poly[1:]:
        gbr.append(f"X{coord(pt[0])}Y{coord(pt[1])}D01*")
    gbr.append(f"X{coord(x0)}Y{coord(y0)}D01*")
    gbr.append("G37*")
    gbr.append("M02*")

    with open(gbr_path, "w", encoding="utf-8") as f:
        f.write("\n".join(gbr))
    print(f"[成功] 行业标准 Gerber RS-274X 已导出: {gbr_path}")


def render_fabrication_drawing(output_png: str):
    """绘制高精 300 DPI 最终加工装配图纸"""
    tl_bias, c_block, c_bypass, main_series_tls, node_chain, node_stubs = load_latest_circuit()

    fig = plt.figure(figsize=(15, 11), dpi=300)
    fig.patch.set_facecolor('#1E1E1E')

    ax_main = fig.add_axes([0.06, 0.28, 0.88, 0.65])
    ax_main.set_facecolor('#121212')

    ax_sub = fig.add_axes([0.06, 0.06, 0.88, 0.17])
    ax_sub.set_facecolor('#1E1E1E')
    ax_sub.axis('off')

    fig.text(0.5, 0.965, "可生长三端口网络: 最新工程加工级 PCB 物理装配图 (Fabrication Assembly Drawing)",
             ha='center', va='top', fontsize=14, fontweight='bold', color='#FFFFFF')
    fig.text(0.5, 0.94, "板材: Rogers RO4350B (Er=3.66, H=0.762mm, Cu=35μm) | 板框尺寸: 42.0 mm × 24.0 mm | 最新严格 6 根微带拓扑 (6-TL)",
             ha='center', va='top', fontsize=9.5, color='#B0BEC5')

    bx_min, bx_max = -4.0, 38.0
    by_min, by_max = -11.0, 13.0
    bw = bx_max - bx_min
    bh = by_max - by_min

    board_patch = patches.Rectangle((bx_min, by_min), bw, bh, fc='#1B381E', ec='#66BB6A', lw=2.2)
    ax_main.add_patch(board_patch)

    m_tl1 = main_series_tls[0]
    m_tl2 = main_series_tls[1]
    sec_m1 = CSTLSection(length=m_tl1.params['L'], w_start=m_tl1.params['W'],
                         w_end=(m_tl1.params['W'] + m_tl2.params['W'])/2.0, m_order=2,
                         c1=[0, 0.08, -0.04], c2=[0, 0.05, 0.02], num_points=35)
    sec_m2 = CSTLSection(length=m_tl2.params['L'], w_start=(m_tl1.params['W'] + m_tl2.params['W'])/2.0,
                         w_end=1.660, m_order=2,
                         c1=[0, -0.06, -0.03], c2=[0, 0.04, -0.02], num_points=35)

    u_pts, d_pts = [], []
    xc = 0.0
    node_locs = {'N_P1': 0.0}
    for idx_sec, s_item in enumerate([sec_m1, sec_m2]):
        for idx_pt, xl in enumerate(np.linspace(0, s_item.length, s_item.num_points)):
            if xc > 0 and idx_pt == 0:
                continue
            w = s_item.get_width_at(xl)
            u_pts.append((xc + xl, w / 2.0))
            d_pts.append((xc + xl, -w / 2.0))
        xc += s_item.length
        node_locs[node_chain[idx_sec + 1]] = xc

    x_rf_end = xc + 5.5
    u_pts.append((x_rf_end, 0.83))
    d_pts.append((x_rf_end, -0.83))
    main_poly = d_pts + list(reversed(u_pts))
    ax_main.add_patch(patches.Polygon(main_poly, closed=True, fc='#E5A93C', ec='#FFF8E1', lw=1.5))

    # 折弯偏置线 TL_bias
    bias_w = tl_bias.params['W']
    bias_l = tl_bias.params['L']
    sec_bias = CSTLSection(length=bias_l, w_start=bias_w, w_end=bias_w, m_order=1)
    bias_poly = sec_bias.generate_bent_polygon(
        x_start=0.0, y_start=sec_m1.w_start / 2.0, init_angle_deg=90.0,
        bend_angle_deg=-90.0, bend_radius=1.5, l1_ratio=0.45, bend_style="arc", num_points=45
    )
    ax_main.add_patch(patches.Polygon(bias_poly, closed=True, fc='#E5A93C', ec='#FFF8E1', lw=1.5))

    # Top 支节: TL_dstub_top_6
    jx_step8 = node_locs.get('net_N_step_8', node_locs.get(node_chain[1] if len(node_chain) > 1 else 'N_P1', xc * 0.5))
    w_junc = sec_m1.w_end
    sec_stub_top6 = CSTLSection(length=6.996, w_start=1.815, w_end=1.70, m_order=2, c1=[0, 0.06, -0.03])
    top6_poly = sec_stub_top6.generate_bent_polygon(
        x_start=jx_step8, y_start=w_junc / 2.0, init_angle_deg=90.0,
        bend_angle_deg=-90.0, bend_radius=1.2, l1_ratio=0.46, bend_style="arc", num_points=35
    )
    ax_main.add_patch(patches.Polygon(top6_poly, closed=True, fc='#E5A93C', ec='#FFF8E1', lw=1.5))

    # Bot 支节: TL_dstub_bot_7
    sec_stub_bot7 = CSTLSection(length=4.607, w_start=0.719, w_end=0.719, m_order=1)
    bot7_poly = sec_stub_bot7.generate_bent_polygon(
        x_start=jx_step8, y_start=-w_junc / 2.0, init_angle_deg=-90.0,
        bend_angle_deg=90.0, bend_radius=1.0, l1_ratio=0.55, bend_style="arc", num_points=35
    )
    ax_main.add_patch(patches.Polygon(bot7_poly, closed=True, fc='#E5A93C', ec='#FFF8E1', lw=1.5))

    # 末端 Top 支节: TL_dstub_top_3
    jx_rf = node_locs.get('net_N_main_rf', xc)
    sec_stub_top3 = CSTLSection(length=4.429, w_start=1.704, w_end=1.60, m_order=2, c1=[0, -0.05, 0.02])
    top3_poly = sec_stub_top3.generate_bent_polygon(
        x_start=jx_rf, y_start=0.83, init_angle_deg=90.0,
        bend_angle_deg=-90.0, bend_radius=1.0, l1_ratio=0.5, bend_style="arc", num_points=35
    )
    ax_main.add_patch(patches.Polygon(top3_poly, closed=True, fc='#E5A93C', ec='#FFF8E1', lw=1.5))

    # 贴片电容与过孔
    # C_Block (0402 隔直电容)
    cb_x = xc + 0.8
    ax_main.add_patch(patches.Rectangle((cb_x, -0.83), 0.8, 1.66, fc='#FFD54F', ec='#FFF', lw=1.2))
    ax_main.add_patch(patches.Rectangle((cb_x + 0.8, -0.55), 1.0, 1.1, fc='#37474F', ec='#ECEFF1', lw=1.0))
    ax_main.add_patch(patches.Rectangle((cb_x + 1.8, -0.83), 0.8, 1.66, fc='#FFD54F', ec='#FFF', lw=1.2))
    ax_main.text(cb_x + 1.3, -1.8, "C_Block (15pF 0402)\n[Murata 超低损隔直]", fontsize=7.5, color='#FFD54F', fontweight='bold', ha='center', va='top')

    # C_Bypass 旁路电容与接地过孔 (严格对齐 TL_bias 折弯水平末端中心: x=6.833, y=7.183)
    # TL_bias 终点 center_x=6.833, center_y=7.183
    N_pts = len(bias_poly) // 2
    bias_end_x = (bias_poly[N_pts-1][0] + bias_poly[N_pts][0]) / 2.0
    bias_end_y = (bias_poly[N_pts-1][1] + bias_poly[N_pts][1]) / 2.0

    bp_pad1_x = bias_end_x
    bp_pad1_w = 0.8
    bp_pad1_h = 0.8
    bp_chip_x = bp_pad1_x + bp_pad1_w
    bp_chip_w = 1.0
    bp_chip_h = 0.7
    bp_pad2_x = bp_chip_x + bp_chip_w
    bp_pad2_w = 0.8
    bp_pad2_h = 0.8
    via_x = bp_pad2_x + bp_pad2_w / 2.0
    via_y = bias_end_y

    # 左焊盘 (直接与 TL_bias 铜箔无缝相连，作为供电入口接入点)
    ax_main.add_patch(patches.Rectangle((bp_pad1_x, bias_end_y - bp_pad1_h/2.0), bp_pad1_w, bp_pad1_h, fc='#FFD54F', ec='#FFF', lw=1.0))
    # 0402 电容陶瓷本体
    ax_main.add_patch(patches.Rectangle((bp_chip_x, bias_end_y - bp_chip_h/2.0), bp_chip_w, bp_chip_h, fc='#37474F', ec='#ECEFF1', lw=1.0))
    # 右焊盘 (接地端)
    ax_main.add_patch(patches.Rectangle((bp_pad2_x, bias_end_y - bp_pad2_h/2.0), bp_pad2_w, bp_pad2_h, fc='#FFD54F', ec='#FFF', lw=1.0))
    # 接地微过孔 (打在右侧接地焊盘中心)
    ax_main.add_patch(patches.Circle((via_x, via_y), 0.35, fc='#000000', ec='#FFD54F', lw=1.5))
    ax_main.text(via_x, via_y, "G", ha='center', va='center', fontsize=5.5, color='#FFD54F', fontweight='bold')

    # C_Bypass 标注: 置于上方开阔区域，严禁重叠
    ax_main.text(bp_chip_x + bp_chip_w/2.0, bias_end_y + 1.2, "C_Bypass (15pF) + GND Via (φ0.7mm)\n[高频虚拟短路射频接地]",
                 fontsize=7.5, color='#FFD54F', fontweight='bold', ha='center', va='bottom')

    # 四角 M2 安装定位孔 (φ2.2mm)
    for cx, cy in [(bx_min + 2.5, by_min + 2.5), (bx_max - 2.5, by_min + 2.5),
                   (bx_min + 2.5, by_max - 2.5), (bx_max - 2.5, by_max - 2.5)]:
        ax_main.add_patch(patches.Circle((cx, cy), 1.1, fc='#000000', ec='#90A4AE', lw=1.2))
        ax_main.text(cx, cy - 1.8, "M2 Mount", ha='center', fontsize=6.5, color='#90A4AE')

    # 端口连接器与芯片焊接标注
    ax_main.annotate("Port 1: Drain 芯片漏极焊盘\n(对接 Cree CGH40010F 封装管芯)", xy=(0, 0), xytext=(-3.5, -4.5),
                     arrowprops=dict(arrowstyle="->", color='#00E676', lw=1.5),
                     fontsize=8.0, color='#00E676', fontweight='bold',
                     bbox=dict(boxstyle="round,pad=0.25", fc="#1B5E20", ec="#00E676"))

    ax_main.annotate("Port 2: RF Out 射频输出端\n(标准 50Ω 端接，对接 SMA 插座)", xy=(x_rf_end, 0), xytext=(x_rf_end - 6.5, -4.5),
                     arrowprops=dict(arrowstyle="->", color='#00E676', lw=1.5),
                     fontsize=8.0, color='#00E676', fontweight='bold',
                     bbox=dict(boxstyle="round,pad=0.25", fc="#1B5E20", ec="#00E676"))

    # Port 3 供电入口: 精确指向左焊盘 (bp_pad1_x + bp_pad1_w/2.0, bias_end_y)
    ax_main.annotate("Port 3: VDD 直流供电焊盘\n(+28V 稳压电源引线入口)", xy=(bp_pad1_x + bp_pad1_w/2.0, bias_end_y), xytext=(bp_pad1_x - 7.5, 9.8),
                     arrowprops=dict(arrowstyle="->", color='#00E676', lw=1.5),
                     fontsize=8.0, color='#00E676', fontweight='bold',
                     bbox=dict(boxstyle="round,pad=0.25", fc="#1B5E20", ec="#00E676"))

    # 各微带标注 (排布在各自无干扰的安全几何坐标)
    ax_main.text(xc/2.0, -3.2, f"主干: TL_main (W={m_tl1.params['W']:.2f}, L={m_tl1.params['L']:.2f}) + TL_ser_5 (W={m_tl2.params['W']:.2f}, L={m_tl2.params['L']:.2f})\n[无缝布尔熔合一体化铜箔，零内部白边嵌入]",
                 ha='center', fontsize=7.2, color='#E0F2F1', fontweight='bold',
                 bbox=dict(boxstyle="round,pad=0.2", fc="#004D40", ec="#00BFA5"))

    ax_main.text(jx_step8 + 3.2, 5.0, f"TL_dstub_top_6\nW={sec_stub_top6.w_start:.2f}mm, L={sec_stub_top6.length:.2f}mm\n[λ/4 二次谐波短路陷阱]",
                 fontsize=7.0, color='#FFF9C4', fontweight='bold', bbox=dict(boxstyle="round,pad=0.15", fc="#5D4037", ec="#FFD54F"))

    ax_main.text(jx_step8 + 1.5, -8.2, f"TL_dstub_bot_7\nW={sec_stub_bot7.w_start:.2f}mm, L={sec_stub_bot7.length:.2f}mm\n[非对称阻抗微调支节]",
                 fontsize=7.0, color='#FFF9C4', fontweight='bold', bbox=dict(boxstyle="round,pad=0.15", fc="#5D4037", ec="#FFD54F"))

    ax_main.text(jx_rf + 2.0, 5.8, f"TL_dstub_top_3\nW={sec_stub_top3.w_start:.2f}mm, L={sec_stub_top3.length:.2f}mm\n[带内高频边缘微调支节]",
                 fontsize=7.0, color='#FFF9C4', fontweight='bold', bbox=dict(boxstyle="round,pad=0.15", fc="#5D4037", ec="#FFD54F"))

    # 偏置线本体标注
    ax_main.text(1.2, 4.5, f"TL_bias\nW={bias_w:.3f} mm\nL={bias_l:.3f} mm",
                 fontsize=7.0, color='#FFF9C4', fontweight='bold', ha='left', va='center',
                 bbox=dict(boxstyle="round,pad=0.15", fc="#5D4037", ec="#FFD54F"))

    # 机械尺寸标注箭头 (42mm x 24mm)
    ax_main.annotate('', xy=(bx_max, by_max + 1.5), xytext=(bx_min, by_max + 1.5),
                     arrowprops=dict(arrowstyle='<->', color='#FFD54F', lw=1.5))
    ax_main.text((bx_min + bx_max)/2.0, by_max + 2.0, f"PCB 板框总长度 L = {bw:.2f} mm",
                 ha='center', va='bottom', fontsize=9, color='#FFD54F', fontweight='bold')

    ax_main.annotate('', xy=(bx_max + 1.5, by_min), xytext=(bx_max + 1.5, by_max),
                     arrowprops=dict(arrowstyle='<->', color='#FFD54F', lw=1.5))
    ax_main.text(bx_max + 2.0, (by_min + by_max)/2.0, f"PCB 总宽度\nW = {bh:.2f} mm",
                 ha='left', va='center', fontsize=9, color='#FFD54F', fontweight='bold', rotation=-90)

    ax_main.set_xlim(bx_min - 5.0, bx_max + 6.0)
    ax_main.set_ylim(by_min - 3.0, by_max + 4.0)
    ax_main.set_aspect('equal')
    ax_main.axis('off')

    # 底部叠层截面
    ax_sub.add_patch(patches.Rectangle((0.02, 0.65), 0.32, 0.22, fc='#E5A93C', ec='#FFF', lw=1.2))
    ax_sub.text(0.18, 0.76, "Top Copper: 35 μm (1 oz) 沉金 (ENIG)", ha='center', va='center', fontsize=8.5, fontweight='bold', color='#000')

    ax_sub.add_patch(patches.Rectangle((0.02, 0.22), 0.32, 0.43, fc='#2E7D32', ec='#FFF', lw=1.2))
    ax_sub.text(0.18, 0.435, "Substrate: Rogers RO4350B (H=0.762 mm, Er=3.66)", ha='center', va='center', fontsize=8.5, fontweight='bold', color='#FFF')

    ax_sub.add_patch(patches.Rectangle((0.02, 0.0), 0.32, 0.22, fc='#E5A93C', ec='#FFF', lw=1.2))
    ax_sub.text(0.18, 0.11, "Bottom Ground: 35 μm 纯铜完整接地平面", ha='center', va='center', fontsize=8.5, fontweight='bold', color='#000')

    tech_notes = [
        "【工程加工与表面装配技术规范】:",
        "1. 板材规格: Rogers RO4350B 碳氢陶瓷覆铜板, 介电常数 Er=3.66±0.05, 损耗角正切 TanD=0.0037, 介质厚度 H=0.762 mm (30 mil);",
        "2. 铜皮处理工艺: 表面沉金 ENIG (化学镍金, 金层厚度 2-3 μinch), 铜箔厚度 35 μm, 严禁喷锡以抑制高频边缘集肤损耗;",
        "3. 微带加工公差: 线宽蚀刻精度 ±15 μm, 特性阻抗公差 ±5%, 最小走线线宽 0.408 mm (TL_bias 偏置扼流支节);",
        "4. 沉铜过孔工艺: 接地过孔外径 φ0.70 mm, 钻孔直径 φ0.35 mm, 孔壁电镀铜厚 ≥ 25 μm, 顶部沉金严密覆盖;",
        "5. 表贴元件规范: CGH40010F 芯片贴于 Port 1 焊盘; 隔直与旁路电容选用 Murata 15 pF 0402 高 Q 射频微波电容。"
    ]
    y_pos = 0.88
    for note in tech_notes:
        ax_sub.text(0.38, y_pos, note, fontsize=7.5, color='#CFD8DC', va='top')
        y_pos -= 0.16

    plt.savefig(output_png, dpi=300, facecolor=fig.get_facecolor(), bbox_inches='tight')
    plt.close(fig)
    print(f"[成功] 300 DPI 最终加工级 PCB 物理装配图已重新生成: {output_png}")


def main():
    print("=" * 80)
    print("  正在基于最新最优网表生成工程加工文件与 300 DPI 装配图...")
    print("  项目负责人: 柳锐凯")
    print("=" * 80)

    dxf_path = os.path.join(RESULTS_DIR, "CSTL_Folded_Fabrication.dxf")
    gbr_path = os.path.join(RESULTS_DIR, "CSTL_Folded_TopCopper.gbr")
    png_path = os.path.join(RESULTS_DIR, "最终加工级PCB物理版图.png")

    generate_dxf_file(dxf_path)
    generate_gerber_rs274x(gbr_path)
    render_fabrication_drawing(png_path)


if __name__ == "__main__":
    main()
