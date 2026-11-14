# -*- coding: utf-8 -*-
"""
Generate Standalone Clean CSTL PCB Layout Drawing
专门生成独立、单幅、无多余对比子图的高精 PCB 物理版图
严格物理对齐偏置线终端与 VDD 焊盘，零文字重叠
"""
import sys, os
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
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
import matplotlib.patches as patches
import numpy as np
import shutil

plt.rcParams['font.sans-serif'] = ['Microsoft YaHei', 'SimHei', 'DejaVu Sans', 'Arial']
plt.rcParams['axes.unicode_minus'] = False

def render_standalone_layout():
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

    fig = plt.figure(figsize=(14, 8.5), dpi=300)
    ax = fig.add_subplot(111)
    fig.patch.set_facecolor('#1E1E1E')
    ax.set_facecolor('#142416')

    bx_min, bx_max = -4.0, 38.0
    by_min, by_max = -11.0, 13.0
    bw = bx_max - bx_min
    bh = by_max - by_min
    ax.add_patch(patches.Rectangle((bx_min, by_min), bw, bh, fc='#1A2E1D', ec='#66BB6A', lw=2.2))

    # 主干微带 (TL_main + TL_ser_5)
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
    ax.add_patch(patches.Polygon(main_poly, closed=True, fc='#E5A93C', ec='#FFF8E1', lw=1.5))

    # 偏置线 TL_bias
    bias_w = tl_bias.params['W']
    bias_l = tl_bias.params['L']
    sec_bias = CSTLSection(length=bias_l, w_start=bias_w, w_end=bias_w, m_order=1)
    bias_poly = np.array(sec_bias.generate_bent_polygon(
        x_start=0.0, y_start=sec_m1.w_start / 2.0, init_angle_deg=90.0,
        bend_angle_deg=-90.0, bend_radius=1.5, l1_ratio=0.45, bend_style='arc', num_points=45
    ))
    ax.add_patch(patches.Polygon(bias_poly, closed=True, fc='#E5A93C', ec='#FFF8E1', lw=1.5))

    # Top6 支节 (net_N_step_8)
    jx_step8 = node_locs.get('net_N_step_8', node_locs.get(node_chain[1] if len(node_chain) > 1 else 'N_P1', xc * 0.5))
    w_junc = sec_m1.w_end
    sec_stub_top6 = CSTLSection(length=6.996, w_start=1.815, w_end=1.70, m_order=2, c1=[0, 0.06, -0.03])
    top6_poly = sec_stub_top6.generate_bent_polygon(
        x_start=jx_step8, y_start=w_junc / 2.0, init_angle_deg=90.0,
        bend_angle_deg=-90.0, bend_radius=1.2, l1_ratio=0.46, bend_style='arc', num_points=35
    )
    ax.add_patch(patches.Polygon(top6_poly, closed=True, fc='#E5A93C', ec='#FFF8E1', lw=1.5))

    # Bot7 支节 (net_N_step_8)
    sec_stub_bot7 = CSTLSection(length=4.607, w_start=0.719, w_end=0.719, m_order=1)
    bot7_poly = sec_stub_bot7.generate_bent_polygon(
        x_start=jx_step8, y_start=-w_junc / 2.0, init_angle_deg=-90.0,
        bend_angle_deg=90.0, bend_radius=1.0, l1_ratio=0.55, bend_style='arc', num_points=35
    )
    ax.add_patch(patches.Polygon(bot7_poly, closed=True, fc='#E5A93C', ec='#FFF8E1', lw=1.5))

    # Top3 支节 (net_N_main_rf)
    jx_rf = node_locs.get('net_N_main_rf', xc)
    sec_stub_top3 = CSTLSection(length=4.429, w_start=1.704, w_end=1.60, m_order=2, c1=[0, -0.05, 0.02])
    top3_poly = sec_stub_top3.generate_bent_polygon(
        x_start=jx_rf, y_start=0.83, init_angle_deg=90.0,
        bend_angle_deg=-90.0, bend_radius=1.0, l1_ratio=0.5, bend_style='arc', num_points=35
    )
    ax.add_patch(patches.Polygon(top3_poly, closed=True, fc='#E5A93C', ec='#FFF8E1', lw=1.5))

    # C_Block 隔直电容
    cb_x = xc + 0.8
    ax.add_patch(patches.Rectangle((cb_x, -0.83), 0.8, 1.66, fc='#FFD54F', ec='#FFF', lw=1.2))
    ax.add_patch(patches.Rectangle((cb_x + 0.8, -0.55), 1.0, 1.1, fc='#37474F', ec='#ECEFF1', lw=1.0))
    ax.add_patch(patches.Rectangle((cb_x + 1.8, -0.83), 0.8, 1.66, fc='#FFD54F', ec='#FFF', lw=1.2))
    # C_Block 标注放在右侧上方空白区 (x=19.8, y=+2.5)，彻底避开 TL_dstub_top_3 支节
    ax.text(cb_x + 3.8, 2.5, "C_Block (15pF 0402)\n[超低损隔直电容]", fontsize=7.2, color='#FFD54F', fontweight='bold', ha='left', va='center',
            bbox=dict(boxstyle="round,pad=0.15", fc="#37474F", ec="#FFD54F"))

    # C_Bypass 严格物理对齐 TL_bias 折弯水平末端中心: x=6.833, y=7.183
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

    # 左焊盘 (直接与 TL_bias 铜箔紧密相连，作为供电入口接入点)
    ax.add_patch(patches.Rectangle((bp_pad1_x, bias_end_y - bp_pad1_h/2.0), bp_pad1_w, bp_pad1_h, fc='#FFD54F', ec='#FFF', lw=1.0))
    # 0402 电容陶瓷本体
    ax.add_patch(patches.Rectangle((bp_chip_x, bias_end_y - bp_chip_h/2.0), bp_chip_w, bp_chip_h, fc='#37474F', ec='#ECEFF1', lw=1.0))
    # 右焊盘 (接地端)
    ax.add_patch(patches.Rectangle((bp_pad2_x, bias_end_y - bp_pad2_h/2.0), bp_pad2_w, bp_pad2_h, fc='#FFD54F', ec='#FFF', lw=1.0))
    # 接地微过孔 (打在右侧接地焊盘中心)
    ax.add_patch(patches.Circle((via_x, via_y), 0.35, fc='#000000', ec='#FFD54F', lw=1.5))
    ax.text(via_x, via_y, "G", ha='center', va='center', fontsize=6.0, color='#FFD54F', fontweight='bold')

    ax.text(bp_chip_x + bp_chip_w/2.0, bias_end_y + 1.2, "C_Bypass (15pF) + GND Via (φ0.7mm)\n[高频虚拟短路射频接地]",
            fontsize=7.5, color='#FFD54F', fontweight='bold', ha='center', va='bottom')

    # 四角 M2 安装定位孔
    for cx_m, cy_m in [(bx_min + 2.5, by_min + 2.5), (bx_max - 2.5, by_min + 2.5),
                       (bx_min + 2.5, by_max - 2.5), (bx_max - 2.5, by_max - 2.5)]:
        ax.add_patch(patches.Circle((cx_m, cy_m), 1.1, fc='#000000', ec='#90A4AE', lw=1.2))
        ax.text(cx_m, cy_m - 1.8, "M2 Mount", ha='center', fontsize=6.5, color='#90A4AE')

    # 三大端口标注 (位置彻底避开，零重叠)
    ax.annotate("Port 1: Drain 芯片漏极焊盘\n(对接 Cree CGH40010F 封装管芯)", xy=(0, 0), xytext=(-3.5, -6.5),
                arrowprops=dict(arrowstyle="->", color='#00E676', lw=1.5),
                fontsize=8.0, color='#00E676', fontweight='bold',
                bbox=dict(boxstyle="round,pad=0.25", fc="#1B5E20", ec="#00E676"))

    ax.annotate("Port 2: RF Out 射频输出端\n(标准 50Ω 端接，对接 SMA 插座)", xy=(x_rf_end, 0), xytext=(x_rf_end - 6.0, -6.5),
                arrowprops=dict(arrowstyle="->", color='#00E676', lw=1.5),
                fontsize=8.0, color='#00E676', fontweight='bold',
                bbox=dict(boxstyle="round,pad=0.25", fc="#1B5E20", ec="#00E676"))

    # Port 3 供电入口: 精确指向左焊盘中心 (bp_pad1_x + bp_pad1_w/2.0, bias_end_y)
    ax.annotate("Port 3: VDD 直流供电焊盘\n(+28V 稳压电源引线入口)", xy=(bp_pad1_x + bp_pad1_w/2.0, bias_end_y), xytext=(bp_pad1_x - 7.5, 9.8),
                arrowprops=dict(arrowstyle="->", color='#00E676', lw=1.5),
                fontsize=8.0, color='#00E676', fontweight='bold',
                bbox=dict(boxstyle="round,pad=0.25", fc="#1B5E20", ec="#00E676"))

    # 各微带参数标注 (主干标注放在 y=-2.8 居中，下方与 Port 1/2 的 y=-6.5 留足距离)
    ax.text(xc/2.0, -2.8, "主干: TL_main (W=2.64, L=5.87) + TL_ser_5 (W=2.26, L=8.09)\n[无缝布尔熔合一体化铜箔，零内部白边嵌入]",
            ha='center', fontsize=7.2, color='#E0F2F1', fontweight='bold',
            bbox=dict(boxstyle="round,pad=0.2", fc="#004D40", ec="#00BFA5"))

    ax.text(jx_step8 + 3.2, 5.0, "TL_dstub_top_6\nW=1.82mm, L=7.00mm\n[λ/4 二次谐波短路陷阱]",
            fontsize=7.0, color='#FFF9C4', fontweight='bold', bbox=dict(boxstyle="round,pad=0.15", fc="#5D4037", ec="#FFD54F"))

    ax.text(jx_step8 + 1.5, -8.2, "TL_dstub_bot_7\nW=0.72mm, L=4.61mm\n[非对称阻抗微调支节]",
            fontsize=7.0, color='#FFF9C4', fontweight='bold', bbox=dict(boxstyle="round,pad=0.15", fc="#5D4037", ec="#FFD54F"))

    ax.text(jx_rf + 2.0, 5.8, "TL_dstub_top_3\nW=1.70mm, L=4.43mm\n[带内高频边缘微调支节]",
            fontsize=7.0, color='#FFF9C4', fontweight='bold', bbox=dict(boxstyle="round,pad=0.15", fc="#5D4037", ec="#FFD54F"))

    ax.text(1.2, 4.5, f"TL_bias\nW={bias_w:.3f} mm\nL={bias_l:.3f} mm",
            fontsize=7.0, color='#FFF9C4', fontweight='bold', ha='left', va='center',
            bbox=dict(boxstyle="round,pad=0.15", fc="#5D4037", ec="#FFD54F"))

    # 外框标注 (42.00 mm x 24.00 mm)
    ax.annotate('', xy=(bx_max, by_max + 1.5), xytext=(bx_min, by_max + 1.5),
                arrowprops=dict(arrowstyle='<->', color='#FFD54F', lw=1.5))
    ax.text((bx_min + bx_max)/2.0, by_max + 2.0, f"PCB 板框总长度 L = {bw:.2f} mm",
            ha='center', va='bottom', fontsize=9, color='#FFD54F', fontweight='bold')

    ax.annotate('', xy=(bx_max + 1.5, by_min), xytext=(bx_max + 1.5, by_max),
                arrowprops=dict(arrowstyle='<->', color='#FFD54F', lw=1.5))
    ax.text(bx_max + 2.0, (by_min + by_max)/2.0, f"PCB 总宽度\nW = {bh:.2f} mm",
            ha='left', va='center', fontsize=9, color='#FFD54F', fontweight='bold', rotation=-90)

    ax.set_title("可生长三端口网络: 最新工程加工级 PCB 物理版图 (Rogers RO4350B, 42.0 mm × 24.0 mm)",
                 fontsize=12, fontweight='bold', color='#FFFFFF', pad=14)

    ax.set_xlim(bx_min - 5.0, bx_max + 6.0)
    ax.set_ylim(by_min - 3.0, by_max + 4.0)
    ax.set_aspect('equal')
    ax.axis('off')

    out_p = os.path.join(RESULTS_DIR, "可生长三端口网络_最终加工级PCB物理版图.png")
    plt.savefig(out_p, dpi=300, facecolor=fig.get_facecolor(), bbox_inches='tight')
    plt.close(fig)

    art_dst = r"C:\Users\27277\.gemini\antigravity\brain\579df1d7-555f-4006-97e3-3b824b91399d\可生长三端口网络_最终加工级PCB物理版图.png"
    shutil.copy2(out_p, art_dst)
    print(f"[成功] 独立版图已输出: {out_p}")

if __name__ == "__main__":
    render_standalone_layout()
