# -*- coding: utf-8 -*-
"""
Figure 3: Dual-Fidelity Cascade Evaluation & Nonlinear Energy-State Feedback Pipeline
Focused strictly on Section II-D: Pure methodology, zero numerical values, concise wording, monochrome dark palette.
Author: 柳锐凯 (Ruikai Liu)
"""

import sys
from pathlib import Path
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
import matplotlib.patches as patches
from matplotlib.patches import FancyArrowPatch, Rectangle

# 字体配置 (严格中文 + 罗马数学符号)
plt.rcParams['font.sans-serif'] = ['Microsoft YaHei', 'Arial', 'SimHei', 'DejaVu Sans']
plt.rcParams['mathtext.fontset'] = 'cm'
plt.rcParams['axes.unicode_minus'] = False

def draw_fig03_dark_methodology(output_png, output_pdf=None):
    # 画布比例: 13.0 x 5.2 英寸, 300 DPI (紧凑、专业、低高比)
    fig, ax = plt.subplots(figsize=(13.0, 5.2), dpi=300)
    fig.patch.set_facecolor('#FFFFFF')
    ax.set_xlim(0, 13.0)
    ax.set_ylim(0, 5.2)
    ax.axis('off')

    # 高级纯正黑白灰暗色系 (Monochrome / Slate Dark Palette)
    C_CARD_HEAD   = '#0F172A'    # 纯黑标题
    C_BLACK_BOX   = '#1E293B'    # 深板岩黑块
    C_BORDER_DARK = '#334155'    # 边框深灰
    C_BORDER_MED  = '#64748B'    # 中灰边框
    C_BORDER_LGT  = '#CBD5E1'    # 细灰线
    C_BG_LIGHT    = '#F8FAFC'    # 极浅灰底板
    C_BG_WHITE    = '#FFFFFF'    # 纯白底板
    C_BG_MUTED    = '#F1F5F9'    # 阴影层灰
    C_TEXT_DARK   = '#0F172A'    # 正文深黑
    C_TEXT_MUTED  = '#475569'    # 辅助灰字
    
    # 极克制的唯一强调色：微波状态场闭环反哺专用深红
    C_FEEDBACK    = '#BE123C'    # 典雅暗深红

    # =========================================================================
    # 1. 左侧：待评个体染色体与拓扑表达 (x: 0.5 ~ 3.3, y: 1.1 ~ 4.9)
    # =========================================================================
    card_w, card_h = 2.8, 3.8
    base_x, base_y = 0.6, 1.1

    # 叠层阴影效果 (表示种群个体集)
    ax.add_patch(Rectangle((base_x - 0.16, base_y + 0.16), card_w, card_h,
                           facecolor=C_BG_MUTED, edgecolor=C_BORDER_LGT, lw=1.0, zorder=1))
    ax.add_patch(Rectangle((base_x - 0.08, base_y + 0.08), card_w, card_h,
                           facecolor='#FAFAFA', edgecolor=C_BORDER_MED, lw=1.1, zorder=2))
    ax.add_patch(Rectangle((base_x, base_y), card_w, card_h,
                           facecolor=C_BG_WHITE, edgecolor=C_BORDER_DARK, lw=1.4, zorder=3))

    # 标题 (精简、纯方法论)
    ax.text(base_x + card_w/2, base_y + card_h - 0.28, "待评估拓扑个体",
            fontsize=10.0, fontweight='bold', color=C_CARD_HEAD, ha='center', va='center', zorder=4)
    ax.text(base_x + card_w/2, base_y + card_h - 0.48, "Individual Genotype $\\mathcal{G}_i$",
            fontsize=7.2, color=C_TEXT_MUTED, ha='center', va='center', zorder=4)

    # 内部三大深色子块 (纯符号、去具体数字)
    box_w, box_h = 2.45, 0.72
    bx = base_x + (card_w - box_w)/2

    # 子块 1: 几何尺寸向量
    by1 = base_y + 2.30
    ax.add_patch(Rectangle((bx, by1), box_w, box_h, facecolor=C_BLACK_BOX, edgecolor='none', zorder=4))
    ax.text(bx + box_w/2, by1 + box_h/2 + 0.10, "连续几何尺寸向量",
            fontsize=8.2, fontweight='bold', color='#FFFFFF', ha='center', va='center', zorder=5)
    ax.text(bx + box_w/2, by1 + box_h/2 - 0.12, "$\\mathbf{X} = [W_1, L_1, \\dots, W_m, L_m]^T$",
            fontsize=7.2, color='#94A3B8', ha='center', va='center', zorder=5)

    # 子块 2: 三端口二部图
    by2 = base_y + 1.40
    ax.add_patch(Rectangle((bx, by2), box_w, box_h, facecolor=C_BLACK_BOX, edgecolor='none', zorder=4))
    ax.text(bx + box_w/2, by2 + box_h/2 + 0.10, "三端口拓扑二部图",
            fontsize=8.2, fontweight='bold', color='#FFFFFF', ha='center', va='center', zorder=5)
    ax.text(bx + box_w/2, by2 + box_h/2 - 0.12, "$\\mathcal{G} = (\\mathcal{V}, \\mathcal{E}), \\; \\mathcal{P}_{\\mathrm{ext}} = \\{P_1, P_2, P_3\\}$",
            fontsize=7.0, color='#94A3B8', ha='center', va='center', zorder=5)

    # 子块 3: 拓扑状态与寿命
    by3 = base_y + 0.50
    ax.add_patch(Rectangle((bx, by3), box_w, box_h, facecolor=C_BLACK_BOX, edgecolor='none', zorder=4))
    ax.text(bx + box_w/2, by3 + box_h/2 + 0.10, "支节寿命与免死属性",
            fontsize=8.2, fontweight='bold', color='#FFFFFF', ha='center', va='center', zorder=5)
    ax.text(bx + box_w/2, by3 + box_h/2 - 0.12, "$\\mathrm{Age}(e), \\; \\tau_{\\mathrm{protect}}, \\; e \\in \\mathcal{E}_{\\mathrm{DC/Trap}}$",
            fontsize=7.2, color='#94A3B8', ha='center', va='center', zorder=5)

    # 连线：个体 -> 阶段一
    arr1 = FancyArrowPatch((base_x + card_w, by2 + box_h/2), (4.0, by2 + box_h/2),
                           arrowstyle="-|>,head_width=3.5,head_length=5.0",
                           color=C_BORDER_DARK, lw=1.4, zorder=5)
    ax.add_patch(arr1)

    # =========================================================================
    # 2. 中左：Stage 1 极速小信号 S 参数硬门禁 (x: 4.0 ~ 6.5, y: 1.7 ~ 4.9)
    # =========================================================================
    g1_x, g1_y, g1_w, g1_h = 4.0, 1.80, 2.5, 3.10
    ax.add_patch(Rectangle((g1_x, g1_y), g1_w, g1_h,
                           facecolor=C_BG_LIGHT, edgecolor=C_BORDER_DARK, lw=1.4, zorder=3))

    ax.text(g1_x + g1_w/2, g1_y + g1_h - 0.28, "阶段一：小信号快速门禁",
            fontsize=9.2, fontweight='bold', color=C_CARD_HEAD, ha='center', va='center')
    ax.text(g1_x + g1_w/2, g1_y + g1_h - 0.50, "Stage 1: Fast S-Parameter Gate",
            fontsize=6.8, fontstyle='italic', color=C_TEXT_MUTED, ha='center', va='center')

    # 判定式框 (纯公式方法论，无具体数值)
    ax.add_patch(Rectangle((g1_x + 0.18, g1_y + 1.25), g1_w - 0.36, 1.10,
                           facecolor=C_BG_WHITE, edgecolor=C_BORDER_LGT, lw=0.9, zorder=4))
    ax.text(g1_x + g1_w/2, g1_y + 2.10, "物理门禁判据式 (7)",
            fontsize=8.0, fontweight='bold', color=C_TEXT_DARK, ha='center', zorder=5)
    ax.text(g1_x + g1_w/2, g1_y + 1.75, r"$\bar{S}_{11} \leq S_{11,\mathrm{th}}$ (带内反射门限)",
            fontsize=7.2, color=C_TEXT_DARK, ha='center', zorder=5)
    ax.text(g1_x + g1_w/2, g1_y + 1.45, r"$\bar{S}_{21} \geq S_{21,\mathrm{th}}, \; R_{\mathrm{dc}} \leq R_{\max}$",
            fontsize=7.2, color=C_TEXT_DARK, ha='center', zorder=5)

    # 门禁拦截分支 (黑白灰警示卡片)
    ax.add_patch(Rectangle((g1_x + 0.18, g1_y + 0.25), g1_w - 0.36, 0.78,
                           facecolor='#E2E8F0', edgecolor='#94A3B8', lw=0.9, zorder=4))
    ax.text(g1_x + g1_w/2, g1_y + 0.72, "违背门禁：极速剪枝阻断",
            fontsize=7.8, fontweight='bold', color='#334155', ha='center', zorder=5)
    ax.text(g1_x + g1_w/2, g1_y + 0.45, "终止耗时非线性大信号求解",
            fontsize=6.8, color='#475569', ha='center', zorder=5)

    # 连线：阶段一通过 -> 阶段二
    arr2 = FancyArrowPatch((g1_x + g1_w, g1_y + 1.80), (7.1, g1_y + 1.80),
                           arrowstyle="-|>,head_width=3.5,head_length=5.0",
                           color=C_BORDER_DARK, lw=1.5, zorder=5)
    ax.add_patch(arr2)
    ax.text((g1_x + g1_w + 7.1)/2, g1_y + 1.95, "达标晋级",
            fontsize=7.2, fontweight='bold', color=C_TEXT_DARK, ha='center', va='bottom')

    # =========================================================================
    # 3. 中右：Stage 2 原生大信号非线性 HB 求解 (x: 7.1 ~ 9.9, y: 1.5 ~ 4.9)
    # =========================================================================
    hb_x, hb_y, hb_w, hb_h = 7.1, 1.50, 2.8, 3.40
    ax.add_patch(Rectangle((hb_x, hb_y), hb_w, hb_h,
                           facecolor=C_BG_WHITE, edgecolor=C_BORDER_DARK, lw=1.4, zorder=3))

    ax.text(hb_x + hb_w/2, hb_y + hb_h - 0.28, "阶段二：大信号非线性求解",
            fontsize=9.2, fontweight='bold', color=C_CARD_HEAD, ha='center', va='center')
    ax.text(hb_x + hb_w/2, hb_y + hb_h - 0.50, "Stage 2: Native HB Simulation",
            fontsize=6.8, fontstyle='italic', color=C_TEXT_MUTED, ha='center', va='center')

    # 内部方法论网表块
    ax.add_patch(Rectangle((hb_x + 0.18, hb_y + 0.25), hb_w - 0.36, 2.45,
                           facecolor=C_BG_LIGHT, edgecolor=C_BORDER_LGT, lw=0.9, zorder=4))
    
    items = [
        ("大信号非线性晶体管模型", C_TEXT_DARK, True),
        ("Drain–RF–VDD 三端口 S3P 网络", C_TEXT_DARK, False),
        ("频带多载波激励源 $\\mathcal{B}$", C_TEXT_DARK, False),
        ("谐波平衡 (HB) 非线性求解收敛", C_TEXT_DARK, True),
        ("• 真实漏极端面非线性波形", C_TEXT_MUTED, False),
        ("• 谐波泄漏功率流 $P_{\\mathrm{leak}}(2f_0)$", C_FEEDBACK, True),
        ("• 内部节点驻波分布 $\\mathrm{VSWR}_k(f)$", C_FEEDBACK, True),
    ]
    cur_y = hb_y + 2.42
    for text, col, is_b in items:
        fw = 'bold' if is_b else 'normal'
        ax.text(hb_x + 0.32, cur_y, text, fontsize=7.0, fontweight=fw, color=col, va='center', zorder=5)
        cur_y -= 0.32

    # 连线：阶段二 -> 阶段三
    arr3 = FancyArrowPatch((hb_x + hb_w, hb_y + 2.10), (10.5, hb_y + 2.10),
                           arrowstyle="-|>,head_width=3.5,head_length=5.0",
                           color=C_BORDER_DARK, lw=1.4, zorder=5)
    ax.add_patch(arr3)

    # =========================================================================
    # 4. 右侧：客观多目标帕累托环境选择 (x: 10.5 ~ 12.5, y: 1.8 ~ 4.9)
    # =========================================================================
    deb_x, deb_y, deb_w, deb_h = 10.5, 1.80, 2.0, 3.10
    ax.add_patch(Rectangle((deb_x, deb_y), deb_w, deb_h,
                           facecolor=C_BG_LIGHT, edgecolor=C_BORDER_DARK, lw=1.4, zorder=3))

    ax.text(deb_x + deb_w/2, deb_y + deb_h - 0.28, "客观多目标选择",
            fontsize=9.2, fontweight='bold', color=C_CARD_HEAD, ha='center', va='center')
    ax.text(deb_x + deb_w/2, deb_y + deb_h - 0.50, r"Deb $\epsilon$-Dom. Selection",
            fontsize=6.8, fontstyle='italic', color=C_TEXT_MUTED, ha='center', va='center')

    # 内部目标向量说明 (无具体数字，纯抽象)
    ax.add_patch(Rectangle((deb_x + 0.15, deb_y + 0.25), deb_w - 0.30, 2.10,
                           facecolor=C_BG_WHITE, edgecolor=C_BORDER_LGT, lw=0.9, zorder=4))
    
    deb_texts = [
        ("客观目标向量 $\\mathbf{F}$", C_TEXT_DARK, True),
        (r"$f_1 = -\mathbf{PAE}_{\mathrm{weighted}}$", C_TEXT_DARK, False),
        (r"$f_2 = -P_{\mathrm{out},\min}$", C_TEXT_DARK, False),
        ("约束违背度判定", C_TEXT_DARK, True),
        (r"$CV(\mathcal{G}) \leq \epsilon$ 式 (8)", C_TEXT_DARK, False),
        ("非支配帕累托前沿", C_TEXT_DARK, True),
        ("精英保留与拥挤度排序", C_TEXT_MUTED, False),
    ]
    cur_y = deb_y + 2.10
    for text, col, is_b in deb_texts:
        fw = 'bold' if is_b else 'normal'
        ax.text(deb_x + deb_w/2, cur_y, text, fontsize=6.8, fontweight=fw, color=col, ha='center', va='center', zorder=5)
        cur_y -= 0.28

    # =========================================================================
    # 5. 底部核心反哺闭环：微波能量状态场非线性闭环反哺总线 (唯一典雅暗红线)
    # =========================================================================
    fb_y = 0.45
    p_pts = [
        (hb_x + hb_w/2, hb_y),
        (hb_x + hb_w/2, fb_y),
        (base_x + card_w/2, fb_y),
        (base_x + card_w/2, base_y)
    ]
    
    # 实体反哺导流线
    ax.plot([p_pts[0][0], p_pts[1][0]], [p_pts[0][1], p_pts[1][1]], color=C_FEEDBACK, lw=1.8, zorder=4)
    ax.plot([p_pts[1][0], p_pts[2][0]], [p_pts[1][1], p_pts[2][1]], color=C_FEEDBACK, lw=1.8, zorder=4)
    
    # 返回箭头
    arr_back = FancyArrowPatch((p_pts[2][0], fb_y), (p_pts[2][0], base_y),
                               arrowstyle="-|>,head_width=4.0,head_length=5.5",
                               color=C_FEEDBACK, lw=1.8, zorder=5)
    ax.add_patch(arr_back)

    # 状态场数据载荷铭牌 (白底暗红边框)
    plate_x, plate_y, plate_w, plate_h = 3.3, fb_y - 0.25, 4.8, 0.50
    ax.add_patch(Rectangle((plate_x, plate_y), plate_w, plate_h,
                           facecolor='#FFFFFF', edgecolor=C_FEEDBACK, lw=1.1, zorder=5))
    ax.text(plate_x + plate_w/2, plate_y + plate_h/2 + 0.09,
            "微波能量状态场非线性闭环反哺 (State Feedback Tensor)",
            fontsize=7.5, fontweight='bold', color=C_FEEDBACK, ha='center', va='center', zorder=6)
    ax.text(plate_x + plate_w/2, plate_y + plate_h/2 - 0.11,
            "$\\mathbf{\\Psi}_{\\mathrm{EM}} = \\{ \\mathrm{VSWR}_k(f), \\; P_{\\mathrm{leak}}(2f_0), \\; \\bar{P}_e \\} \\; \\longrightarrow \\;$ 指导后续定向生长与剪枝算子",
            fontsize=6.8, color='#1E293B', ha='center', va='center', zorder=6)

    # 保存高清 PNG 与 PDF
    plt.savefig(output_png, format='png', dpi=300, bbox_inches='tight')
    if output_pdf:
        try:
            plt.savefig(output_pdf, format='pdf', bbox_inches='tight')
        except Exception:
            pass
    plt.close()
    print(f"[SUCCESS] Dark methodology Fig 3 generated: {output_png}")

if __name__ == '__main__':
    out = r"d:\study\research\project\HFSS\Growable_Irregular_Network\scratch\test_fig03_dark_methodology.png"
    draw_fig03_dark_methodology(out)
