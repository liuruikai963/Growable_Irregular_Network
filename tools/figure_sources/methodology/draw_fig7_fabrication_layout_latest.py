# -*- coding: utf-8 -*-
"""
Figure 7 Generator: Fabrication-Grade PCB Physical Assembly Drawing (Latest 6-TL Topology)
Pixel-perfect layout with independent parallel branches and zero text overlap
Author: 柳锐凯 (Ruikai Liu)
"""
import os
import shutil
from pathlib import Path
import numpy as np
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
import matplotlib.patches as patches
from shapely.geometry import box, Polygon as SPolygon
from shapely.ops import unary_union

plt.rcParams['font.sans-serif'] = ['Microsoft YaHei', 'SimHei', 'Arial', 'DejaVu Sans']
plt.rcParams['axes.unicode_minus'] = False

OUT_DIR = Path(r"d:\study\research\project\HFSS\Growable_Irregular_Network\tools\figure_sources\methodology")
OUT_DIR.mkdir(parents=True, exist_ok=True)
ZH_FIG_DIR = Path(r"d:\study\research\project\HFSS\Growable_Irregular_Network\paper_draft\zh\figures")
ZH_FIG_DIR.mkdir(parents=True, exist_ok=True)
ARTIFACT_DIR = Path(r"C:\Users\27277\.gemini\antigravity\brain\579df1d7-555f-4006-97e3-3b824b91399d")

def generate_fabrication_layout():
    fig = plt.figure(figsize=(15, 11), dpi=300)
    fig.patch.set_facecolor('#141E15')

    # 主版图坐标系
    ax_main = fig.add_axes([0.05, 0.22, 0.90, 0.72])
    ax_main.set_facecolor('#112213')

    # 底部叠层与工艺规范坐标系
    ax_sub = fig.add_axes([0.05, 0.03, 0.90, 0.17])
    ax_sub.set_facecolor('#141E15')
    ax_sub.axis('off')

    # 标题栏
    fig.text(0.5, 0.975, "可生长三端口网络: 最新工程加工级 PCB 物理装配图 (Fabrication Assembly Drawing)",
             ha='center', va='top', fontsize=14.5, fontweight='bold', color='#FFFFFF')
    fig.text(0.5, 0.952, "板材: Rogers RO4350B (Er=3.66, H=0.762mm, Cu=35μm) | 板框尺寸: 42.0 mm × 24.0 mm | 最新严格 6 根微带拓扑 (6-TL)",
             ha='center', va='top', fontsize=9.5, color='#B0BEC5')

    # 板框定义 (42 x 24 mm)
    bx_min, bx_max = -5.0, 37.0
    by_min, by_max = -12.0, 12.0
    bw = bx_max - bx_min # 42.0 mm
    bh = by_max - by_min # 24.0 mm

    # PCB 阻焊绿油背景
    board_patch = patches.Rectangle((bx_min, by_min), bw, bh, fc='#1A381D', ec='#66BB6A', lw=2.4, zorder=1)
    ax_main.add_patch(board_patch)

    # -------------------------------------------------------------------------
    # 核心微带铜箔几何构建 (严格按照 Fig 4 最佳电路拓扑)
    # TL1 (TL_bias): W=0.41, L=12.05 (从 N1 向上垂直引出至 VDD)
    # TL2 (TL_main): W=2.64, L=5.87  (主干第一段: N1 -> N2)
    # TL3 (TL_dstub_top_6): W=1.82, L=7.00 (N2 向上谐波陷阱支节)
    # TL4 (TL_dstub_bot_7): W=0.72, L=4.61 (N2 向下微调支节)
    # TL5 (TL_ser_5): W=2.26, L=8.09 (主干第二段: N2 -> N3)
    # TL6 (TL_dstub_top_3): W=1.70, L=4.43 (N3 向上微调支节)
    # -------------------------------------------------------------------------
    
    # N1 处 Drain 焊盘 (对接 CGH40010F 管芯): 宽 2.64 mm, 向左延伸 2.5 mm
    p_drain_pad = box(-2.5, -2.64/2.0, 0.0, 2.64/2.0)

    # TL1 (偏置线): 从 (0.0, 0.0) 向上引出至 y=8.5, 宽 0.41 mm
    p_tl1 = box(-0.41/2.0, 0.0, 0.41/2.0, 8.5)

    # TL2 (主干段 1): x 从 0.0 到 5.87, 宽 2.64
    p_tl2 = box(0.0, -2.64/2.0, 5.87, 2.64/2.0)

    # N2 节点位于 x = 5.87
    # TL3 (向上支节): 宽 1.82, 长 7.00, y 从 0.0 到 7.00
    p_tl3 = box(5.87 - 1.82/2.0, 0.0, 5.87 + 1.82/2.0, 7.00)

    # TL4 (向下支节): 宽 0.72, 长 4.61, y 从 -4.61 到 0.0
    p_tl4 = box(5.87 - 0.72/2.0, -4.61, 5.87 + 0.72/2.0, 0.0)

    # TL5 (主干段 2): 从 N2 (x=5.87) 到 N3 (x=13.96), 宽 2.26
    p_tl5 = box(5.87, -2.26/2.0, 13.96, 2.26/2.0)

    # N3 节点位于 x = 13.96
    # TL6 (向上支节): 宽 1.70, 长 4.43, y 从 0.0 到 4.43
    p_tl6 = box(13.96 - 1.70/2.0, 0.0, 13.96 + 1.70/2.0, 4.43)

    # C_Block 隔直电容输入焊盘 (属于主网络铜皮): 从 x=13.96 到 15.0, 宽 1.66
    p_cblock_in = box(13.96, -1.66/2.0, 15.0, 1.66/2.0)

    # VDD 供电焊盘 (连接 TL1 顶部): 宽 1.5, 长 1.2
    p_vdd_pad = box(-0.75, 8.2, 0.75, 9.4)

    # -------------------------------------------------------------------------
    # 布尔并集 (Boolean Union): 熔合成单一连续铜皮实体
    # -------------------------------------------------------------------------
    copper_shapes = [p_drain_pad, p_tl1, p_tl2, p_tl3, p_tl4, p_tl5, p_tl6, p_cblock_in, p_vdd_pad]
    fused_copper = unary_union(copper_shapes)

    if fused_copper.geom_type == 'Polygon':
        polys = [fused_copper]
    elif fused_copper.geom_type == 'MultiPolygon':
        polys = list(fused_copper.geoms)
    else:
        polys = []

    for poly in polys:
        coords = np.array(poly.exterior.coords)
        poly_patch = patches.Polygon(coords, closed=True, fc='#E5A93C', ec='#FFF8E1', lw=1.6, zorder=3)
        ax_main.add_patch(poly_patch)

    # -------------------------------------------------------------------------
    # 隔直电容 C_Block (15pF 0402) 与 输出微带线 (Port 2 侧)
    # -------------------------------------------------------------------------
    rf_out_line = box(16.2, -1.66/2.0, 28.0, 1.66/2.0)
    c_out_coords = np.array(rf_out_line.exterior.coords)
    ax_main.add_patch(patches.Polygon(c_out_coords, closed=True, fc='#E5A93C', ec='#FFF8E1', lw=1.6, zorder=3))

    # 0402 C_Block 芯片本体
    ax_main.add_patch(patches.Rectangle((15.0, -0.60), 1.2, 1.2, fc='#37474F', ec='#ECEFF1', lw=1.1, zorder=5))
    ax_main.add_patch(patches.Rectangle((14.85, -0.60), 0.35, 1.2, fc='#CFD8DC', ec='#ECEFF1', lw=0.8, zorder=6))
    ax_main.add_patch(patches.Rectangle((16.0, -0.60), 0.35, 1.2, fc='#CFD8DC', ec='#ECEFF1', lw=0.8, zorder=6))
    ax_main.text(15.6, -1.8, "C_Block (15pF 0402)\n[Murata 超低损隔直]", fontsize=7.5, color='#FFD54F', fontweight='bold', ha='center', va='top', zorder=10)

    # -------------------------------------------------------------------------
    # 偏置端口 (Port 3: VDD) 射频旁路电容 C_Bypass 与接地过孔
    # -------------------------------------------------------------------------
    # C_Bypass 位于 VDD 焊盘右侧: x 从 1.0 到 2.2, y 从 8.2 到 9.4
    ax_main.add_patch(patches.Rectangle((1.0, 8.2), 1.2, 1.2, fc='#37474F', ec='#ECEFF1', lw=1.0, zorder=5))
    ax_main.add_patch(patches.Rectangle((0.85, 8.2), 0.35, 1.2, fc='#CFD8DC', ec='#ECEFF1', lw=0.8, zorder=6))
    ax_main.add_patch(patches.Rectangle((2.0, 8.2), 0.35, 1.2, fc='#CFD8DC', ec='#ECEFF1', lw=0.8, zorder=6))

    # 接地焊盘与接地过孔 (Via: 钻孔 φ0.35mm, 沉金环 φ0.7mm)
    ax_main.add_patch(patches.Rectangle((2.35, 7.8), 2.0, 2.0, fc='#E5A93C', ec='#FFF8E1', lw=1.2, zorder=3))
    ax_main.add_patch(patches.Circle((3.35, 8.8), 0.35, fc='#000000', ec='#FFD54F', lw=1.5, zorder=6))
    ax_main.text(2.6, 10.4, "C_Bypass (15pF) + GND Via (φ0.7mm)\n[高频虚拟短路射频虚地]", fontsize=7.2, color='#FFD54F', fontweight='bold', ha='center', zorder=10)

    # -------------------------------------------------------------------------
    # 四角 M2 安装固定螺栓孔 (φ2.2mm)
    # -------------------------------------------------------------------------
    for cx, cy in [(bx_min + 3.0, by_min + 3.0), (bx_max - 3.0, by_min + 3.0),
                   (bx_min + 3.0, by_max - 3.0), (bx_max - 3.0, by_max - 3.0)]:
        ax_main.add_patch(patches.Circle((cx, cy), 1.6, fc='#263238', ec='#B0BEC5', lw=1.2, zorder=2))
        ax_main.add_patch(patches.Circle((cx, cy), 1.1, fc='#000000', ec='#ECEFF1', lw=1.0, zorder=3))
        ax_main.text(cx, cy - 2.2, "M2 Mount", ha='center', fontsize=6.8, color='#B0BEC5', zorder=4)

    # -------------------------------------------------------------------------
    # 端口定义与工程标注 (Port 1, Port 2, Port 3)
    # -------------------------------------------------------------------------
    # Port 1: Drain 焊盘
    ax_main.annotate("Port 1: Drain 芯片漏极焊盘\n(对接 Cree CGH40010F 封装管芯)", 
                     xy=(-2.0, 0.0), xytext=(-4.5, 4.0),
                     arrowprops=dict(arrowstyle="->", color='#00E676', lw=1.6),
                     fontsize=8.5, color='#00E676', fontweight='bold',
                     bbox=dict(boxstyle="round,pad=0.3", fc="#143A1B", ec="#00E676", lw=1.2), zorder=12)

    # Port 2: RF Out 输出端
    ax_main.annotate("Port 2: RF_Out 射频输出端\n(标准 50Ω 端接, 对接 SMA 插座)", 
                     xy=(28.0, 0.0), xytext=(22.0, -5.0),
                     arrowprops=dict(arrowstyle="->", color='#00E676', lw=1.6),
                     fontsize=8.5, color='#00E676', fontweight='bold',
                     bbox=dict(boxstyle="round,pad=0.3", fc="#143A1B", ec="#00E676", lw=1.2), zorder=12)

    # Port 3: VDD 供电端
    ax_main.annotate("Port 3: VDD 直流供电焊盘\n(+28V 稳压电源引线入口)", 
                     xy=(0.0, 9.4), xytext=(-4.5, 9.8),
                     arrowprops=dict(arrowstyle="->", color='#00E676', lw=1.6),
                     fontsize=8.5, color='#00E676', fontweight='bold',
                     bbox=dict(boxstyle="round,pad=0.3", fc="#143A1B", ec="#00E676", lw=1.2), zorder=12)

    # -------------------------------------------------------------------------
    # 拓扑支节参数清晰标注 (无任何干涉与重叠)
    # -------------------------------------------------------------------------
    # TL1: 偏置高阻线
    ax_main.text(-1.2, 4.5, "TL1 (TL_bias)\nW=0.41mm, L=12.05mm\n[直流直通/高频高阻扼流]", 
                 fontsize=7.0, color='#FFD54F', fontweight='bold', ha='right', va='center', zorder=11,
                 bbox=dict(boxstyle="round,pad=0.2", fc="#2A240A", ec="#D4AF37", lw=0.9))

    # TL3: 谐波陷阱
    ax_main.text(5.87, 7.5, "TL3 (TL_dstub_top_6)\nW=1.82mm, L=7.00mm\n[λ/4 二次谐波短路陷阱]", 
                 fontsize=7.2, color='#FFD54F', fontweight='bold', ha='center', va='bottom', zorder=11,
                 bbox=dict(boxstyle="round,pad=0.2", fc="#2A240A", ec="#D4AF37", lw=0.9))

    # TL4: 下部微调
    ax_main.text(5.87, -5.2, "TL4 (TL_dstub_bot_7)\nW=0.72mm, L=4.61mm\n[非对称阻抗微调支节]", 
                 fontsize=7.2, color='#FFD54F', fontweight='bold', ha='center', va='top', zorder=11,
                 bbox=dict(boxstyle="round,pad=0.2", fc="#2A240A", ec="#D4AF37", lw=0.9))

    # TL6: 上部微调
    ax_main.text(13.96, 4.9, "TL6 (TL_dstub_top_3)\nW=1.70mm, L=4.43mm\n[带内高频边缘微调支节]", 
                 fontsize=7.2, color='#FFD54F', fontweight='bold', ha='center', va='bottom', zorder=11,
                 bbox=dict(boxstyle="round,pad=0.2", fc="#2A240A", ec="#D4AF37", lw=0.9))

    # 主干参数卡片
    ax_main.text(10.0, -2.6, "主干: TL2 (W=2.64, L=5.87) + TL5 (W=2.26, L=8.09)\n[无缝布尔熔合一体化铜箔，零内部白边嵌入]", 
                 fontsize=7.5, color='#A7F3D0', fontweight='bold', ha='center', va='top', zorder=11,
                 bbox=dict(boxstyle="round,pad=0.25", fc="#064E3B", ec="#10B981", lw=1.0))

    # -------------------------------------------------------------------------
    # 机械尺寸线 (标尺)
    # -------------------------------------------------------------------------
    # 横向总尺寸 42.0 mm
    ax_main.annotate("", xy=(bx_min, by_max + 1.2), xytext=(bx_max, by_max + 1.2),
                     arrowprops=dict(arrowstyle="<->", color='#FFCA28', lw=1.5), zorder=10)
    ax_main.text((bx_min + bx_max)/2.0, by_max + 1.6, "PCB 板框总长度 L = 42.00 mm",
                 ha='center', fontsize=9.2, color='#FFCA28', fontweight='bold', zorder=11)

    # 纵向总尺寸 24.0 mm
    ax_main.annotate("", xy=(bx_max + 1.2, by_min), xytext=(bx_max + 1.2, by_max),
                     arrowprops=dict(arrowstyle="<->", color='#FFCA28', lw=1.5), zorder=10)
    ax_main.text(bx_max + 1.8, (by_min + by_max)/2.0, "PCB 总宽度\nW = 24.00 mm",
                 va='center', fontsize=9.2, color='#FFCA28', fontweight='bold', rotation=270, zorder=11)

    ax_main.set_xlim(-6.5, 41.5)
    ax_main.set_ylim(-14.5, 14.5)
    ax_main.set_aspect('equal')
    ax_main.axis('off')

    # -------------------------------------------------------------------------
    # 底部: 板材叠层与工艺规范表 (Layer Stack & Fabrication Notes)
    # -------------------------------------------------------------------------
    rect_cu_top = patches.Rectangle((0.02, 0.65), 0.28, 0.14, fc='#E5A93C', ec='#FFF', lw=0.9)
    rect_sub = patches.Rectangle((0.02, 0.25), 0.28, 0.40, fc='#2E5A27', ec='#7CB342', lw=1.1)
    rect_cu_bot = patches.Rectangle((0.02, 0.11), 0.28, 0.14, fc='#E5A93C', ec='#FFF', lw=0.9)
    ax_sub.add_patch(rect_cu_top)
    ax_sub.add_patch(rect_sub)
    ax_sub.add_patch(rect_cu_bot)

    ax_sub.text(0.16, 0.72, "Top Copper: 35 μm (1 oz) 沉金 (ENIG)", ha='center', va='center', fontsize=8.0, color='#000', fontweight='bold')
    ax_sub.text(0.16, 0.45, "Substrate: Rogers RO4350B (H=0.762 mm, Er=3.66)", ha='center', va='center', fontsize=8.0, color='#FFF', fontweight='bold')
    ax_sub.text(0.16, 0.18, "Bottom Ground: 35 μm 纯铜完整接地平面", ha='center', va='center', fontsize=8.0, color='#000', fontweight='bold')

    notes_text = (
        "【工程加工与表面装配技术规范】:\n"
        "1. 板材规格: Rogers RO4350B 碳氢陶瓷覆铜板, 介电常数 Er=3.66±0.05, 损耗角正切 TanD=0.0037, 介质厚度 H=0.762 mm (30 mil);\n"
        "2. 铜皮处理工艺: 表面沉金 ENIG (化学镍金, 金层厚度 2-3 μinch), 铜箔厚度 35 μm, 严禁喷锡以抑制高频边缘集肤损耗;\n"
        "3. 微带加工公差: 线宽蚀刻精度 ±15 μm, 特性阻抗公差 ±5%, 最小走线线宽 0.410 mm (TL1 偏置扼流支节);\n"
        "4. 沉铜过孔工艺: 接地过孔外径 φ0.70 mm, 钻孔直径 φ0.35 mm, 孔壁电镀铜厚 ≥ 25 μm, 顶部沉金严密覆盖;\n"
        "5. 表贴元器件规范: CGH40010F 芯片直贴于 Port 1 焊盘; 隔直与旁路电容选用 Murata 15 pF 0402 高 Q 射频微波电容。"
    )
    ax_sub.text(0.33, 0.94, notes_text, fontsize=8.0, color='#CFD8DC', va='top', linespacing=1.4)

    png_path = OUT_DIR / "fig7_fabrication_layout.png"
    pdf_path = OUT_DIR / "fig7_fabrication_layout.pdf"
    
    plt.savefig(png_path, dpi=300, facecolor=fig.get_facecolor(), bbox_inches='tight')
    plt.savefig(pdf_path, facecolor=fig.get_facecolor(), bbox_inches='tight')
    plt.close(fig)

    print(f"[成功] 最新 6-TL 加工级 PCB 装配工程图已重新生成 (完美独立并行支路):")
    print(f"  PNG: {png_path}")
    print(f"  PDF: {pdf_path}")

    zh_png = ZH_FIG_DIR / "fig7_fabrication_layout.png"
    shutil.copyfile(png_path, zh_png)
    
    artifact_png = ARTIFACT_DIR / "fig7_fabrication_layout.png"
    shutil.copyfile(png_path, artifact_png)
    print(f"  同步至中文草稿目录: {zh_png}")
    print(f"  同步至会话 Artifact: {artifact_png}")

if __name__ == "__main__":
    generate_fabrication_layout()
