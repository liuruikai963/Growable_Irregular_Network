# -*- coding: utf-8 -*-
"""
================================================================================
Figure 3 Generator: Dual-Fidelity Big-Signal Closed-Loop Evaluation Pipeline
【图 3：双保真度大信号闭环评估体系图】（极简抽象 · 纯微波工程图符 · 顶刊高级感版）
================================================================================
"""

from pathlib import Path
import matplotlib.pyplot as plt
import matplotlib.patches as patches
from matplotlib.patches import FancyArrowPatch
import numpy as np

# 统一 IEEE 出版字体配置
plt.rcParams['font.sans-serif'] = ['DejaVu Sans', 'Arial', 'Microsoft YaHei']
plt.rcParams['mathtext.fontset'] = 'cm'
plt.rcParams['axes.unicode_minus'] = False

def draw_fig03():
    out_dir = Path(r"d:\study\research\project\HFSS\Growable_Irregular_Network\tools\figure_sources\methodology\Fig03_Dual_Energy_Evaluation")
    out_dir.mkdir(parents=True, exist_ok=True)
    png_path = out_dir / "Fig03_Dual_Energy_Evaluation.png"
    pdf_path = out_dir / "Fig03_Dual_Energy_Evaluation.pdf"

    # 优雅扁平宽幅比例 (13.5 x 4.8 英寸, 300 DPI)
    fig, ax = plt.subplots(figsize=(13.5, 4.8), dpi=300)
    fig.subplots_adjust(left=0.015, right=0.985, top=0.95, bottom=0.05)
    ax.set_xlim(0, 13.5)
    ax.set_ylim(0, 4.8)
    ax.axis('off')

    # 学术配色
    c_navy = "#0F172A"       # 标题深蓝黑
    c_slate = "#475569"      # 辅助灰
    c_blue = "#0284C7"       # 科技蓝
    c_green = "#16A34A"      # 达标绿
    c_red = "#DC2626"        # 淘汰红
    c_amber = "#D97706"      # 铜皮琥珀
    c_purple = "#7C3AED"     # 反馈紫
    c_frame = "#CBD5E1"      # 外框边线

    # 1. 整体极简白底大框 (单框，圆角细线，完全容纳内部所有元素)
    main_frame = patches.FancyBboxPatch((0.2, 0.15), 13.1, 4.5,
                                        boxstyle="round,pad=0.08,rounding_size=0.18",
                                        facecolor="#FAFAFA", edgecolor=c_frame, linewidth=1.2, zorder=0)
    ax.add_patch(main_frame)

    # 顶部精炼标题
    ax.text(6.75, 4.38, "Dual-Fidelity Closed-Loop Evaluation Pipeline",
            fontsize=13.0, fontweight='bold', color=c_navy, ha='center', va='center')

    # ==========================================================================
    # 模块 1: 候选网络 (Candidate Network G_i) (x: 0.5 ~ 2.3)
    # ==========================================================================
    # 使用工整高质感微带结
    poly_pts = [
        (0.7, 2.0), (1.1, 2.0), (1.1, 2.9), (1.4, 2.9), (1.4, 2.3),
        (1.9, 2.3), (1.9, 1.9), (1.3, 1.9), (1.2, 1.4), (1.0, 1.4),
        (1.0, 1.8), (0.7, 1.8)
    ]
    poly_topo = patches.Polygon(poly_pts, closed=True,
                                facecolor="#FDE68A", edgecolor=c_amber, lw=1.5, zorder=3)
    ax.add_patch(poly_topo)

    # 端口标记 (P1: 漏极输入, P2: 射频输出, P3: VDD 偏置)
    ax.scatter([0.7, 1.9, 1.25], [1.9, 2.1, 2.9], s=40, color=[c_amber, c_green, c_blue],
               edgecolors="white", lw=1.2, zorder=4)
    ax.text(0.55, 1.9, "$P_1$", fontsize=8.5, fontweight='bold', color=c_navy, ha='center', va='center')
    ax.text(2.05, 2.1, "$P_2$", fontsize=8.5, fontweight='bold', color=c_navy, ha='center', va='center')
    ax.text(1.25, 3.1, "$P_3$", fontsize=8.5, fontweight='bold', color=c_navy, ha='center', va='center')

    ax.text(1.3, 3.55, "Candidate Network $\\mathcal{G}_i$",
            fontsize=9.0, fontweight='bold', color=c_navy, ha='center', va='center')

    # 前向箭头 1 -> 2
    arr1 = FancyArrowPatch((2.2, 2.1), (2.95, 2.1),
                           arrowstyle="-|>,head_width=3,head_length=5",
                           color=c_slate, lw=1.6, zorder=3)
    ax.add_patch(arr1)

    # ==========================================================================
    # 模块 2: 小信号门限筛选 (S-Parameters Gate) (x: 3.1 ~ 5.8)
    # ==========================================================================
    # 内嵌微型坐标轴 (白底、细黑轴)
    ax_s_bg = patches.Rectangle((3.1, 1.05), 2.7, 2.4, facecolor="white",
                                edgecolor="#E2E8F0", lw=1.0, zorder=2)
    ax.add_patch(ax_s_bg)

    # 坐标轴线
    ax.plot([3.4, 5.6], [1.4, 1.4], color=c_slate, lw=1.0, zorder=3) # X轴
    ax.plot([3.4, 3.4], [1.4, 3.2], color=c_slate, lw=1.0, zorder=3) # Y轴

    # 轴刻度标签
    ax.text(3.4, 1.2, "$f_{\\min}$", fontsize=8.0, color=c_slate, ha='center')
    ax.text(5.6, 1.2, "$f_{\\max}$", fontsize=8.0, color=c_slate, ha='center')
    ax.text(4.5, 1.2, "Frequency", fontsize=7.5, color=c_slate, ha='center')
    ax.text(3.2, 3.15, "|S|", fontsize=7.5, color=c_slate, ha='center')

    # 门限虚线 (Threshold S_th)
    ax.plot([3.4, 5.6], [2.3, 2.3], color=c_red, lw=1.2, linestyle="--", zorder=3)
    ax.text(5.65, 2.3, "$S_{\\mathrm{th}}$", fontsize=8.0, fontweight='bold', color=c_red, va='center')

    # 合格 S11 曲线 (深绿实线，深入 S_th 以下)
    freq_x = np.linspace(3.4, 5.6, 30)
    s11_pass = 1.85 - 0.28 * np.sin((freq_x - 3.4) * 3)
    ax.plot(freq_x, s11_pass, color=c_green, lw=1.8, zorder=4)

    # 不合格 S11 曲线 (灰色虚线，超出门限)
    s11_fail = 2.5 + 0.25 * np.cos((freq_x[:18] - 3.4) * 4)
    ax.plot(freq_x[:18], s11_fail, color="#94A3B8", lw=1.2, linestyle=":", zorder=4)

    # 红色截断标记与绿色通过标记
    ax.text(4.7, 2.8, r"$\times$", fontsize=13, fontweight='bold', color=c_red, ha='center', va='center')
    ax.text(4.5, 1.8, r"$\checkmark$", fontsize=12, fontweight='bold', color=c_green, ha='center', va='center')

    ax.text(4.45, 3.65, "Fast S-Parameter Gate",
            fontsize=9.5, fontweight='bold', color=c_navy, ha='center', va='center')

    # 前向晋级箭头 2 -> 3
    arr2 = FancyArrowPatch((5.9, 1.85), (6.55, 1.85),
                           arrowstyle="-|>,head_width=3,head_length=5",
                           color=c_green, lw=1.8, zorder=3)
    ax.add_patch(arr2)

    # ==========================================================================
    # 模块 3: 大信号非线性谐波平衡 (Harmonic Balance Engine) (x: 6.7 ~ 10.2)
    # ==========================================================================
    # 晶体管电路符号 (GaN HEMT)
    tx, ty = 7.1, 2.2
    # Gate 输入信号
    ax.plot([tx-0.4, tx], [ty-0.2, ty-0.2], color=c_navy, lw=1.5, zorder=3) # Gate
    ax.text(tx-0.45, ty-0.2, "RF In", fontsize=7.0, color=c_slate, ha='right', va='center')
    ax.plot([tx, tx], [ty-0.4, ty+0.4], color=c_navy, lw=2.0, zorder=3)     # Channel
    ax.plot([tx+0.18, tx+0.18], [ty-0.35, ty+0.35], color=c_navy, lw=2.0, zorder=3)
    ax.plot([tx+0.18, tx+0.45], [ty+0.25, ty+0.25], color=c_navy, lw=1.5, zorder=3) # Drain
    ax.plot([tx+0.18, tx+0.45], [ty-0.25, ty-0.25], color=c_navy, lw=1.5, zorder=3) # Source
    # 接地符
    ax.plot([tx+0.45, tx+0.45], [ty-0.25, ty-0.45], color=c_navy, lw=1.2, zorder=3)
    ax.plot([tx+0.35, tx+0.55], [ty-0.45, ty-0.45], color=c_navy, lw=1.5, zorder=3)
    ax.plot([tx+0.39, tx+0.51], [ty-0.50, ty-0.50], color=c_navy, lw=1.2, zorder=3)
    ax.text(tx+0.1, ty+0.58, "GaN HEMT", fontsize=8.0, fontweight='bold', color=c_slate, ha='center')

    # 漏极连至微型波形图
    ax.plot([tx+0.45, 7.8], [ty+0.25, ty+0.25], color=c_navy, lw=1.2, zorder=3)

    # 微型波形图背景
    ax_wave_bg = patches.Rectangle((7.8, 1.05), 2.5, 2.4, facecolor="white",
                                   edgecolor="#E2E8F0", lw=1.0, zorder=2)
    ax.add_patch(ax_wave_bg)

    # 坐标轴
    ax.plot([8.0, 10.1], [1.3, 1.3], color=c_slate, lw=1.0, zorder=3) # t
    ax.plot([8.0, 8.0], [1.3, 3.2], color=c_slate, lw=1.0, zorder=3)  # V, I
    ax.text(10.0, 1.15, "t", fontsize=7.5, color=c_slate)
    ax.text(7.85, 3.15, "V, I", fontsize=7.5, color=c_slate)

    # 绘制 Class-F 动态反相波形
    t_pts = np.linspace(0, 2*np.pi, 40)
    v_wave = 2.2 + 0.55 * np.sin(t_pts) + 0.16 * np.sin(3*t_pts) # 电压平顶
    i_wave = 1.9 - 0.48 * np.maximum(0, np.sin(t_pts))           # 电流半波
    ax.plot(8.0 + t_pts/(2*np.pi)*1.95, v_wave, color=c_red, lw=1.8, label="$V_{ds}$", zorder=4)
    ax.plot(8.0 + t_pts/(2*np.pi)*1.95, i_wave, color=c_blue, lw=1.8, label="$I_{ds}$", zorder=4)

    # 波形文字微标
    ax.text(9.1, 2.9, "$V_{ds}(t)$", fontsize=7.5, fontweight='bold', color=c_red)
    ax.text(9.1, 1.5, "$I_{ds}(t)$", fontsize=7.5, fontweight='bold', color=c_blue)

    ax.text(8.8, 3.65, "Nonlinear HB Simulation",
            fontsize=9.5, fontweight='bold', color=c_navy, ha='center', va='center')

    # 前向箭头 3 -> 4
    arr3 = FancyArrowPatch((10.4, 2.1), (11.1, 2.1),
                           arrowstyle="-|>,head_width=3,head_length=5",
                           color=c_slate, lw=1.6, zorder=3)
    ax.add_patch(arr3)

    # ==========================================================================
    # 模块 4: 输出指标与反馈 (Outputs & Feedback) (x: 11.2 ~ 13.0)
    # ==========================================================================
    gauge_bg = patches.FancyBboxPatch((11.2, 1.3), 1.8, 1.8,
                                      boxstyle="round,pad=0.1,rounding_size=0.15",
                                      facecolor="#ECFDF5", edgecolor=c_green, lw=1.4, zorder=2)
    ax.add_patch(gauge_bg)

    ax.text(12.1, 2.55, r"$\mathbf{PAE}$", fontsize=10.5, fontweight='bold', color=c_green, ha='center')
    ax.text(12.1, 2.15, r"$\mathbf{P_{\mathrm{out}}}$", fontsize=10.5, fontweight='bold', color=c_navy, ha='center')
    ax.text(12.1, 1.75, r"$\mathbf{Gain}$", fontsize=10.0, fontweight='bold', color=c_slate, ha='center')

    ax.text(12.1, 3.40, "Target Outputs",
            fontsize=9.5, fontweight='bold', color=c_navy, ha='center', va='center')

    # 核心闭环反馈弧线：走底部大圆弧反哺，向下弯曲，绝不穿过中间图形
    fb_arrow = FancyArrowPatch((12.1, 1.1), (1.3, 1.1),
                               connectionstyle="arc3,rad=-0.18",
                               arrowstyle="-|>,head_width=3.5,head_length=6",
                               color=c_purple, lw=1.8, linestyle="--", zorder=5)
    ax.add_patch(fb_arrow)
    ax.text(6.75, 0.45, "Waveform Feedback & Evolution Loop",
            fontsize=8.5, fontweight='bold', color=c_purple, ha='center', va='center',
            bbox=dict(boxstyle="round,pad=0.15", fc="white", ec=c_purple, lw=0.8, alpha=0.95), zorder=6)

    # 保存高精度图片与矢量 PDF
    plt.savefig(png_path, format='png', dpi=300, bbox_inches='tight')
    try:
        plt.savefig(pdf_path, format='pdf', bbox_inches='tight')
        print(f"[SUCCESS] PDF 矢量图生成成功: {pdf_path}")
    except PermissionError:
        print(f"[INFO] PDF 文件被占用，已生成 PNG: {png_path}")
    plt.close()
    print(f"[SUCCESS] 图 3 极简抽象版生成完成: {png_path}")

if __name__ == '__main__':
    draw_fig03()

