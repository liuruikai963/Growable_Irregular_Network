# -*- coding: utf-8 -*-
"""
Figure 3 Generator: Dual-Fidelity Cascade Evaluation & Nonlinear Energy-State Feedback Pipeline
IEEE Transactions on Microwave Theory and Techniques Publication-Ready Architecture Diagram
Author: 柳锐凯 (Ruikai Liu)
Option A: Dual-Track Funnel Gatekeeper & Waveform-Pareto Phase Space Co-Evolution Flow
"""

import sys
from pathlib import Path
import numpy as np
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
import matplotlib.patches as patches
from matplotlib.patches import FancyBboxPatch, FancyArrowPatch, PathPatch, Rectangle, Circle
from matplotlib.path import Path as MPath

# 字体配置
plt.rcParams['font.sans-serif'] = ['Microsoft YaHei', 'Arial', 'DejaVu Sans', 'SimHei']
plt.rcParams['mathtext.fontset'] = 'cm'
plt.rcParams['axes.unicode_minus'] = False

def draw_fig03_option_a(output_png, output_pdf=None):
    # 画布尺寸: 14.2 x 5.3 英寸, 300 DPI (标准顶刊通栏黄金比例)
    fig, ax = plt.subplots(figsize=(14.2, 5.3), dpi=300)
    fig.patch.set_facecolor('#FFFFFF')
    ax.set_xlim(0, 14.2)
    ax.set_ylim(0, 5.3)
    ax.axis('off')

    # 顶刊核心色谱体系 (低饱和、高对比、严谨微波工程)
    C_FRAME_BG = "#FAFAFA"       # 浅灰优雅底板
    C_BORDER   = "#CBD5E1"       # 结构细边线
    C_NAVY     = "#0F172A"       # 主标题深黑
    C_SLATE    = "#475569"       # 辅助灰色
    C_BLUE_S11 = "#1D4ED8"       # S11 深海蓝
    C_RED_GATE = "#BE123C"       # 门禁/反馈典雅暗深红
    C_GREEN_OK = "#15803D"       # 晋级翡翠绿
    C_COPPER   = "#D97706"       # 微带覆铜金棕
    C_TL_NODE  = "#1E293B"       # 元件节点深板岩灰
    C_NET_NODE = "#BE123C"       # 网络连接节点红
    C_PARETO   = "#7C3AED"       # 帕累托紫

    # 1. 外部主画框
    main_frame = FancyBboxPatch((0.18, 0.15), 13.84, 5.0,
                                boxstyle="Round,pad=0.06,rounding_size=0.15",
                                facecolor=C_FRAME_BG, edgecolor=C_BORDER, lw=1.2, zorder=0)
    ax.add_patch(main_frame)

    # 顶部专业标题
    ax.text(7.1, 4.95, "双保真度真值级联评估体系与非线性能量状态场反哺闭环",
            fontsize=12.2, fontweight='bold', color=C_NAVY, ha='center', va='top')
    ax.text(7.1, 4.68, "Dual-Fidelity Cascade True-Value Evaluation Pipeline and Nonlinear Energy-State Feedback Loop",
            fontsize=7.8, fontstyle='italic', color=C_SLATE, ha='center', va='top')

    # =========================================================================
    # 阶段 1: 待评估离散拓扑候选种群 (x: 0.4 ~ 2.6, y: 1.5 ~ 4.4)
    # =========================================================================
    p1_box = FancyBboxPatch((0.45, 1.45), 2.25, 2.95,
                            boxstyle="Round,pad=0.04,rounding_size=0.10",
                            facecolor="#FFFFFF", edgecolor="#E2E8F0", lw=1.0, zorder=1)
    ax.add_patch(p1_box)

    ax.text(1.575, 4.25, "候选微带拓扑种群", fontsize=8.6, fontweight='bold', color=C_NAVY, ha='center', va='top')
    ax.text(1.575, 4.07, "Candidate Population $\\mathcal{G}_i$", fontsize=7.2, color=C_SLATE, ha='center', va='top')

    # 绘制拓扑二部图结构 (上部)
    # 主干节点
    y_graph = 3.65
    n_pts = [(0.75, y_graph), (1.575, y_graph), (2.4, y_graph)]
    tl_pts = [(1.16, y_graph), (1.98, y_graph)]
    # 谐波陷阱支节
    n_stub = (1.575, y_graph - 0.50)
    tl_stub = (1.575, y_graph - 0.25)

    # 连线
    ax.plot([0.75, 2.4], [y_graph, y_graph], color=C_SLATE, lw=1.2, zorder=2)
    ax.plot([1.575, 1.575], [y_graph, y_graph - 0.50], color=C_SLATE, lw=1.2, zorder=2)

    # 节点
    for pt in n_pts:
        ax.add_patch(plt.Circle(pt, 0.075, facecolor=C_NET_NODE, edgecolor='white', lw=0.8, zorder=4))
    ax.add_patch(plt.Circle(n_stub, 0.075, facecolor=C_NET_NODE, edgecolor='white', lw=0.8, zorder=4))
    for pt in tl_pts:
        ax.add_patch(FancyBboxPatch((pt[0]-0.09, pt[1]-0.06), 0.18, 0.12, boxstyle="Square,pad=0",
                                    facecolor=C_TL_NODE, edgecolor='none', zorder=4))
    ax.add_patch(FancyBboxPatch((tl_stub[0]-0.09, tl_stub[1]-0.06), 0.18, 0.12, boxstyle="Square,pad=0",
                                facecolor=C_TL_NODE, edgecolor='none', zorder=4))

    ax.text(0.70, y_graph + 0.12, "$P_1$ (Drain)", fontsize=6.8, color=C_NAVY, ha='center')
    ax.text(2.45, y_graph + 0.12, "$P_2$ (RF)", fontsize=6.8, color=C_NAVY, ha='center')
    ax.text(1.575, y_graph - 0.65, "$P_3$ (VDD)", fontsize=6.8, color=C_NAVY, ha='center')

    # 下部：映射物理微带版图 (半透明微带覆铜)
    y_cu = 2.40
    # 主干覆铜
    ax.add_patch(FancyBboxPatch((0.70, y_cu - 0.15), 1.75, 0.30, boxstyle="Square,pad=0",
                                facecolor=C_COPPER, edgecolor="#78350F", lw=0.8, alpha=0.9, zorder=2))
    # 支节覆铜
    ax.add_patch(FancyBboxPatch((1.42, y_cu - 0.65), 0.31, 0.50, boxstyle="Square,pad=0",
                                facecolor=C_COPPER, edgecolor="#78350F", lw=0.8, alpha=0.9, zorder=2))
    # 端口焊盘
    ax.scatter([0.70, 2.45, 1.575], [y_cu, y_cu, y_cu - 0.65], s=25, color=['#EF4444', '#10B981', '#3B82F6'],
               edgecolors='white', lw=0.8, zorder=3)

    ax.text(1.575, 1.62, "宏观图论与物理微带双域编码\n(Macro Graph + Microstrip Encoding)",
            fontsize=6.8, color="#64748B", ha='center', va='center')

    # 阶段 1 -> 阶段 2 箭头
    arr1 = FancyArrowPatch((2.78, 2.92), (3.22, 2.92),
                           arrowstyle="-|>,head_width=3.5,head_length=5.5",
                           color=C_SLATE, lw=1.6, zorder=5)
    ax.add_patch(arr1)

    # =========================================================================
    # 阶段 2: Stage 1 极速小信号 S 参数硬门禁漏斗 (x: 3.3 ~ 6.1, y: 1.45 ~ 4.4)
    # =========================================================================
    p2_box = FancyBboxPatch((3.30, 1.45), 2.85, 2.95,
                            boxstyle="Round,pad=0.04,rounding_size=0.10",
                            facecolor="#FFFFFF", edgecolor="#E2E8F0", lw=1.0, zorder=1)
    ax.add_patch(p2_box)

    ax.text(4.725, 4.25, "Stage 1: 极速小信号硬门禁", fontsize=8.6, fontweight='bold', color=C_NAVY, ha='center', va='top')
    ax.text(4.725, 4.07, "Fast S-Parameter Gatekeeper (0.02s)", fontsize=7.2, color=C_SLATE, ha='center', va='top')

    # 内部微波响应坐标系
    gx0, gy0, gw, gh = 3.60, 2.30, 2.25, 1.45
    ax.add_patch(Rectangle((gx0, gy0), gw, gh, facecolor="#F8FAFC", edgecolor="#CBD5E1", lw=0.7, zorder=2))

    # 坐标线
    ax.plot([gx0, gx0 + gw], [gy0, gy0], color=C_NAVY, lw=0.8, zorder=3)
    ax.plot([gx0, gx0], [gy0, gy0 + gh], color=C_NAVY, lw=0.8, zorder=3)
    ax.text(gx0 + gw - 0.1, gy0 + 0.08, "$f$", fontsize=7.0, color=C_SLATE)
    ax.text(gx0 + 0.08, gy0 + gh - 0.15, "dB", fontsize=6.8, color=C_SLATE)

    # 门限虚线 S11 <= -6.5 dB
    y_th = gy0 + gh * 0.65
    ax.plot([gx0, gx0 + gw], [y_th, y_th], color=C_RED_GATE, lw=1.0, linestyle="--", zorder=3)
    ax.text(gx0 + gw - 0.05, y_th + 0.06, "$S_{11,\\mathrm{th}}=-6.5$ dB", fontsize=6.5, color=C_RED_GATE, ha='right')

    # 曲线
    fx = np.linspace(gx0 + 0.1, gx0 + gw - 0.1, 40)
    # 合格曲线 (深海蓝实线，深潜于阈值之下)
    s11_good = gy0 + 0.35 + 0.25 * np.cos((fx - gx0) * 5)
    ax.plot(fx, s11_good, color=C_BLUE_S11, lw=1.5, zorder=4, label="$S_{11}$ 合格")
    # 不合格曲线 (红灰色虚线，严重上翘)
    s11_bad = gy0 + 0.70 + 0.35 * np.sin((fx - gx0) * 3)
    ax.plot(fx, s11_bad, color="#94A3B8", lw=1.1, linestyle=":", zorder=4)

    # 通过与拦截标记
    ax.text(gx0 + gw*0.5, gy0 + 0.25, "PASS", fontsize=7.0, fontweight='bold', color=C_GREEN_OK, ha='center')

    # 下方：漏斗淘汰阻断卡片
    ax.add_patch(FancyBboxPatch((3.55, 1.60), 2.35, 0.52, boxstyle="Round,pad=0.03,rounding_size=0.06",
                                facecolor="#FEE2E2", edgecolor="#FCA5A5", lw=0.8, zorder=2))
    ax.text(4.725, 1.86, "REJECT (85% 阻抗病态个体)", fontsize=7.2, fontweight='bold', color="#DC2626", ha='center', va='center')
    ax.text(4.725, 1.70, "极速阻断截断耗时非线性大信号求解", fontsize=6.2, color="#991B1B", ha='center', va='center')

    # 阶段 2 -> 阶段 3 晋级大箭头 (翡翠绿高亮)
    arr2 = FancyArrowPatch((6.23, 2.92), (6.67, 2.92),
                           arrowstyle="-|>,head_width=3.8,head_length=6.0",
                           color=C_GREEN_OK, lw=2.0, zorder=5)
    ax.add_patch(arr2)
    ax.text(6.45, 3.12, "精英晋级", fontsize=6.8, fontweight='bold', color=C_GREEN_OK, ha='center')

    # =========================================================================
    # 阶段 3: Stage 2 原生大信号非线性 HB 仿真与波形解算 (x: 6.75 ~ 10.35, y: 1.45 ~ 4.4)
    # =========================================================================
    p3_box = FancyBboxPatch((6.75, 1.45), 3.60, 2.95,
                            boxstyle="Round,pad=0.04,rounding_size=0.10",
                            facecolor="#FFFFFF", edgecolor="#E2E8F0", lw=1.0, zorder=1)
    ax.add_patch(p3_box)

    ax.text(8.55, 4.25, "Stage 2: 原生大信号非线性谐波平衡 (HB) 仿真",
            fontsize=8.6, fontweight='bold', color=C_NAVY, ha='center', va='top')
    ax.text(8.55, 4.07, "Cree CGH40010F GaN HEMT Native Large-Signal HB",
            fontsize=7.2, color=C_SLATE, ha='center', va='top')

    # 左半部分：GaN 晶体管电路拓扑符号
    cx, cy = 7.35, 2.75
    # Gate
    ax.plot([cx - 0.45, cx - 0.15], [cy, cy], color=C_NAVY, lw=1.4, zorder=3)
    ax.text(cx - 0.50, cy, "RF In", fontsize=6.5, color=C_SLATE, ha='right', va='center')
    # Channel & Gate plate
    ax.plot([cx - 0.15, cx - 0.15], [cy - 0.40, cy + 0.40], color=C_NAVY, lw=1.8, zorder=3)
    ax.plot([cx, cx], [cy - 0.35, cy + 0.35], color=C_NAVY, lw=2.2, zorder=3)
    # Drain & Source
    ax.plot([cx, cx + 0.35], [cy + 0.25, cy + 0.25], color=C_NAVY, lw=1.4, zorder=3) # Drain
    ax.plot([cx, cx + 0.35], [cy - 0.25, cy - 0.25], color=C_NAVY, lw=1.4, zorder=3) # Source
    # Source 接地
    ax.plot([cx + 0.35, cx + 0.35], [cy - 0.25, cy - 0.45], color=C_NAVY, lw=1.1, zorder=3)
    ax.plot([cx + 0.25, cx + 0.45], [cy - 0.45, cy - 0.45], color=C_NAVY, lw=1.3, zorder=3)
    ax.plot([cx + 0.28, cx + 0.42], [cy - 0.50, cy - 0.50], color=C_NAVY, lw=1.0, zorder=3)
    ax.text(cx + 0.10, cy + 0.52, "GaN 10W", fontsize=6.8, fontweight='bold', color=C_NAVY, ha='center')

    # 漏极到输出波形
    ax.plot([cx + 0.35, 8.05], [cy + 0.25, cy + 0.25], color=C_NAVY, lw=1.2, zorder=3)

    # 右半部分：晶体管本征端面 Class-F 动态反相交叠波形
    wx0, wy0, ww, wh = 8.10, 1.60, 2.05, 2.15
    ax.add_patch(Rectangle((wx0, wy0), ww, wh, facecolor="#F8FAFC", edgecolor="#CBD5E1", lw=0.7, zorder=2))

    # 坐标系
    ax.plot([wx0, wx0 + ww], [wy0 + 0.25, wy0 + 0.25], color=C_NAVY, lw=0.8, zorder=3) # t 轴
    ax.plot([wx0 + 0.2, wx0 + 0.2], [wy0, wy0 + wh], color=C_NAVY, lw=0.8, zorder=3)   # V/I 轴
    ax.text(wx0 + ww - 0.1, wy0 + 0.32, "$\\omega t$", fontsize=6.8, color=C_SLATE)
    ax.text(wx0 + 0.05, wy0 + wh - 0.15, "$V, I$", fontsize=6.8, color=C_SLATE)

    # 动态波形计算 (Class-F: 电压方波化平顶，电流半波正弦)
    wt = np.linspace(0, 2*np.pi, 60)
    # 削顶正弦电压 Vds (暗深红)
    v_ds = wy0 + 0.25 + 0.65 * (np.sin(wt) + (1.0/3.0)*np.sin(3*wt))
    v_ds = np.clip(v_ds, wy0 + 0.26, wy0 + wh - 0.2)
    # 半波正弦电流 Ids (深海蓝)
    i_ds = wy0 + 0.25 + 0.85 * np.maximum(0, -np.sin(wt))
    
    t_plot = wx0 + 0.25 + (wt / (2*np.pi)) * (ww - 0.35)
    ax.plot(t_plot, v_ds, color=C_RED_GATE, lw=1.6, label="$V_{\\mathrm{ds}}(t)$", zorder=4)
    ax.plot(t_plot, i_ds, color=C_BLUE_S11, lw=1.6, label="$I_{\\mathrm{ds}}(t)$", zorder=4)

    # 波形文字微标
    ax.text(wx0 + ww*0.5, wy0 + wh - 0.22, "波形反相零交叠 (Class-F)",
            fontsize=6.8, fontweight='bold', color=C_NAVY, ha='center')
    ax.text(wx0 + 0.48, wy0 + 1.38, "$V_{\\mathrm{ds}}$ (电压)", fontsize=6.8, fontweight='bold', color=C_RED_GATE)
    ax.text(wx0 + 1.55, wy0 + 1.38, "$I_{\\mathrm{ds}}$ (电流)", fontsize=6.8, fontweight='bold', color=C_BLUE_S11)

    # 阶段 3 -> 阶段 4 箭头
    arr3 = FancyArrowPatch((10.45, 2.92), (10.85, 2.92),
                           arrowstyle="-|>,head_width=3.5,head_length=5.5",
                           color=C_SLATE, lw=1.6, zorder=5)
    ax.add_patch(arr3)

    # =========================================================================
    # 阶段 4: 多目标非支配帕累托选择与收敛 (x: 10.95 ~ 13.75, y: 1.45 ~ 4.4)
    # =========================================================================
    p4_box = FancyBboxPatch((10.95, 1.45), 2.80, 2.95,
                            boxstyle="Round,pad=0.04,rounding_size=0.10",
                            facecolor="#FFFFFF", edgecolor="#E2E8F0", lw=1.0, zorder=1)
    ax.add_patch(p4_box)

    ax.text(12.35, 4.25, "Deb $\\epsilon$-约束帕累托选择", fontsize=8.6, fontweight='bold', color=C_NAVY, ha='center', va='top')
    ax.text(12.35, 4.07, "Objective Pareto Front Selection", fontsize=7.2, color=C_SLATE, ha='center', va='top')

    # 帕累托前沿坐标系
    px0, py0, pw, ph = 11.25, 2.05, 2.20, 1.70
    ax.add_patch(Rectangle((px0, py0), pw, ph, facecolor="#F8FAFC", edgecolor="#CBD5E1", lw=0.7, zorder=2))

    ax.plot([px0, px0 + pw], [py0, py0], color=C_NAVY, lw=0.8, zorder=3)
    ax.plot([px0, px0], [py0, py0 + ph], color=C_NAVY, lw=0.8, zorder=3)
    ax.text(px0 + pw - 0.1, py0 - 0.18, "$P_{\\mathrm{out}}$", fontsize=7.0, color=C_SLATE, ha='right')
    ax.text(px0 - 0.08, py0 + ph - 0.10, "PAE", fontsize=7.0, color=C_SLATE, ha='right')

    # 随机种群散点 (支配解: 浅灰)
    np.random.seed(42)
    scat_p = px0 + 0.35 + np.random.rand(16) * 1.4
    scat_e = py0 + 0.25 + np.random.rand(16) * 1.0
    ax.scatter(scat_p, scat_e, s=16, color="#94A3B8", alpha=0.6, zorder=3)

    # 帕累托非支配前沿 (紫色折线 + 亮点)
    pf_p = np.linspace(px0 + 0.45, px0 + 1.95, 6)
    pf_e = py0 + 1.45 - 0.22 * (pf_p - px0)**1.5
    ax.plot(pf_p, pf_e, color=C_PARETO, lw=1.5, linestyle="--", zorder=4)
    ax.scatter(pf_p, pf_e, s=28, color=C_PARETO, edgecolors='white', lw=0.8, zorder=5)

    # 最优个体五角星
    ax.scatter([pf_p[3]], [pf_e[3]], s=85, color="#EAB308", edgecolors="#B45309", marker="*", lw=1.0, zorder=6)
    ax.text(pf_p[3] + 0.08, pf_e[3] + 0.06, "最优解", fontsize=6.8, fontweight='bold', color="#B45309")

    # 综合指标卡
    ax.add_patch(FancyBboxPatch((11.15, 1.55), 2.40, 0.42, boxstyle="Round,pad=0.03,rounding_size=0.06",
                                facecolor="#F0FDF4", edgecolor="#86EFAC", lw=0.8, zorder=2))
    ax.text(12.35, 1.76, "加权 PAE: 69.27% | Pout: 42.24 dBm",
            fontsize=6.8, fontweight='bold', color="#166534", ha='center', va='center')

    # =========================================================================
    # 底部核心创新：微波能量状态场 $\mathbf{\Psi}_{\mathrm{EM}}$ 闭环反哺总线 (y: 0.25 ~ 1.25)
    # =========================================================================
    # 从 Stage 2 (漏极波形/失配提取) 向左经由底部导流，贯通回左侧的演化变异引擎
    fb_start = (8.55, 1.45)
    fb_corner1 = (8.55, 0.85)
    fb_corner2 = (1.575, 0.85)
    fb_end = (1.575, 1.40)

    # 绘制深红色反哺导流管道 (带发光宽边缘与实体箭头)
    pipe_path = MPath([fb_start, fb_corner1, fb_corner2, fb_end],
                      [MPath.MOVETO, MPath.LINETO, MPath.LINETO, MPath.LINETO])
    pipe_patch = PathPatch(pipe_path, facecolor='none', edgecolor=C_RED_GATE, lw=2.2, linestyle='-', zorder=4)
    ax.add_patch(pipe_patch)

    # 箭头端头
    arr_fb = FancyArrowPatch((1.575, 1.05), (1.575, 1.42),
                             arrowstyle="-|>,head_width=4.0,head_length=6.0",
                             color=C_RED_GATE, lw=2.2, zorder=5)
    ax.add_patch(arr_fb)

    # 中央状态场数据总线载荷铭牌 (置于底部中央，高质感卡片，包裹两行文字)
    bus_card = FancyBboxPatch((3.10, 0.35), 7.40, 0.82,
                             boxstyle="Round,pad=0.04,rounding_size=0.08",
                             facecolor="#FFFFFF", edgecolor=C_RED_GATE, lw=1.2, zorder=6)
    ax.add_patch(bus_card)

    # 状态场数学定义与反哺导向说明
    ax.text(6.80, 0.88, "微波能量状态场非线性闭环反哺载荷 (State-Feedback Tensor: $\\mathbf{\\Psi}_{\\mathrm{EM}} = \\{ \\mathrm{VSWR}_k(f), P_{\\mathrm{leak}}(2f_0), \\bar{S}_{z,e} \\}$)",
            fontsize=7.6, fontweight='bold', color=C_RED_GATE, ha='center', va='center', zorder=7)
    ax.text(6.80, 0.58, "① 反射极大值节点 $k^* \\to$ 阶梯阻抗裂变  |  ② 谐波失配泄漏 $P_{\\mathrm{leak}} \\to$ Class-F 陷阱靶向萌生  |  ③ 坡印廷死区 $\\rho_e \\to$ 定向安全剪枝",
            fontsize=6.8, color=C_NAVY, ha='center', va='center', zorder=7)

    # 保存图片
    plt.savefig(output_png, format='png', dpi=300, bbox_inches='tight')
    if output_pdf:
        try:
            plt.savefig(output_pdf, format='pdf', bbox_inches='tight')
            print(f"[SUCCESS] PDF generated: {output_pdf}")
        except Exception as e:
            print(f"[INFO] PDF skip: {e}")
    plt.close()
    print(f"[SUCCESS] Option A image generated: {output_png}")

if __name__ == '__main__':
    out_png = r"d:\study\research\project\HFSS\Growable_Irregular_Network\scratch\test_fig03_option_a.png"
    draw_fig03_option_a(out_png)
