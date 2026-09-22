# -*- coding: utf-8 -*-
"""
Figure 1 Generator: Architecture & Methodology Framework Pipeline
功放输出匹配网络宏微协同演化自动化综合方法论框架 (极简纯概括标题版)
IEEE Transactions on Microwave Theory and Techniques Publication-Ready Framework Diagram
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
from matplotlib.patches import FancyBboxPatch, Circle, Rectangle

# 字体配置
plt.rcParams['font.sans-serif'] = ['Microsoft YaHei', 'SimHei', 'Arial', 'DejaVu Sans']
plt.rcParams['mathtext.fontset'] = 'cm'
plt.rcParams['axes.unicode_minus'] = False

# 顶刊核心色谱体系 (纯正沉稳黑白灰暗色系，对标 IEEE T-MTT 顶刊)
C_BG = '#FFFFFF'
C_OUTER_FRAME = '#CBD5E1'
C_TITLE = '#0F172A'
C_SUBTITLE = '#475569'

# 核心架构色系 (纯正黑白灰暗色系)
C_DARK_MAIN   = '#1E293B'     # 主架构深板岩黑 (Phase 2, 3, 4, 5)
C_SLATE_INPUT = '#334155'     # 输入阶段稳重深灰 (Phase 1)
C_DARK_FINAL  = '#0F172A'     # 最终交付冷黑实体 (最终交付)
C_TEXT_MAIN   = '#0F172A'     # 正文纯黑
C_TEXT_MUTED  = '#475569'     # 说明灰色
C_CRIMSON     = '#BE123C'     # 典雅暗深红 (唯一核心创新闭环反哺流)
C_ACCENT_DARK = '#1E293B'     # 状态场深色公式


OUT_DIR = Path(r"d:\study\research\project\HFSS\Growable_Irregular_Network\figures\methodology\Fig04_Framework_Pipeline")
OUT_DIR.mkdir(parents=True, exist_ok=True)
PAPER_FIG_DIR = Path(r"d:\study\research\project\HFSS\Growable_Irregular_Network\paper_draft\figures")
PAPER_FIG_ZH_DIR = Path(r"d:\study\research\project\HFSS\Growable_Irregular_Network\paper_draft\zh\figures")


def draw_fig01_pipeline():
    # 画布尺寸: 17.8 x 6.8 英寸, 300 DPI
    fig, ax = plt.subplots(figsize=(17.8, 6.8), dpi=300)
    fig.patch.set_facecolor(C_BG)
    ax.set_xlim(0, 17.8)
    ax.set_ylim(0, 6.8)
    ax.axis('off')

    # 外围总框 (浅灰圆角卡片)
    ax.add_patch(FancyBboxPatch((0.15, 0.15), 17.5, 6.5,
                                boxstyle='Round,pad=0.06,rounding_size=0.15',
                                facecolor='#FFFFFF', edgecolor=C_OUTER_FRAME, lw=1.2))

    # 顶部专业主标题
    ax.text(8.9, 6.42, "功放输出匹配网络宏微协同演化自动化综合方法论框架",
            fontsize=13.5, fontweight='bold', color=C_TITLE, ha='center', va='top')
    ax.text(8.9, 6.08, "Macro-Micro Co-Evolutionary Synthesis Framework for RF/Microwave Power Amplifier Output Networks",
            fontsize=8.5, color=C_SUBTITLE, ha='center', va='top')

    # =========================================================================
    # 通用辅助函数: 绘制极简专业概括胶囊卡片 (仅含中英文核心标题)
    # =========================================================================
    def draw_capsule(x_c, y_c, w, h, title_cn, title_en, header_color=C_DARK_MAIN):
        x_left = x_c - w / 2
        y_bottom = y_c - h / 2
        
        # 卡片底框白底
        box = FancyBboxPatch((x_left, y_bottom), w, h,
                             boxstyle='Round,pad=0.04,rounding_size=0.12',
                             facecolor='#FFFFFF', edgecolor=header_color, lw=1.4, zorder=5)
        ax.add_patch(box)

        # 顶部标题栏背景
        h_bar = 0.54 * h
        ax.add_patch(FancyBboxPatch((x_left, y_c + h/2 - h_bar), w, h_bar,
                                    boxstyle='Round,pad=0.04,rounding_size=0.12',
                                    facecolor=header_color, edgecolor='none', zorder=6))
        ax.add_patch(Rectangle((x_left, y_c + h/2 - h_bar), w, 0.12,
                               facecolor=header_color, edgecolor='none', zorder=6))

        # 中文概括标题 (粗体清晰)
        ax.text(x_c, y_c + h/2 - h_bar/2 + 0.02, title_cn,
                fontsize=8.5, fontweight='bold', color='#FFFFFF', ha='center', va='center', zorder=7)

        # 英文说明副标题 (卡片下半部分)
        ax.text(x_c, y_c - h_bar/2 + 0.05, title_en,
                fontsize=7.0, fontstyle='italic', color=C_TEXT_MAIN, ha='center', va='center', zorder=7)

    # 统一主水平中线高度
    Y_MID = 3.20

    # =========================================================================
    # 1. 左侧输入阶段: Phase 1: 物理规范输入与刚性拓扑护栏
    # =========================================================================
    x1, y1, w1, h1 = 1.60, Y_MID, 2.15, 1.30
    draw_capsule(x1, y1, w1, h1,
                 "Phase 1: 物理规范与护栏",
                 "Physical Specs & Rigid Guardrails",
                 header_color=C_SLATE_INPUT)

    # =========================================================================
    # 2. 中间演化引擎闭环 (代际演化循环 g = 1 ... G_max)
    # =========================================================================
    cx, cy = 7.30, Y_MID
    r_hub = 1.05

    # 极浅灰环形流道轨道
    orbit_a, orbit_b = 2.45, 1.65
    orbit = patches.Arc((cx, cy), 2*orbit_a, 2*orbit_b, angle=0, theta1=0, theta2=360,
                        color='#F1F5F9', lw=24, zorder=2)
    ax.add_patch(orbit)

    # 中央微波能量状态场中枢 (Center Hub)
    hub_circle = Circle((cx, cy), r_hub, facecolor='#F8FAFC', edgecolor='#64748B', lw=1.4, zorder=3)
    ax.add_patch(hub_circle)
    ax.text(cx, cy + 0.46, "微波能量状态场中枢",
            fontsize=9.0, fontweight='bold', color=C_DARK_MAIN, ha='center', va='center', zorder=5)
    ax.text(cx, cy + 0.16, r"$\mathbf{\Psi}_{\mathrm{EM}} = \{ \mathrm{VSWR}, P_{\mathrm{leak}}, \rho_e \}$",
            fontsize=8.5, fontweight='bold', color=C_DARK_MAIN, ha='center', va='center', zorder=5)
    ax.text(cx, cy - 0.18, "代际全局演化闭环",
            fontsize=8.5, fontweight='bold', color=C_CRIMSON, ha='center', va='center', zorder=5)
    ax.text(cx, cy - 0.48, r"Generation: $g = 1 \dots G_{\max}$",
            fontsize=7.8, color=C_TEXT_MUTED, ha='center', va='center', zorder=5)

    # 环内节点 1: Phase 2 (左侧节点): 拓扑骨架自适应定向生长与剪枝
    x2, y2, w2, h2 = 4.80, Y_MID, 2.15, 1.30
    draw_capsule(x2, y2, w2, h2,
                 "Phase 2: 骨架定向生长与剪枝",
                 "Directed Growth & Pruning",
                 header_color=C_DARK_MAIN)

    # 环内节点 2: Phase 3 (顶部节点): 拉马克极速物理微调
    x3, y3, w3, h3 = 7.30, 5.15, 2.35, 1.30
    draw_capsule(x3, y3, w3, h3,
                 "Phase 3: 拉马克极速微调",
                 "Lamarckian Resonance Tuning",
                 header_color=C_DARK_MAIN)

    # 环内节点 3: Phase 4 (右侧节点): 双保真度真值评估与状态场反哺
    x4, y4, w4, h4 = 9.80, Y_MID, 2.15, 1.30
    draw_capsule(x4, y4, w4, h4,
                 "Phase 4: 双保真评估与反哺",
                 "Dual-Fidelity S+HB Feedback",
                 header_color=C_DARK_MAIN)

    # -------------------------------------------------------------------------
    # 绘制环内流向箭头 (顺时针主前向流 + 暗红虚线反哺流)
    # -------------------------------------------------------------------------
    # 箭头 1: Phase 2 -> Phase 3 (顺时针弧线指向 Phase 3 左端)
    ax.annotate('', xy=(x3 - w3/2 - 0.08, y3 - 0.12),
                xytext=(x2 + 0.15, y2 + h2/2 + 0.08),
                arrowprops=dict(arrowstyle='->', lw=2.4, color=C_DARK_MAIN,
                                connectionstyle="arc3,rad=-0.28",
                                mutation_scale=16), zorder=8)
    ax.text(5.35, 5.10, "骨架变异\nMutate", fontsize=7.2, fontweight='bold', color=C_DARK_MAIN,
            ha='center', va='center', zorder=9)

    # 箭头 2: Phase 3 -> Phase 4 (顺时针弧线指向 Phase 4 顶部)
    ax.annotate('', xy=(x4 - 0.15, y4 + h4/2 + 0.08),
                xytext=(x3 + w3/2 + 0.08, y3 - 0.12),
                arrowprops=dict(arrowstyle='->', lw=2.4, color=C_DARK_MAIN,
                                connectionstyle="arc3,rad=-0.28",
                                mutation_scale=16), zorder=8)
    ax.text(9.25, 5.10, "共振微调\nTuned", fontsize=7.2, fontweight='bold', color=C_DARK_MAIN,
            ha='center', va='center', zorder=9)

    # 核心闭环反哺流弧线 (从 Phase 4 底部向下绕过 Hub 指回 Phase 2 底部)
    ax.annotate('', xy=(x2 + 0.25, y2 - h2/2 - 0.08),
                xytext=(x4 - 0.25, y4 - h4/2 - 0.08),
                arrowprops=dict(arrowstyle='->', lw=2.5, color=C_CRIMSON, ls='--',
                                connectionstyle="arc3,rad=-0.44",
                                mutation_scale=17), zorder=8)

    # 反哺流标牌
    ax.text(cx, 1.25, "[闭环反哺] 状态场实时更新驱动拓扑自适应演化",
            fontsize=7.8, fontweight='bold', color=C_CRIMSON, ha='center', va='center',
            bbox=dict(boxstyle="round,pad=0.25", fc='#FEF2F2', ec=C_CRIMSON, lw=0.9), zorder=9)

    # -------------------------------------------------------------------------
    # 输入衔接箭头: Phase 1 -> Phase 2
    # -------------------------------------------------------------------------
    ax.annotate('', xy=(x2 - w2/2 - 0.06, Y_MID),
                xytext=(x1 + w1/2 + 0.06, Y_MID),
                arrowprops=dict(arrowstyle='->', lw=2.2, color=C_SLATE_INPUT,
                                mutation_scale=15), zorder=8)
    ax.text((x1 + w1/2 + x2 - w2/2)/2, Y_MID + 0.28, "初始规范\nSpecs Input",
            fontsize=7.2, color=C_SLATE_INPUT, ha='center', va='bottom', zorder=9)

    # -------------------------------------------------------------------------
    # 3. 右侧后处理阶段 1: Phase 5: CSTL 宏微轮廓平滑与紧凑折叠 (优化 CSTL)
    # -------------------------------------------------------------------------
    x5, y5, w5, h5 = 12.85, Y_MID, 2.15, 1.30
    draw_capsule(x5, y5, w5, h5,
                 "Phase 5: CSTL 连续平滑优化",
                 "CSTL Smoothing & 2D Folding",
                 header_color=C_DARK_MAIN)

    # 演化出环箭头: Phase 4 -> Phase 5
    ax.annotate('', xy=(x5 - w5/2 - 0.06, Y_MID),
                xytext=(x4 + w4/2 + 0.06, Y_MID),
                arrowprops=dict(arrowstyle='->', lw=2.2, color=C_DARK_MAIN,
                                mutation_scale=15), zorder=8)
    ax.text((x4 + w4/2 + x5 - w5/2)/2, Y_MID + 0.28, "收敛出环\nConverged",
            fontsize=7.2, fontweight='bold', color=C_DARK_MAIN, ha='center', va='bottom', zorder=9)
    ax.text((x4 + w4/2 + x5 - w5/2)/2, Y_MID - 0.25, r"$g = G_{\max}$ / Pareto",
            fontsize=6.8, color=C_TEXT_MUTED, ha='center', va='top', zorder=9)

    # -------------------------------------------------------------------------
    # 4. 右侧后处理阶段 2: 最终交付: 最优三端口微带物理版图 (导出结果图)
    # -------------------------------------------------------------------------
    x6, y6, w6, h6 = 15.85, Y_MID, 2.15, 1.30
    draw_capsule(x6, y6, w6, h6,
                 "最终交付: 最优版图导出",
                 "Optimal 3-Port Layout Export",
                 header_color=C_DARK_FINAL)

    # 版图导出箭头: Phase 5 -> 最终交付
    ax.annotate('', xy=(x6 - w6/2 - 0.06, Y_MID),
                xytext=(x5 + w5/2 + 0.06, Y_MID),
                arrowprops=dict(arrowstyle='->', lw=2.2, color=C_DARK_FINAL,
                                mutation_scale=15), zorder=8)
    ax.text((x5 + w5/2 + x6 - w6/2)/2, Y_MID + 0.28, "版图导出\nFabricate",
            fontsize=7.2, fontweight='bold', color=C_DARK_FINAL, ha='center', va='bottom', zorder=9)

    # -------------------------------------------------------------------------
    # 底部说明横幅 (极简专业)
    # -------------------------------------------------------------------------
    ax.text(8.9, 0.45,
            "全流程机理: 规范输入与刚性护栏 → 演化引擎闭环 (骨架生长剪枝 → 拉马克物理微调 → 双保真仿真真值评估，状态场实时反哺) → CSTL 轮廓平滑与折叠 → 最优三端口版图交付",
            fontsize=7.6, color=C_TEXT_MUTED, ha='center', va='center')

    # 保存与同步
    png_path = OUT_DIR / "Fig04_Framework_Pipeline.png"
    pdf_path = OUT_DIR / "Fig04_Framework_Pipeline.pdf"
    plt.savefig(png_path, dpi=300, bbox_inches='tight', facecolor=C_BG)
    plt.savefig(pdf_path, dpi=300, bbox_inches='tight', facecolor=C_BG)
    plt.close(fig)

    print(f"[OK] 生成极简概括标题流程图: {png_path}")

    # 同步至论文目录
    shutil.copyfile(png_path, PAPER_FIG_DIR / "Fig04_Framework_Pipeline.png")
    shutil.copyfile(pdf_path, PAPER_FIG_DIR / "Fig04_Framework_Pipeline.pdf")
    shutil.copyfile(png_path, PAPER_FIG_ZH_DIR / "Fig04_Framework_Pipeline.png")
    shutil.copyfile(pdf_path, PAPER_FIG_ZH_DIR / "Fig04_Framework_Pipeline.pdf")
    print(f"[OK] 同步至论文目录: Fig04_Framework_Pipeline.png/pdf")


if __name__ == "__main__":
    draw_fig01_pipeline()
