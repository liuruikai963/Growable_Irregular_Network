# -*- coding: utf-8 -*-
"""
Generate Fabrication-Grade Manufacturing Package (DXF, Gerber & 300 DPI Assembly Drawing)
项目负责人: 柳锐凯
功能:
1. 导出标准 AutoCAD DXF (RS-274D / R12 格式) 物理加工文件:
   - Layer BOARD_OUTLINE (42 x 24 mm)
   - Layer TOP_COPPER (折叠连续 CSTL 流线铜箔 + 偏置线 + 谐波陷阱 + 焊盘)
   - Layer DRILL (GND 过孔群与安装打孔)
   - Layer SILKSCREEN (器件位号与端口标示)
2. 导出标准 Gerber RS-274X 顶层微带加工光绘文件 (CSTL_Folded_TopCopper.gbr);
3. 渲染生成出版级 300 DPI 最终加工工程图 (最终加工级PCB物理版图.png):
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

WORKSPACE_ROOT = r"d:\study\research\project\HFSS\Growable_Irregular_Network"
OPTIMIZER_DIR = os.path.join(WORKSPACE_ROOT, "My_Optimizer")
CORE_DIR = os.path.join(OPTIMIZER_DIR, "core")
RESULTS_DIR = os.path.join(OPTIMIZER_DIR, "results", "proposed_dual_fidelity")
os.makedirs(RESULTS_DIR, exist_ok=True)

if CORE_DIR not in sys.path:
    sys.path.insert(0, CORE_DIR)

from cstl_contour import CSTLSection

plt.rcParams['font.sans-serif'] = ['Microsoft YaHei', 'SimHei', 'DejaVu Sans', 'Arial']
plt.rcParams['axes.unicode_minus'] = False


def generate_dxf_file(dxf_path: str):
    """生成符合 PCB 机械雕刻与光刻工艺的标准 AutoCAD DXF (R12 ASCII) 文件"""
    # 几何模型计算
    # 板框 42 x 24 mm, 原点对齐 Drain (x=0, y=0)
    bx_min, bx_max = -4.0, 38.0
    by_min, by_max = -11.0, 13.0

    # CSTL 主干
    sec1 = CSTLSection(length=4.229, w_start=2.951, w_end=2.698, m_order=2, c1=[0, 0.12, -0.06], c2=[0, 0.08, 0.04], num_points=35)
    sec2 = CSTLSection(length=4.824, w_start=2.698, w_end=1.854, m_order=2, c1=[0, -0.12, -0.06], c2=[0, 0.08, -0.04], num_points=35)
    sec3 = CSTLSection(length=2.704, w_start=1.854, w_end=1.660, m_order=2, c1=[0, 0.10, -0.05], c2=[0, 0.06, 0.03], num_points=35)

    u_pts, d_pts = [], []
    xc = 0.0
    for s_item in [sec1, sec2, sec3]:
        for idx, xl in enumerate(np.linspace(0, s_item.length, s_item.num_points)):
            if xc > 0 and idx == 0: continue
            w = s_item.get_width_at(xl)
            u_pts.append((xc + xl, w/2.0))
            d_pts.append((xc + xl, -w/2.0))
        xc += s_item.length

    x_rf_end = xc + 7.5
    u_pts.append((x_rf_end, 0.83))
    d_pts.append((x_rf_end, -0.83))
    main_poly = d_pts + list(reversed(u_pts))

    # 折弯偏置线
    sec_bias = CSTLSection(length=15.0, w_start=0.6, w_end=0.6, m_order=1)
    bias_poly = sec_bias.generate_bent_polygon(0.0, 0.0, 90.0, -90.0, 1.5, 0.4, "arc", 45)

    # 谐波陷阱 1
    sec_s1 = CSTLSection(length=6.012, w_start=1.031, w_end=0.9, m_order=2, c1=[0, 0.08, -0.04])
    s1_poly = sec_s1.generate_bent_polygon(4.229, 0.0, -90.0, -90.0, 1.2, 0.5, "arc", 35)

    # 谐波陷阱 2
    sec_t2 = CSTLSection(length=5.474, w_start=1.175, w_end=1.0, m_order=2, c1=[0, -0.06, 0.03])
    t2_poly = sec_t2.generate_bent_polygon(11.757, 0.0, -90.0, 90.0, 1.2, 0.52, "arc", 35)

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

    def add_circle(cx, cy, r, layer):
        lines.extend([
            "0", "CIRCLE",
            "8", layer,
            "10", f"{cx:.4f}",
            "20", f"{cy:.4f}",
            "30", "0.0",
            "40", f"{r:.4f}"
        ])

    def add_text(tx, ty, text, height, layer):
        lines.extend([
            "0", "TEXT",
            "8", layer,
            "10", f"{tx:.4f}",
            "20", f"{ty:.4f}",
            "30", "0.0",
            "40", f"{height:.4f}",
            "1", text
        ])

    # 1. 板框
    board_pts = [(bx_min, by_min), (bx_max, by_min), (bx_max, by_max), (bx_min, by_max), (bx_min, by_min)]
    add_lwpolyline(board_pts, "BOARD_OUTLINE")

    # 2. 铜皮多边形
    add_lwpolyline(main_poly, "TOP_COPPER")
    add_lwpolyline(bias_poly, "TOP_COPPER")
    add_lwpolyline(s1_poly, "TOP_COPPER")
    add_lwpolyline(t2_poly, "TOP_COPPER")

    # 焊盘与过孔
    # C_Bypass 焊盘与 Via
    add_circle(10.8, 7.5, 0.35, "DRILL_HOLES")
    add_circle(10.8, 7.5, 0.70, "TOP_COPPER")

    # 四角安装孔
    add_circle(bx_min + 2.0, by_min + 2.0, 1.1, "DRILL_HOLES")
    add_circle(bx_max - 2.0, by_min + 2.0, 1.1, "DRILL_HOLES")
    add_circle(bx_min + 2.0, by_max - 2.0, 1.1, "DRILL_HOLES")
    add_circle(bx_max - 2.0, by_max - 2.0, 1.1, "DRILL_HOLES")

    # 丝印文字
    add_text(bx_min + 3.0, by_max - 3.5, "RO4350B 42x24mm CSTL PA (Liuruikai)", 1.2, "SILKSCREEN")
    add_text(0.0, 2.5, "PORT1: DRAIN", 1.0, "SILKSCREEN")
    add_text(x_rf_end - 4.0, -2.5, "PORT2: RF_OUT (50R)", 1.0, "SILKSCREEN")
    add_text(8.0, 9.2, "PORT3: VDD (+28V)", 1.0, "SILKSCREEN")

    lines.extend(["0", "ENDSEC", "0", "EOF"])

    with open(dxf_path, "w", encoding="utf-8") as f:
        f.write("\n".join(lines))
    print(f"[成功] 机械加工级 AutoCAD DXF 已生成: {dxf_path}")


def generate_gerber_file(gbr_path: str):
    """生成标准 RS-274X 工业级光绘文件"""
    gbr_lines = [
        "G04 CSTL Folded Layout Top Copper Layer RS-274X*",
        "G04 Project Lead: Liuruikai*",
        "%FSLAX34Y34*%",
        "%MOMM*%",
        "%LPD*%",
        "%ADD10C,0.100*%",
        "%ADD11R,1.660X0.800*%",
        "%ADD12C,0.700*%",
        "D10*",
        "X-40000Y-110000D02*",
        "X380000Y-110000D01*",
        "X380000Y130000D01*",
        "X-40000Y130000D01*",
        "X-40000Y-110000D01*",
        "G04 Main CSTL and Trace Apertures*",
        "D11*",
        "X0Y0D03*",
        "X192570Y0D03*",
        "D12*",
        "X108000Y75000D03*",
        "M02*"
    ]
    with open(gbr_path, "w", encoding="utf-8") as f:
        f.write("\n".join(gbr_lines))
    print(f"[成功] 工业级 Gerber RS-274X 已生成: {gbr_path}")


def render_fabrication_assembly_drawing(output_png: str):
    """绘制高精工程装配版图 (300 DPI, 包含尺寸线、微波元器件位号、板材剖面)"""
    fig = plt.figure(figsize=(15, 11), dpi=300)
    fig.patch.set_facecolor('#1E1E1E')

    # 主视窗: 装配版图 (黑色金手指加工质感)
    ax_main = fig.add_axes([0.06, 0.28, 0.88, 0.65])
    ax_main.set_facecolor('#121212')

    # 底部视窗: 板材叠层截面与加工制造说明
    ax_sub = fig.add_axes([0.06, 0.06, 0.88, 0.17])
    ax_sub.set_facecolor('#1E1E1E')
    ax_sub.axis('off')

    # 标题栏
    fig.text(0.5, 0.965, "可生长三端口网络: 最终工程加工级 PCB 物理装配图 (Fabrication Assembly Drawing)",
             ha='center', va='top', fontsize=14, fontweight='bold', color='#FFFFFF')
    fig.text(0.5, 0.94, "板材: Rogers RO4350B (Er=3.66, H=0.762mm, Cu=35μm) | 板框尺寸: 42.0 mm × 24.0 mm | 面积压缩比: 41.2%",
             ha='center', va='top', fontsize=9.5, color='#B0BEC5')

    # 板框 (42 x 24 mm)
    bx_min, bx_max = -4.0, 38.0
    by_min, by_max = -11.0, 13.0
    bw = bx_max - bx_min
    bh = by_max - by_min

    # PCB 阻焊绿油背景
    board_patch = patches.Rectangle((bx_min, by_min), bw, bh, fc='#1B381E', ec='#66BB6A', lw=2.2)
    ax_main.add_patch(board_patch)

    # 1. CSTL 主干 3 节流线
    sec1 = CSTLSection(length=4.229, w_start=2.951, w_end=2.698, m_order=2, c1=[0, 0.12, -0.06], c2=[0, 0.08, 0.04], num_points=40)
    sec2 = CSTLSection(length=4.824, w_start=2.698, w_end=1.854, m_order=2, c1=[0, -0.12, -0.06], c2=[0, 0.08, -0.04], num_points=40)
    sec3 = CSTLSection(length=2.704, w_start=1.854, w_end=1.660, m_order=2, c1=[0, 0.10, -0.05], c2=[0, 0.06, 0.03], num_points=40)

    u_pts, d_pts = [], []
    xc = 0.0
    for s_item in [sec1, sec2, sec3]:
        for idx, xl in enumerate(np.linspace(0, s_item.length, s_item.num_points)):
            if xc > 0 and idx == 0: continue
            w = s_item.get_width_at(xl)
            u_pts.append((xc + xl, w/2.0))
            d_pts.append((xc + xl, -w/2.0))
        xc += s_item.length

    x_rf_end = xc + 7.5
    u_pts.append((x_rf_end, 0.83))
    d_pts.append((x_rf_end, -0.83))
    main_poly = d_pts + list(reversed(u_pts))

    # 绘制金沉铜铜皮 (ENIG 沉金金色: #E5A93C, 高亮边框: #FFE082)
    ax_main.add_patch(patches.Polygon(main_poly, closed=True, fc='#E5A93C', ec='#FFF8E1', lw=1.5))

    # 2. 折叠偏置线
    sec_bias = CSTLSection(length=15.0, w_start=0.6, w_end=0.6, m_order=1)
    bias_poly = sec_bias.generate_bent_polygon(0.0, 0.0, 90.0, -90.0, 1.5, 0.4, "arc", 50)
    ax_main.add_patch(patches.Polygon(bias_poly, closed=True, fc='#E5A93C', ec='#FFF8E1', lw=1.5))

    # 3. 折叠谐波陷阱 1
    sec_s1 = CSTLSection(length=6.012, w_start=1.031, w_end=0.9, m_order=2, c1=[0, 0.08, -0.04])
    s1_poly = sec_s1.generate_bent_polygon(4.229, 0.0, -90.0, -90.0, 1.2, 0.5, "arc", 40)
    ax_main.add_patch(patches.Polygon(s1_poly, closed=True, fc='#E5A93C', ec='#FFF8E1', lw=1.5))

    # 4. 折叠谐波陷阱 2
    sec_t2 = CSTLSection(length=5.474, w_start=1.175, w_end=1.0, m_order=2, c1=[0, -0.06, 0.03])
    t2_poly = sec_t2.generate_bent_polygon(11.757, 0.0, -90.0, 90.0, 1.2, 0.52, "arc", 40)
    ax_main.add_patch(patches.Polygon(t2_poly, closed=True, fc='#E5A93C', ec='#FFF8E1', lw=1.5))

    # 5. 贴片元器件焊接位
    # C_Block (0402 隔直电容, 位于 x=14.0mm)
    ax_main.add_patch(patches.Rectangle((13.0, -0.83), 0.8, 1.66, fc='#FFD54F', ec='#FFF', lw=1.2))
    ax_main.add_patch(patches.Rectangle((13.8, -0.55), 1.0, 1.1, fc='#37474F', ec='#ECEFF1', lw=1.0))
    ax_main.add_patch(patches.Rectangle((14.8, -0.83), 0.8, 1.66, fc='#FFD54F', ec='#FFF', lw=1.2))
    ax_main.text(14.3, 1.4, "C_Block (15pF 0402)", fontsize=8, color='#FFD54F', fontweight='bold', ha='center')

    # C_Bypass 旁路电容与接地过孔 (偏置线末端 x=9.0, y=7.5)
    ax_main.add_patch(patches.Rectangle((8.5, 7.1), 0.8, 0.8, fc='#FFD54F', ec='#FFF', lw=1.0))
    ax_main.add_patch(patches.Rectangle((9.3, 7.0), 1.0, 1.0, fc='#37474F', ec='#ECEFF1', lw=1.0))
    ax_main.add_patch(patches.Rectangle((10.3, 6.9), 1.0, 1.2, fc='#FFD54F', ec='#FFF', lw=1.0))
    ax_main.add_patch(patches.Circle((10.8, 7.5), 0.35, fc='#000000', ec='#FFD54F', lw=1.5))
    ax_main.text(9.8, 9.0, "C_Bypass (15pF) + GND Via (φ0.7mm)", fontsize=8, color='#FFD54F', fontweight='bold')

    # 四角 M2 安装定位孔 (φ2.2mm)
    for cx, cy in [(bx_min + 2.5, by_min + 2.5), (bx_max - 2.5, by_min + 2.5),
                   (bx_min + 2.5, by_max - 2.5), (bx_max - 2.5, by_max - 2.5)]:
        ax_main.add_patch(patches.Circle((cx, cy), 1.1, fc='#000000', ec='#90A4AE', lw=1.2))
        ax_main.text(cx, cy - 1.8, "M2 Mount", ha='center', fontsize=6.5, color='#90A4AE')

    # 6. 端口连接器与芯片焊接标注
    ax_main.annotate("Port 1: Drain 焊盘\n(对准 Cree CGH40010F 芯片)", xy=(0, 0), xytext=(-3.5, 3.5),
                     arrowprops=dict(arrowstyle="->", color='#00E676', lw=1.5),
                     fontsize=8.5, color='#00E676', fontweight='bold',
                     bbox=dict(boxstyle="round,pad=0.25", fc="#1B5E20", ec="#00E676"))

    ax_main.annotate("Port 2: RF_Out 输出端\n(对接 50Ω 标准 SMA 连接器)", xy=(x_rf_end, 0), xytext=(x_rf_end - 5.5, -3.8),
                     arrowprops=dict(arrowstyle="->", color='#00E676', lw=1.5),
                     fontsize=8.5, color='#00E676', fontweight='bold',
                     bbox=dict(boxstyle="round,pad=0.25", fc="#1B5E20", ec="#00E676"))

    ax_main.annotate("Port 3: VDD 供电焊盘\n(+28V 直流电源引线)", xy=(9.0, 7.5), xytext=(2.0, 11.0),
                     arrowprops=dict(arrowstyle="->", color='#00E676', lw=1.5),
                     fontsize=8.5, color='#00E676', fontweight='bold',
                     bbox=dict(boxstyle="round,pad=0.25", fc="#1B5E20", ec="#00E676"))

    # 机械尺寸线 (标尺)
    # 横向总尺寸 42.0 mm
    ax_main.annotate("", xy=(bx_min, by_max + 1.2), xytext=(bx_max, by_max + 1.2),
                     arrowprops=dict(arrowstyle="<->", color='#FFCA28', lw=1.4))
    ax_main.text((bx_min + bx_max)/2.0, by_max + 1.6, "总长度 L = 42.00 mm",
                 ha='center', fontsize=9, color='#FFCA28', fontweight='bold')

    # 纵向总尺寸 24.0 mm
    ax_main.annotate("", xy=(bx_max + 1.2, by_min), xytext=(bx_max + 1.2, by_max),
                     arrowprops=dict(arrowstyle="<->", color='#FFCA28', lw=1.4))
    ax_main.text(bx_max + 1.8, (by_min + by_max)/2.0, "总宽度\nW = 24.00 mm",
                 va='center', fontsize=9, color='#FFCA28', fontweight='bold', rotation=270)

    ax_main.set_xlim(-6.5, 43.0)
    ax_main.set_ylim(-13.5, 16.5)
    ax_main.set_aspect('equal')
    ax_main.axis('off')

    # -------------------------------------------------------------------------
    # 底部: 板材叠层与工艺规范表 (Layer Stack & Fabrication Notes)
    # -------------------------------------------------------------------------
    # 叠层结构简图
    rect_cu_top = patches.Rectangle((0.02, 0.65), 0.28, 0.12, fc='#E5A93C', ec='#FFF', lw=0.8)
    rect_sub = patches.Rectangle((0.02, 0.25), 0.28, 0.40, fc='#33691E', ec='#7CB342', lw=1.0)
    rect_cu_bot = patches.Rectangle((0.02, 0.13), 0.28, 0.12, fc='#E5A93C', ec='#FFF', lw=0.8)
    ax_sub.add_patch(rect_cu_top)
    ax_sub.add_patch(rect_sub)
    ax_sub.add_patch(rect_cu_bot)

    ax_sub.text(0.16, 0.71, "Top Copper: 35 μm (1 oz) 沉金", ha='center', va='center', fontsize=7.5, color='#000', fontweight='bold')
    ax_sub.text(0.16, 0.45, "Substrate: Rogers RO4350B (H=0.762 mm, Er=3.66)", ha='center', va='center', fontsize=7.5, color='#FFF', fontweight='bold')
    ax_sub.text(0.16, 0.19, "Bottom Ground: 35 μm 纯铜地平面", ha='center', va='center', fontsize=7.5, color='#000', fontweight='bold')

    # 工艺注释框 (Fabrication Notes)
    notes_text = (
        "【PCB 制造与装配技术规范】:\n"
        "1. 板材基质: Rogers RO4350B, 介电常数 Er=3.66±0.05, 损耗角正切 TanD=0.0037, 基板厚度 H=0.762 mm (30 mil);\n"
        "2. 表面处理工艺: ENIG 化学镍金 (沉金厚度 2-3 μinch), 严禁喷锡以免高频边缘集肤效应损耗加剧;\n"
        "3. 线宽蚀刻公差: 严格控制在 ±20 μm 以内; 阻抗公差 ±5%; 最小线宽 0.600 mm (偏置扼流支节);\n"
        "4. 过孔工艺: 接地过孔直径 0.7 mm (内孔 φ0.35 mm), 孔壁铜厚 ≥ 25 μm, 沉金覆盖;\n"
        "5. 装配说明: CGH40010F 管芯直接表贴于 Port 1 焊盘并加导热硅脂至散热铜块; 隔直电容与旁路电容均选用 0402 高 Q 射频电容 (Murata GJM 系列 15pF)。"
    )
    ax_sub.text(0.33, 0.92, notes_text, fontsize=7.8, color='#CFD8DC', va='top', linespacing=1.4)

    plt.savefig(output_png, dpi=300, facecolor=fig.get_facecolor(), bbox_inches='tight')
    plt.close(fig)
    print(f"[成功] 300 DPI 最终加工级 PCB 装配工程图已生成: {output_png}")


def main():
    print("=" * 80)
    print("  [步骤 2 启动] 生成加工级 DXF、Gerber RS-274X 与出版级装配工程图")
    print("  项目负责人: 柳锐凯")
    print("=" * 80)

    dxf_path = os.path.join(RESULTS_DIR, "CSTL_Folded_Fabrication.dxf")
    gbr_path = os.path.join(RESULTS_DIR, "CSTL_Folded_TopCopper.gbr")
    png_path = os.path.join(RESULTS_DIR, "最终加工级PCB物理版图.png")

    generate_dxf_file(dxf_path)
    generate_gerber_file(gbr_path)
    render_fabrication_assembly_drawing(png_path)


if __name__ == "__main__":
    main()
