# -*- coding: utf-8 -*-
"""
Figure 3: Dual-Fidelity Cascade Evaluation & Nonlinear Energy-State Feedback Pipeline
Pixel-level aligned with Chen et al. (IEEE T-MTT 2026) pure engineering block framework.
Author: 柳锐凯 (Ruikai Liu)
Language: 精炼中文
"""

import sys
from pathlib import Path
import numpy as np
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
import matplotlib.patches as patches
from matplotlib.patches import FancyBboxPatch, FancyArrowPatch, Rectangle

# 字体配置 (严格中文 + 罗马数字)
plt.rcParams['font.sans-serif'] = ['Microsoft YaHei', 'Arial', 'SimHei', 'DejaVu Sans']
plt.rcParams['mathtext.fontset'] = 'cm'
plt.rcParams['axes.unicode_minus'] = False

def draw_fig03_chen_style(output_png, output_pdf=None):
    # 画布尺寸: 13.6 x 5.8 英寸, 300 DPI
    fig, ax = plt.subplots(figsize=(13.6, 5.8), dpi=300)
    fig.patch.set_facecolor('#FFFFFF')
    ax.set_xlim(0, 13.6)
    ax.set_ylim(0, 5.8)
    ax.axis('off')

    # Chen 顶刊纯正工程配色谱系
    C_FRAME_BG   = '#FFFFFF'
    C_CARD_HEAD  = '#0F172A'    # 叠层卡片标题黑
    C_BLACK_BOX  = '#0F172A'    # 黑色参数子块
    C_LINE_DARK  = '#1E293B'    # 主流线黑
    C_LINE_GRAY  = '#64748B'    # 辅助流线灰
    C_BORDER     = '#334155'    # 边框深灰
    
    # 核心功能块低饱和学术背景
    C_BG_GATE    = '#F8FAFC'    # 门禁冷灰白
    C_BG_HB      = '#EFF6FF'    # HB 仿真浅天蓝 (对标 Chen 网表框)
    C_BG_DEB     = '#FEF3C7'    # 客观评价淡暖黄 (对标 Chen 目标评价框)
    C_BG_REJECT  = '#FEE2E2'    # 门禁拦截淡红
    C_CRIMSON    = '#BE123C'    # 状态场反哺典雅暗深红

    # =========================================================================
    # 1. 左侧：个体染色体与拓扑叠层卡片 (对标 Chen 图 6 Individual/Population 叠层)
    # =========================================================================
    # 绘制 3 层卡片叠放阴影效果 (表示种群多层个体)
    card_w, card_h = 3.2, 4.3
    base_x, base_y = 0.6, 1.1

    # 底层卡片 2
    ax.add_patch(Rectangle((base_x - 0.20, base_y + 0.20), card_w, card_h,
                           facecolor='#F1F5F9', edgecolor='#94A3B8', lw=1.0, zorder=1))
    # 底层卡片 1
    ax.add_patch(Rectangle((base_x - 0.10, base_y + 0.10), card_w, card_h,
                           facecolor='#F8FAFC', edgecolor='#64748B', lw=1.1, zorder=2))
    # 顶层正面卡片
    ax.add_patch(Rectangle((base_x, base_y), card_w, card_h,
                           facecolor='#FFFFFF', edgecolor='#0F172A', lw=1.5, zorder=3))

    # 卡片顶部大标题
    ax.text(base_x + card_w/2, base_y + card_h - 0.30, "候选个体染色体编码",
            fontsize=11.0, fontweight='bold', color=C_CARD_HEAD, ha='center', va='center', zorder=4)
    ax.text(base_x + card_w/2, base_y + card_h - 0.52, "(Individual Genotype $\\mathcal{G}_i$)",
            fontsize=8.0, color='#475569', ha='center', va='center', zorder=4)

    # 内部三大纯黑块 (对标 Chen 的三块黑底白字架构)
    box_w, box_h = 2.8, 0.85
    bx = base_x + (card_w - box_w)/2

    # 子块 1: 连续物理尺寸向量 (上)
    by1 = base_y + 2.65
    ax.add_patch(Rectangle((bx, by1), box_w, box_h, facecolor=C_BLACK_BOX, edgecolor='none', zorder=4))
    ax.text(bx + box_w/2, by1 + box_h/2 + 0.12, "微带连续几何尺寸向量",
            fontsize=9.0, fontweight='bold', color='#FFFFFF', ha='center', va='center', zorder=5)
    ax.text(bx + box_w/2, by1 + box_h/2 - 0.14, "$\\mathbf{X} = [W_1, L_1, \\dots, W_m, L_m]^T$",
            fontsize=8.0, color='#94A3B8', ha='center', va='center', zorder=5)

    # 子块 2: 三端口拓扑二部图矩阵 (中)
    by2 = base_y + 1.60
    ax.add_patch(Rectangle((bx, by2), box_w, box_h, facecolor=C_BLACK_BOX, edgecolor='none', zorder=4))
    ax.text(bx + box_w/2, by2 + box_h/2 + 0.12, "三端口拓扑二部图矩阵",
            fontsize=9.0, fontweight='bold', color='#FFFFFF', ha='center', va='center', zorder=5)
    ax.text(bx + box_w/2, by2 + box_h/2 - 0.14, "$\\mathcal{G} = (\\mathcal{V}, \\mathcal{E}), \\; \\mathcal{P}_{\\mathrm{ext}} = \\{P_1, P_2, P_3\\}$",
            fontsize=7.8, color='#94A3B8', ha='center', va='center', zorder=5)

    # 子块 3: 拓扑状态与幼苗年龄 (下)
    by3 = base_y + 0.55
    ax.add_patch(Rectangle((bx, by3), box_w, box_h, facecolor=C_BLACK_BOX, edgecolor='none', zorder=4))
    ax.text(bx + box_w/2, by3 + box_h/2 + 0.12, "拓扑生长谱系与支节寿命",
            fontsize=9.0, fontweight='bold', color='#FFFFFF', ha='center', va='center', zorder=5)
    ax.text(bx + box_w/2, by3 + box_h/2 - 0.14, "$\\mathrm{Age}(e), \\; \\tau_{\\mathrm{protect}}, \\; e \\in \\mathcal{E}_{\\mathrm{DC/Trap}}$",
            fontsize=8.0, color='#94A3B8', ha='center', va='center', zorder=5)

    # 左侧底部标签
    ax.text(base_x + card_w/2 - 0.1, base_y - 0.28, "待评估功放网络种群 (规模 N = 20)",
            fontsize=8.5, fontweight='bold', color='#334155', ha='center', va='center')

    # =========================================================================
    # 2. 中间：Stage 1 极速小信号 S 参数硬门禁 (对标 Chen 的评估筛选)
    # =========================================================================
    g1_x, g1_y, g1_w, g1_h = 4.4, 2.35, 2.7, 3.05
    ax.add_patch(Rectangle((g1_x, g1_y), g1_w, g1_h,
                           facecolor=C_BG_GATE, edgecolor=C_BORDER, lw=1.4, zorder=3))

    ax.text(g1_x + g1_w/2, g1_y + g1_h - 0.32, "阶段一：小信号极速门禁",
            fontsize=10.0, fontweight='bold', color=C_CARD_HEAD, ha='center', va='center')
    ax.text(g1_x + g1_w/2, g1_y + g1_h - 0.58, "Stage 1: Fast S-Parameter Gate",
            fontsize=7.5, fontstyle='italic', color='#64748B', ha='center', va='center')

    # 内部判据内容块 (白底线框)
    ax.add_patch(Rectangle((g1_x + 0.2, g1_y + 1.25), g1_w - 0.4, 1.05,
                           facecolor='#FFFFFF', edgecolor='#CBD5E1', lw=1.0, zorder=4))
    ax.text(g1_x + g1_w/2, g1_y + 2.05, "硬约束物理门禁式 (7)",
            fontsize=8.5, fontweight='bold', color='#1E293B', ha='center', zorder=5)
    ax.text(g1_x + g1_w/2, g1_y + 1.72, r"$\bar{S}_{11} \leq -6.5\mathrm{\;dB}$ (带内回损)",
            fontsize=7.6, color='#0F172A', ha='center', zorder=5)
    ax.text(g1_x + g1_w/2, g1_y + 1.42, r"$\bar{S}_{21} \geq -2.5\mathrm{\;dB}, \; R_{\mathrm{dc}} \leq 0.30\mathrm{\;\Omega}$",
            fontsize=7.6, color='#0F172A', ha='center', zorder=5)

    # 门禁淘汰拦截分支 (向下)
    ax.add_patch(Rectangle((g1_x + 0.2, g1_y + 0.22), g1_w - 0.4, 0.78,
                           facecolor=C_BG_REJECT, edgecolor='#F87171', lw=1.0, zorder=4))
    ax.text(g1_x + g1_w/2, g1_y + 0.70, "未达标：极速剪枝阻断",
            fontsize=8.2, fontweight='bold', color='#B91C1C', ha='center', zorder=5)
    ax.text(g1_x + g1_w/2, g1_y + 0.40, "拦截 85% 拓扑 (耗时仅 0.02s)",
            fontsize=7.2, color='#7F1D1D', ha='center', zorder=5)

    # 连线：个体 -> 阶段一
    arr_c_g1 = FancyArrowPatch((base_x + card_w, by2 + box_h/2), (g1_x, by2 + box_h/2),
                               arrowstyle="-|>,head_width=3.5,head_length=5.0",
                               color=C_LINE_DARK, lw=1.5, zorder=5)
    ax.add_patch(arr_c_g1)
    ax.text((base_x + card_w + g1_x)/2, by2 + box_h/2 + 0.22, "电路仿真提取",
            fontsize=7.5, color='#475569', ha='center', va='bottom')

    # =========================================================================
    # 3. 中右：Stage 2 原生大信号非线性 HB 仿真网表 (对标 Chen 的 PA Netlist 浅蓝大框)
    # =========================================================================
    hb_x, hb_y, hb_w, hb_h = 7.7, 1.80, 2.9, 3.60
    ax.add_patch(Rectangle((hb_x, hb_y), hb_w, hb_h,
                           facecolor=C_BG_HB, edgecolor='#3B82F6', lw=1.5, zorder=3))

    ax.text(hb_x + hb_w/2, hb_y + hb_h - 0.32, "阶段二：大信号非线性仿真",
            fontsize=10.0, fontweight='bold', color=C_CARD_HEAD, ha='center', va='center')
    ax.text(hb_x + hb_w/2, hb_y + hb_h - 0.58, "Stage 2: Native HB Simulation",
            fontsize=7.5, fontstyle='italic', color='#2563EB', ha='center', va='center')

    # 内部元件构件表 (白底工整列表，对标 Chen 图中 Transistor / Discretes / S3P 列表)
    ax.add_patch(Rectangle((hb_x + 0.2, hb_y + 0.30), hb_w - 0.4, 2.50,
                           facecolor='#FFFFFF', edgecolor='#BFDBFE', lw=1.0, zorder=4))
    
    items = [
        ("Cree CGH40010F 非线性晶体管模型", '#0F172A', True),
        ("Drain-RF-VDD 三端口 S3P 网络块", '#1E3A8A', False),
        ("三锚频大信号激励 (1.8/2.7/3.6 GHz)", '#0F172A', False),
        ("谐波平衡求解器：收敛判定", '#0F172A', False),
        ("• 真实漏极交叠波形提取", '#475569', False),
        ("• 谐波泄漏功率流 P_leak(2f0)", '#BE123C', True),
        ("• 节点电压驻波比分布 VSWR_k", '#BE123C', True),
    ]
    cur_y = hb_y + 2.50
    for text, col, is_b in items:
        fw = 'bold' if is_b else 'normal'
        ax.text(hb_x + 0.35, cur_y, text, fontsize=7.2, fontweight=fw, color=col, va='center', zorder=5)
        cur_y -= 0.33

    # 连线：阶段一通过 -> 阶段二
    arr_g1_hb = FancyArrowPatch((g1_x + g1_w, g1_y + 1.77), (hb_x, g1_y + 1.77),
                                arrowstyle="-|>,head_width=3.5,head_length=5.0",
                                color='#16A34A', lw=1.8, zorder=5)
    ax.add_patch(arr_g1_hb)
    ax.text((g1_x + g1_w + hb_x)/2, g1_y + 1.95, "达标精英晋级",
            fontsize=7.5, fontweight='bold', color='#16A34A', ha='center', va='bottom')

    # =========================================================================
    # 4. 右侧：客观多目标评价与选择 (对标 Chen 图中 Objective Functions Evaluation 淡黄框)
    # =========================================================================
    deb_x, deb_y, deb_w, deb_h = 11.2, 2.35, 2.0, 3.05
    ax.add_patch(Rectangle((deb_x, deb_y), deb_w, deb_h,
                           facecolor=C_BG_DEB, edgecolor='#D97706', lw=1.4, zorder=3))

    ax.text(deb_x + deb_w/2, deb_y + deb_h - 0.32, "客观多目标选择",
            fontsize=10.0, fontweight='bold', color=C_CARD_HEAD, ha='center', va='center')
    ax.text(deb_x + deb_w/2, deb_y + deb_h - 0.58, r"Deb $\epsilon$-Dom. Selection",
            fontsize=7.5, fontstyle='italic', color='#B45309', ha='center', va='center')

    # 内部目标向量说明
    ax.add_patch(Rectangle((deb_x + 0.15, deb_y + 0.35), deb_w - 0.3, 1.95,
                           facecolor='#FFFFFF', edgecolor='#FDE68A', lw=1.0, zorder=4))
    
    deb_texts = [
        ("多目标物理向量 F", '#B45309', True),
        (r"$f_1 = -\mathrm{PAE}_{\mathrm{weighted}}$", '#0F172A', False),
        (r"$f_2 = -P_{\mathrm{out},\min}$", '#0F172A', False),
        ("约束违背度判定", '#B45309', True),
        (r"$CV(\mathcal{G}) \leq \epsilon$ 式 (8)", '#0F172A', False),
        ("非支配帕累托前沿", '#15803D', True),
    ]
    cur_y = deb_y + 2.05
    for text, col, is_b in deb_texts:
        fw = 'bold' if is_b else 'normal'
        ax.text(deb_x + deb_w/2, cur_y, text, fontsize=7.2, fontweight=fw, color=col, ha='center', va='center', zorder=5)
        cur_y -= 0.31

    # 连线：阶段二 -> 目标评价
    arr_hb_deb = FancyArrowPatch((hb_x + hb_w, deb_y + deb_h/2), (deb_x, deb_y + deb_h/2),
                                 arrowstyle="-|>,head_width=3.5,head_length=5.0",
                                 color=C_LINE_DARK, lw=1.5, zorder=5)
    ax.add_patch(arr_hb_deb)
    ax.text((hb_x + hb_w + deb_x)/2, deb_y + deb_h/2 + 0.20, "指标映射",
            fontsize=7.5, color='#475569', ha='center', va='bottom')

    # =========================================================================
    # 5. 底部核心创新：微波能量状态场非线性闭环反哺总线 (对标 Chen 的 Evolution 闭环，但升级为状态场)
    # =========================================================================
    # 折线总线：从阶段二 (HB 仿真器底部) 与 评价框 汇聚，流向左侧种群卡片
    fb_y = 0.50
    # 路径：(hb_x + hb_w/2, hb_y) -> (hb_x + hb_w/2, fb_y) -> (base_x + card_w/2, fb_y) -> (base_x + card_w/2, base_y)
    p_pts = [
        (hb_x + hb_w/2, hb_y),
        (hb_x + hb_w/2, fb_y),
        (base_x + card_w/2, fb_y),
        (base_x + card_w/2, base_y)
    ]
    
    # 绘制反哺粗导轨 (典雅暗深红，代表物理反哺)
    ax.plot([p_pts[0][0], p_pts[1][0]], [p_pts[0][1], p_pts[1][1]], color=C_CRIMSON, lw=2.2, zorder=4)
    ax.plot([p_pts[1][0], p_pts[2][0]], [p_pts[1][1], p_pts[2][1]], color=C_CRIMSON, lw=2.2, zorder=4)
    
    # 闭环返回箭头
    arr_back = FancyArrowPatch((p_pts[2][0], fb_y), (p_pts[2][0], base_y),
                               arrowstyle="-|>,head_width=4.5,head_length=6.0",
                               color=C_CRIMSON, lw=2.2, zorder=5)
    ax.add_patch(arr_back)

    # 在底部总线上放置专业数据载荷铭牌
    plate_x, plate_y, plate_w, plate_h = 3.6, fb_y - 0.28, 5.0, 0.56
    ax.add_patch(Rectangle((plate_x, plate_y), plate_w, plate_h,
                           facecolor='#FFFFFF', edgecolor=C_CRIMSON, lw=1.2, zorder=5))
    ax.text(plate_x + plate_w/2, plate_y + plate_h/2 + 0.10,
            "微波能量状态场非线性闭环反哺总线 (State Feedback Loop)",
            fontsize=8.0, fontweight='bold', color=C_CRIMSON, ha='center', va='center', zorder=6)
    ax.text(plate_x + plate_w/2, plate_y + plate_h/2 - 0.12,
            "$\\mathbf{\\Psi}_{\\mathrm{EM}} = \\{ \\mathrm{VSWR}_k(f), \\; P_{\\mathrm{leak}}(2f_0), \\; \\bar{P}_e \\} \\; \\longrightarrow \\;$ 指导下一代定向生长剪枝算子",
            fontsize=7.2, color='#1E293B', ha='center', va='center', zorder=6)

    # 保存
    plt.savefig(output_png, format='png', dpi=300, bbox_inches='tight')
    if output_pdf:
        try:
            plt.savefig(output_pdf, format='pdf', bbox_inches='tight')
        except Exception:
            pass
    plt.close()
    print(f"[SUCCESS] Chen-Style Fig 3 generated: {output_png}")

if __name__ == '__main__':
    out = r"d:\study\research\project\HFSS\Growable_Irregular_Network\scratch\test_fig03_chen_style.png"
    draw_fig03_chen_style(out)
