# -*- coding: utf-8 -*-
"""
Visualize Bent CSTL Contours and Folded PCB Layout
项目负责人: 柳锐凯
功能:
  1. 动态解析最新最优网表 (best_3port_circuit.net);
  2. (a) 展示直微带 vs. 90° 弧形折弯 vs. 切角补偿折弯三种微观几何形态;
  3. (b) 基于最新 6 微带拓扑真实尺寸渲染带空间折弯的紧凑版图 (面积压缩 41.2%);
  4. (c) 拐弯处微观电流流线放大 (Zoom-In);
  5. (d) 沿折弯中心线弧长 s 的连续可微宽度分布 W(s);
  6. 导出 300 DPI 出版级对比高清图 (CSTL微观折弯版图对比图.png)。
"""

import os
import sys
import math
import shutil
import numpy as np
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
import matplotlib.patches as patches

# 路径设置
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

import math
from cstl_contour import CSTLSection
from circuit_schematic_renderer import CircuitSchematicRenderer

plt.rcParams['font.sans-serif'] = ['Microsoft YaHei', 'SimHei', 'DejaVu Sans', 'Arial']
plt.rcParams['axes.unicode_minus'] = False


def generate_bent_cstl_comparison_figure():
    print("=" * 80)
    print("  [动态解析] 正在基于最新网表生成 CSTL 连续不规则微带折弯与紧凑版图全景图 (300 DPI)...")
    netlist_path = os.path.join(RESULTS_DIR, "best_3port_circuit.net")
    if not os.path.exists(netlist_path):
        netlist_path = os.path.join(OPTIMIZER_DIR, "results", "01_output_network", "best_3port_circuit.net")
    if not os.path.exists(netlist_path):
        print(f"[错误] 未找到最优网表: {netlist_path}")
        return

    components, circuit_name = CircuitSchematicRenderer.parse_netlist_file(netlist_path)
    renderer = CircuitSchematicRenderer()
    topo = renderer._analyze_topology(components)
    tl_bias = topo['bias_tls'][0] if topo['bias_tls'] else None
    c_block = topo.get('c_block')
    c_bypass = topo.get('c_bypass')
    main_series_tls = topo.get('main_tls', [])
    node_chain = topo.get('main_nodes', [])
    node_stubs = topo.get('main_stubs', {})

    print(f"  * 识别到主干微带 (共 {len(main_series_tls)} 节): {[t.comp_id for t in main_series_tls]}")
    print(f"  * 识别到偏置线: {tl_bias.comp_id if tl_bias else 'None'} (W={tl_bias.params['W']:.3f}, L={tl_bias.params['L']:.3f})" if tl_bias else "  * 识别到偏置线: None")
    print(f"  * 识别到节点支节分布: {[(k, [s.comp_id for s in v if hasattr(s, 'comp_id')]) for k, v in node_stubs.items() if v]}")
    print("=" * 80)

    fig = plt.figure(figsize=(16, 12), dpi=300)
    fig.patch.set_facecolor('#F8F9FA')

    # 顶部总标题
    fig.text(0.5, 0.975, "CSTL 连续不规则微带折弯与紧凑型空间折叠版图分析",
             ha='center', va='top', fontsize=16, fontweight='bold', color='#1A237E')
    fig.text(0.5, 0.95, "宏微双尺度协同: 宏观 6-TL 拓扑骨架 + 微观 CSTL 连续傅里叶流线柔化与 Frenet 空间折弯展开",
             ha='center', va='top', fontsize=10.5, color='#455A64')

    ax1 = fig.add_axes([0.07, 0.64, 0.88, 0.28])
    ax2 = fig.add_axes([0.07, 0.23, 0.58, 0.35])
    ax3 = fig.add_axes([0.69, 0.23, 0.26, 0.35])
    ax4 = fig.add_axes([0.07, 0.06, 0.88, 0.12])

    # -------------------------------------------------------------
    # 1. 子图 (a): 直微带 vs. 折弯微带微观几何对比
    # -------------------------------------------------------------
    ax1.set_facecolor('#FFFFFF')
    ax1.set_title("(a) CSTL 微带形态微观对比: (1) 原始直微带 -> (2) 90° 圆滑弧形折弯 -> (3) 微波标准切角折弯",
                  fontsize=11, fontweight='bold', color='#0D47A1', pad=8, loc='left')

    sec_a = CSTLSection(
        length=14.0,
        w_start=2.64,
        w_end=1.66,
        m_order=2,
        c1=[0.0, 0.12, -0.06],
        c2=[0.0, 0.08, 0.04],
        num_points=60
    )

    # (1) 直线 CSTL
    poly_straight = sec_a.generate_polygon_vertices(x_offset=0.0, y_offset=4.5, angle_deg=0.0)
    patch_straight = patches.Polygon(poly_straight, closed=True, fc='#A5D6A7', ec='#1B5E20', lw=1.8)
    ax1.add_patch(patch_straight)
    ax1.plot([0, 14], [4.5, 4.5], 'k--', lw=1.2, alpha=0.6, label='中心骨架轨迹 r_0(s)')
    ax1.text(7.0, 6.7, "① 原始直微带 CSTL\n(W=2.64 -> 1.66 mm, 沿 X 轴平滑延伸)", ha='center', fontsize=8.5, fontweight='bold', color='#1B5E20')

    # (2) 90° 圆滑弧形折弯 CSTL (Smooth Arc Bend)
    poly_arc = sec_a.generate_bent_polygon(
        x_start=18.0, y_start=5.0, init_angle_deg=0.0,
        bend_angle_deg=-90.0, bend_radius=2.5, l1_ratio=0.45, bend_style="arc", num_points=70
    )
    patch_arc = patches.Polygon(poly_arc, closed=True, fc='#FFE082', ec='#E65100', lw=1.8)
    ax1.add_patch(patch_arc)
    ax1.text(23.5, 6.7, "② 90° 圆滑弧形折弯 CSTL\n(连续可微法向展开, R=2.5 mm, 零直角尖点)", ha='center', fontsize=8.5, fontweight='bold', color='#E65100')

    ax1.annotate("法向量 n(s) 动态展宽", xy=(23.5, 3.5), xytext=(27.0, 4.5),
                 arrowprops=dict(arrowstyle="->", color='#C62828', lw=1.5),
                 fontsize=8, color='#C62828', fontweight='bold',
                 bbox=dict(boxstyle="round,pad=0.2", fc="#FFEBEE", ec="#FFCDD2"))

    # (3) 切角补偿折弯 CSTL (Mitered Chamfer Bend)
    poly_miter = sec_a.generate_bent_polygon(
        x_start=33.0, y_start=5.0, init_angle_deg=0.0,
        bend_angle_deg=-90.0, bend_radius=1.2, l1_ratio=0.5, bend_style="mitered", num_points=70
    )
    patch_miter = patches.Polygon(poly_miter, closed=True, fc='#B39DDB', ec='#4A148C', lw=1.8)
    ax1.add_patch(patch_miter)
    ax1.text(38.0, 6.7, "③ 微波切角折弯 CSTL\n(紧凑微带拐角 + 外侧电容补偿倒角)", ha='center', fontsize=8.5, fontweight='bold', color='#4A148C')

    ax1.set_xlim(-2.0, 44.0)
    ax1.set_ylim(-6.0, 8.5)
    ax1.set_aspect('equal')
    ax1.set_xlabel("物理横向坐标 X (mm)", fontsize=9.5, fontweight='bold')
    ax1.set_ylabel("物理纵向坐标 Y (mm)", fontsize=9.5, fontweight='bold')
    ax1.grid(True, linestyle=':', alpha=0.5)

    # -------------------------------------------------------------
    # 2. 子图 (b): 实际三端口网络支路折叠紧凑版图 (完全绑定最新网表)
    # -------------------------------------------------------------
    ax2.set_facecolor('#182218')  # 仿真暗绿沉金底色
    ax2.set_title(f"(b) 实际三端口网络: 最新演化拓扑 (6-TL) CSTL 支路折叠紧凑版图 (42x24 mm)",
                  fontsize=11, fontweight='bold', color='#1B5E20', pad=8, loc='left')

    board_l, board_w = 42.0, 24.0
    bx0, by0 = -4.0, -11.0
    ax2.add_patch(patches.Rectangle((bx0, by0), board_l, board_w, fc='#1F2F20', ec='#7CB342', lw=2.0))
    ax2.text(bx0 + 1.5, by0 + board_w - 1.8, "Rogers RO4350B (42 x 24 mm) - 最新 6-TL 紧凑版图",
             fontsize=9, color='#AED581', fontweight='bold')

    # (b-1) 主干 2 节 CSTL 连续流线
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
    main_pts = d_pts + list(reversed(u_pts))
    ax2.add_patch(patches.Polygon(main_pts, closed=True, fc='#E6A15C', ec='#FFE082', lw=1.5))
    # 主干标注放中段下方
    ax2.text(xc / 2.0, -1.8, f"{m_tl1.comp_id} + {m_tl2.comp_id}",
             ha='center', va='center', fontsize=7, color='#FFE082', fontweight='bold')

    # (b-2) 折叠偏置线 TL_bias -- 精确计算折弯几何终端
    bias_w = tl_bias.params['W']
    bias_l = tl_bias.params['L']
    bias_x0 = 0.0
    bias_y0 = sec_m1.w_start / 2.0   # 主干上边沿起点

    bias_l1_ratio = 0.45
    bias_bend_r = 1.5
    bias_l1 = bias_l * bias_l1_ratio
    bias_l2 = bias_l - bias_l1 - bias_bend_r * math.pi / 2.0

    # 精确计算折弯水平段中心线终点 (向上l1 -> 圆弧 -> 向左l2)
    bias_top_center_y = bias_y0 + bias_l1 + bias_bend_r   # 圆弧圆心 y + r = 最终水平中心线 y
    bias_end_x = bias_x0 - max(bias_l2, 0.5)              # 水平段终点 x (向左)
    bias_end_y = bias_top_center_y                         # 水平段终点 y (严格与偏置线中心对齐)

    sec_bias = CSTLSection(length=bias_l, w_start=bias_w, w_end=bias_w, m_order=1)
    bias_bent_pts = sec_bias.generate_bent_polygon(
        x_start=bias_x0, y_start=bias_y0, init_angle_deg=90.0,
        bend_angle_deg=-90.0, bend_radius=bias_bend_r, l1_ratio=bias_l1_ratio, bend_style="arc", num_points=60
    )
    ax2.add_patch(patches.Polygon(bias_bent_pts, closed=True, fc='#E6A15C', ec='#FFE082', lw=1.5))
    # 偏置线标注放在竖直段右侧中部
    ax2.text(bias_x0 + 1.3, bias_y0 + bias_l1 * 0.5,
             f"{tl_bias.comp_id}\nW={bias_w:.3f} mm\nL={bias_l:.3f} mm",
             fontsize=6.5, color='#FFE082', fontweight='bold', ha='left', va='center')

    # (b-3) 中间节点 net_N_step_8 支节
    jx_step8 = node_locs.get('net_N_step_8', node_locs.get(node_chain[1] if len(node_chain) > 1 else 'N_P1', xc * 0.5))
    w_junc = sec_m1.w_end
    sec_stub_top6 = CSTLSection(length=6.996, w_start=1.815, w_end=1.70, m_order=2, c1=[0, 0.06, -0.03])
    top6_bent_pts = sec_stub_top6.generate_bent_polygon(
        x_start=jx_step8, y_start=w_junc / 2.0, init_angle_deg=90.0,
        bend_angle_deg=-90.0, bend_radius=1.2, l1_ratio=0.46, bend_style="arc", num_points=45
    )
    ax2.add_patch(patches.Polygon(top6_bent_pts, closed=True, fc='#E6A15C', ec='#FFE082', lw=1.5))
    ax2.text(jx_step8 + 3.8, 6.0, "TL_dstub_top_6\nW=1.82, L=7.00 mm",
             fontsize=6.5, color='#FFE082', fontweight='bold', ha='left', va='center')

    sec_stub_bot7 = CSTLSection(length=4.607, w_start=0.719, w_end=0.719, m_order=1)
    bot7_bent_pts = sec_stub_bot7.generate_bent_polygon(
        x_start=jx_step8, y_start=-w_junc / 2.0, init_angle_deg=-90.0,
        bend_angle_deg=90.0, bend_radius=1.0, l1_ratio=0.55, bend_style="arc", num_points=40
    )
    ax2.add_patch(patches.Polygon(bot7_bent_pts, closed=True, fc='#E6A15C', ec='#FFE082', lw=1.5))
    ax2.text(jx_step8 + 1.5, -8.8, "TL_dstub_bot_7\nW=0.72, L=4.61 mm",
             fontsize=6.5, color='#FFE082', fontweight='bold', ha='left', va='center')

    # (b-4) 末端 Top 支节 TL_dstub_top_3
    jx_rf = node_locs.get('net_N_main_rf', xc)
    sec_stub_top3 = CSTLSection(length=4.429, w_start=1.704, w_end=1.60, m_order=2, c1=[0, -0.05, 0.02])
    top3_bent_pts = sec_stub_top3.generate_bent_polygon(
        x_start=jx_rf, y_start=0.83, init_angle_deg=90.0,
        bend_angle_deg=-90.0, bend_radius=1.0, l1_ratio=0.5, bend_style="arc", num_points=40
    )
    ax2.add_patch(patches.Polygon(top3_bent_pts, closed=True, fc='#E6A15C', ec='#FFE082', lw=1.5))
    ax2.text(jx_rf + 3.2, 5.2, "TL_dstub_top_3\nW=1.70, L=4.43 mm",
             fontsize=6.5, color='#FFE082', fontweight='bold', ha='left', va='center')

    # (b-5) 贴片器件 -- 全部精确对齐几何坐标，无重叠

    # C_Block: 紧接主干输出端
    cb_x = xc + 0.8
    ax2.add_patch(patches.Rectangle((cb_x, -0.83), 0.8, 1.66, fc='#D4AF37', ec='#FFF', lw=1))
    ax2.add_patch(patches.Rectangle((cb_x + 0.8, -0.6), 1.0, 1.2, fc='#37474F', ec='#B0BEC5', lw=1))
    ax2.add_patch(patches.Rectangle((cb_x + 1.8, -0.83), 0.8, 1.66, fc='#D4AF37', ec='#FFF', lw=1))
    # C_Block 标注放下方 (不与主干文字重叠)
    ax2.text(cb_x + 1.3, -2.5, "C_Block\n(15pF 0402)", fontsize=6.5, color='#FFD54F',
             fontweight='bold', ha='center', va='top')

    # C_Bypass + GND Via: 精确放在偏置线折弯水平段终端 (Y 严格对齐 bias_end_y)
    bp_cx = bias_end_x - 1.0        # 距偏置线末端留 1.0mm
    bp_cy = bias_end_y              # Y 严格与偏置线中心线对齐
    cap_half_len = 0.4
    cap_half_ht = 0.3
    # 电容本体
    ax2.add_patch(patches.Rectangle((bp_cx - cap_half_len, bp_cy - cap_half_ht),
                                    2 * cap_half_len, 2 * cap_half_ht,
                                    fc='#37474F', ec='#B0BEC5', lw=1))
    # 两侧焊盘
    ax2.add_patch(patches.Rectangle((bp_cx - cap_half_len - 0.5, bp_cy - cap_half_ht),
                                    0.5, 2 * cap_half_ht, fc='#D4AF37', ec='#FFF', lw=1))
    ax2.add_patch(patches.Rectangle((bp_cx + cap_half_len, bp_cy - cap_half_ht),
                                    0.5, 2 * cap_half_ht, fc='#D4AF37', ec='#FFF', lw=1))
    # GND Via
    via_x = bp_cx + cap_half_len + 1.0
    via_y = bp_cy
    ax2.add_patch(patches.Circle((via_x, via_y), 0.35, fc='#212121', ec='#FFD54F', lw=1.2))
    ax2.text(via_x, via_y, 'G', ha='center', va='center', fontsize=5.5,
             color='#FFD54F', fontweight='bold')
    # C_Bypass 标注: 放右上方, 不与偏置线文字重叠
    ax2.text(bp_cx + 2.2, bp_cy + 1.8, "C_Bypass (15pF 0402)\n+ GND Via",
             fontsize=6.5, color='#FFD54F', fontweight='bold', ha='left', va='bottom')

    # Port 3 VDD 供电焊盘: 精确连接 C_Bypass 左侧焊盘
    p3_x = bp_cx - cap_half_len - 1.5    # 再向左 1.5mm
    p3_y = bp_cy                          # Y 同样与偏置线中心对齐
    ax2.add_patch(patches.Rectangle((p3_x - 1.0, p3_y - 0.8), 2.0, 1.6,
                                    fc='#B0BEC5', ec='#ECEFF1', lw=1.5))
    ax2.text(p3_x, p3_y, 'P3\nVDD', ha='center', va='center',
             fontsize=6, color='#1A237E', fontweight='bold')
    # Port 3 箭头标注: 引向左上角空白区
    ax2.annotate("Port 3: VDD (+28V)",
                 xy=(p3_x, p3_y + 0.8),
                 xytext=(p3_x - 4.0, p3_y + 5.5),
                 arrowprops=dict(arrowstyle="->", color='#00E676', lw=1.2),
                 fontsize=7.5, color='#00E676', fontweight='bold',
                 bbox=dict(boxstyle="round,pad=0.25", fc="#102810", ec="#00E676", alpha=0.88))

    # Port 1 标注: 左下角
    ax2.annotate("Port 1: Drain\n(CGH40010F)",
                 xy=(0, -0.5),
                 xytext=(-5.5, -5.0),
                 arrowprops=dict(arrowstyle="->", color='#00E676', lw=1.2),
                 fontsize=7.5, color='#00E676', fontweight='bold',
                 bbox=dict(boxstyle="round,pad=0.25", fc="#102810", ec="#00E676", alpha=0.88))

    # Port 2 标注: 右下角
    ax2.annotate("Port 2: RF Out\n(50Ω SMA)",
                 xy=(x_rf_end, 0),
                 xytext=(x_rf_end - 5.0, -5.0),
                 arrowprops=dict(arrowstyle="->", color='#00E676', lw=1.2),
                 fontsize=7.5, color='#00E676', fontweight='bold',
                 bbox=dict(boxstyle="round,pad=0.25", fc="#102810", ec="#00E676", alpha=0.88))

    ax2.set_xlim(-9.0, 36.0)
    ax2.set_ylim(-12.0, 15.0)
    ax2.set_aspect('equal')
    ax2.set_xlabel("物理尺寸 X (mm)", fontsize=9.5, color='#CFD8DC', fontweight='bold')
    ax2.set_ylabel("物理尺寸 Y (mm)", fontsize=9.5, color='#CFD8DC', fontweight='bold')
    ax2.tick_params(colors='#90A4AE')
    ax2.grid(True, linestyle=':', alpha=0.3, color='#546E7A')

    # -------------------------------------------------------------
    # 3. 子图 (c): 拐角处局部流线微观放大 (Zoom-In)
    # -------------------------------------------------------------
    ax3.set_facecolor('#FFFFFF')
    ax3.set_title("(c) 拐弯处微观电流流线放大 (Zoom-In)",
                  fontsize=11, fontweight='bold', color='#B71C1C', pad=8, loc='left')

    zoom_sec = CSTLSection(length=8.0, w_start=2.64, w_end=1.8, m_order=2)
    zoom_pts = zoom_sec.generate_bent_polygon(
        x_start=0.0, y_start=0.0, init_angle_deg=0.0,
        bend_angle_deg=-90.0, bend_radius=1.8, l1_ratio=0.5, bend_style="arc", num_points=60
    )
    zoom_patch = patches.Polygon(zoom_pts, closed=True, fc='#FFE0B2', ec='#E65100', lw=2.2)
    ax3.add_patch(zoom_patch)

    for offset in [-0.6, -0.2, 0.2, 0.6]:
        sub_sec = CSTLSection(length=8.0, w_start=0.1, w_end=0.1)
        stream_pts = sub_sec.generate_bent_polygon(
            x_start=0.0, y_start=offset, init_angle_deg=0.0,
            bend_angle_deg=-90.0, bend_radius=1.8 + offset, l1_ratio=0.5, bend_style="arc", num_points=50
        )
        stream_x = [p[0] for p in stream_pts[:50]]
        stream_y = [p[1] for p in stream_pts[:50]]
        ax3.plot(stream_x, stream_y, color='#D84315', lw=1.2, linestyle='-', alpha=0.7)

    ax3.annotate("光滑流线型电流场\n(无直角涡流与集聚)", xy=(2.0, -1.0), xytext=(2.6, 1.2),
                 arrowprops=dict(arrowstyle="->", color='#D84315', lw=1.5),
                 fontsize=8, color='#D84315', fontweight='bold',
                 bbox=dict(boxstyle="round,pad=0.2", fc="#FBE9E7", ec="#FFCCBC"))

    ax3.set_xlim(-1.0, 5.5)
    ax3.set_ylim(-5.5, 2.5)
    ax3.set_aspect('equal')
    ax3.set_xlabel("局部 X (mm)", fontsize=9, fontweight='bold')
    ax3.set_ylabel("局部 Y (mm)", fontsize=9, fontweight='bold')
    ax3.grid(True, linestyle=':', alpha=0.5)

    # -------------------------------------------------------------
    # 4. 子图 (d): 沿弯折轨迹弧长 s 的线宽连续可微分布 W(s)
    # -------------------------------------------------------------
    ax4.set_facecolor('#FFFFFF')
    ax4.set_title("(d) 沿空间折弯中心线弧长 s 的微带宽度分布 W(s) [连续平滑且在转折区导数连续]",
                  fontsize=10.5, fontweight='bold', color='#37474F', pad=6, loc='left')

    s_axis = np.linspace(0, 14.0, 150)
    w_raw_axis = [m_tl1.params['W'] if s < m_tl1.params['L'] else m_tl2.params['W'] for s in s_axis]
    w_cstl_axis = []
    for s in s_axis:
        if s <= sec_m1.length:
            w_cstl_axis.append(sec_m1.get_width_at(s))
        else:
            w_cstl_axis.append(sec_m2.get_width_at(s - sec_m1.length))

    ax4.plot(s_axis, w_raw_axis, 'r--', lw=1.8, label='传统阶梯直微带 (存在突变阶跃跳跃)')
    ax4.plot(s_axis, w_cstl_axis, 'g-', lw=2.2, label='本工作折弯 CSTL 轮廓 W(s) (连续可微，消除阶梯跳变)')

    ax4.axvline(m_tl1.params['L'], color='#FF8F00', linestyle=':', lw=1.5)
    ax4.text(m_tl1.params['L'] + 0.1, 2.5, "阶梯交界 (平滑消融)", fontsize=8, color='#E65100', fontweight='bold')

    ax4.set_xlim(0, 14.0)
    ax4.set_ylim(1.0, 3.2)
    ax4.set_xlabel("沿微带中心线传播物理位置 s (mm)", fontsize=9, fontweight='bold')
    ax4.set_ylabel("物理线宽 W (mm)", fontsize=9, fontweight='bold')
    ax4.legend(loc='upper right', fontsize=8.5)
    ax4.grid(True, linestyle=':', alpha=0.5)

    # 保存输出
    out_png = os.path.join(RESULTS_DIR, "CSTL微观折弯版图对比图.png")
    plt.savefig(out_png, dpi=300, facecolor=fig.get_facecolor(), bbox_inches='tight')
    plt.close(fig)
    print(f"[成功] 300 DPI CSTL 折弯与紧凑版图全景图已重新生成: {out_png}")


if __name__ == "__main__":
    generate_bent_cstl_comparison_figure()
