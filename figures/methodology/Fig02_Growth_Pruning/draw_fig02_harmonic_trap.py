# -*- coding: utf-8 -*-
"""
Figure 2 (Harmonic Trap Targeted Growth Generator) - Pixel-Perfect Layout & Typography:
Circuit Graph Domain (Left) & Physical Layout Domain (Right)
IEEE Transactions on Microwave Theory and Techniques Publication-Ready Subfigure
Author: 柳锐凯 (Ruikai Liu)
"""
import os
import shutil
from pathlib import Path
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
import matplotlib.patches as patches
import numpy as np

plt.rcParams['font.sans-serif'] = ['Microsoft YaHei', 'Arial', 'DejaVu Sans']
plt.rcParams['mathtext.fontset'] = 'cm'
plt.rcParams['axes.unicode_minus'] = False

OUT_DIR = Path(r"d:\study\research\project\HFSS\Growable_Irregular_Network\figures\methodology\Fig02_Growth_Pruning")
OUT_DIR.mkdir(parents=True, exist_ok=True)
ZH_FIG_DIR = Path(r"d:\study\research\project\HFSS\Growable_Irregular_Network\paper_draft\zh\figures")
ZH_FIG_DIR.mkdir(parents=True, exist_ok=True)
ARTIFACT_DIR = Path(r"C:\Users\27277\.gemini\antigravity\brain\579df1d7-555f-4006-97e3-3b824b91399d")

# 顶刊经典配色体系 (统一严谨的 IEEE T-MTT 出版标准)
C_NODE_TL = '#1E293B'       # 深板岩黑 (元件节点 TL)
C_NODE_NET = '#BE123C'      # 典雅暗深红 (网络连接节点 N)
C_LINE = '#334155'          # 稳重深灰走线
C_TEXT = '#0F172A'          # 标注文档黑
C_ACCENT_BLUE = '#1D4ED8'   # 演化导向皇家蓝
C_COPPER = '#D97706'        # 质感覆铜琥珀金
C_COPPER_EDGE = '#78350F'   # 覆铜边界暗金
C_BRACKET = '#0369A1'       # 尺寸标注沉稳蔚蓝
C_ALERT_RED = '#DC2626'     # 失配告警红
C_SUCCESS_GREEN = '#16A34A' # 成功优化绿

def draw_bracket_h(ax, x1, x2, y, h=0.05, tick=0.03, label='', text_offset=0.08, color=C_BRACKET, lw=1.1):
    xm = (x1 + x2) / 2.0
    xs = [x1, x1, xm, x2, x2]
    ys = [y - h, y, y + tick, y, y - h]
    ax.plot(xs, ys, color=color, lw=lw, solid_capstyle='round', zorder=10)
    if label:
        ax.text(xm, y + tick + text_offset, label, fontsize=7.2, fontweight='bold', color=C_TEXT, ha='center', va='bottom', zorder=11)

def draw_bracket_v(ax, y1, y2, x, w=0.05, tick=0.03, label='', text_offset=0.08, side='left', color=C_BRACKET, lw=1.1):
    ym = (y1 + y2) / 2.0
    if side == 'left':
        xs = [x + w, x, x - tick, x, x + w]
        ys = [y2, y2, ym, y1, y1]
        ax.plot(xs, ys, color=color, lw=lw, solid_capstyle='round', zorder=10)
        if label:
            ax.text(x - tick - text_offset, ym, label, fontsize=7.2, fontweight='bold', color=C_TEXT, ha='right', va='center', zorder=11)
    else:
        xs = [x - w, x, x + tick, x, x - w]
        ys = [y2, y2, ym, y1, y1]
        ax.plot(xs, ys, color=color, lw=lw, solid_capstyle='round', zorder=10)
        if label:
            ax.text(x + tick + text_offset, ym, label, fontsize=7.2, fontweight='bold', color=C_TEXT, ha='left', va='center', zorder=11)


def generate_harmonic_trap_figure():
    fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(11.8, 5.4), dpi=300)
    fig.subplots_adjust(left=0.02, right=0.98, top=0.96, bottom=0.04, wspace=0.07)

    # --------------------------------------------------------------------------
    # 左侧 Panel (a): 拓扑图论域
    # --------------------------------------------------------------------------
    ax1.set_xlim(0, 5.5)
    ax1.set_ylim(0, 5.4)
    ax1.axis('off')

    # 背景与外框卡片
    ax1.add_patch(patches.Rectangle((0, 0), 5.5, 5.4, facecolor='#FFFFFF', edgecolor='none', zorder=0))
    ax1.add_patch(patches.FancyBboxPatch((0.08, 0.08), 5.34, 5.24, boxstyle="Round,pad=0.05,rounding_size=0.15",
                                         facecolor='#FAFAFA', edgecolor='#E2E8F0', lw=1.0, zorder=1))

    # 子图标题
    ax1.text(0.25, 5.15, "(a) 拓扑图论域：谐波能量失配诱导陷阱靶向萌生\n    (Circuit-Graph Domain: Harmonic-Mismatch Induced Trap Budding)", 
             fontsize=9.2, fontweight='bold', color=C_TEXT, va='top', zorder=10)

    # 1. 萌生前
    ax1.text(0.25, 4.45, "萌生前 (Before Budding): 主通路谐波阻抗失配与能量泄漏", fontsize=8.0, fontweight='bold', color='#475569', zorder=10)

    y_top = 3.25
    node_r = 0.22
    xs_top = [0.8, 1.7, 2.6, 3.5, 4.4]
    ax1.plot([xs_top[0], xs_top[-1]], [y_top, y_top], color=C_LINE, lw=2.0, zorder=2)
    labels_top = ['N1', 'TL1', 'N2', 'TL2', 'N3']
    types_top = ['N', 'TL', 'N', 'TL', 'N']

    for i in range(5):
        xi = xs_top[i]
        if types_top[i] == 'N':
            ax1.add_patch(patches.Circle((xi, y_top), node_r, facecolor=C_NODE_NET, edgecolor='#9F1239', lw=1.2, zorder=4))
            ax1.text(xi, y_top, labels_top[i], fontsize=7.6, fontweight='bold', color='#FFFFFF', ha='center', va='center', zorder=5)
        else:
            ax1.add_patch(patches.Circle((xi, y_top), node_r, facecolor=C_NODE_TL, edgecolor='#0F172A', lw=1.2, zorder=4))
            ax1.text(xi, y_top, labels_top[i], fontsize=7.2, fontweight='bold', color='#FFFFFF', ha='center', va='center', zorder=5)

    # 谐波泄漏状态提示卡片
    leak_box = patches.FancyBboxPatch((1.60, 3.70), 2.0, 0.52, boxstyle="Round,pad=0.03,rounding_size=0.08",
                                      facecolor='#FEF2F2', edgecolor='#F87171', lw=1.1, ls='--', zorder=8)
    ax1.add_patch(leak_box)
    ax1.text(2.6, 4.02, r"${\bf \Psi_{EM}(2f_0)}$ 谐波失配告警", fontsize=7.2, fontweight='bold', color=C_ALERT_RED, ha='center', va='center', zorder=9)
    ax1.text(2.6, 3.82, r"$P_{\rm leak}(2f_0) > P_{\rm th}, \; {\rm Im}\{Z\} \neq X_{\rm opt}$", fontsize=6.8, color='#991B1B', ha='center', va='center', zorder=9)

    # 漏极输入与射频输出指示
    ax1.text(0.8, y_top - 0.36, "Port 1\n(Drain)", fontsize=7.0, color='#64748B', ha='center', va='top', zorder=6)
    ax1.text(4.4, y_top - 0.36, "Port 2\n(RF Out)", fontsize=7.0, color='#64748B', ha='center', va='top', zorder=6)

    # 2. 中间演化算子过渡箭头
    y_mid = 2.45
    ax1.annotate('', xy=(2.6, 2.12), xytext=(2.6, 2.76),
                 arrowprops=dict(arrowstyle='-|> ,head_width=0.38,head_length=0.55', 
                                 color=C_ACCENT_BLUE, lw=2.2, mutation_scale=12))
    ax1.text(2.85, y_mid + 0.12, "Harmonic Trap Budding Operator", fontsize=8.2, fontweight='bold', color=C_ACCENT_BLUE, ha='left', va='center', zorder=10)
    ax1.text(2.85, y_mid - 0.12, r"非线性反哺: $\mathcal{G}_{\rm main} \longrightarrow \mathcal{G}_{\rm main} \cup \{\text{TL}_{\rm trap}, N_{\rm open}\}$", 
             fontsize=7.4, color='#2563EB', ha='left', va='center', zorder=10)

    # 3. 萌生后
    ax1.text(0.25, 2.02, "萌生后 (After Budding): 靶向萌生开路谐波陷阱支节", fontsize=8.0, fontweight='bold', color='#475569', zorder=10)

    y_bot = 0.75
    ax1.plot([xs_top[0], xs_top[-1]], [y_bot, y_bot], color=C_LINE, lw=2.0, zorder=2)
    for i in range(5):
        xi = xs_top[i]
        if types_top[i] == 'N':
            ax1.add_patch(patches.Circle((xi, y_bot), node_r, facecolor=C_NODE_NET, edgecolor='#9F1239', lw=1.2, zorder=4))
            ax1.text(xi, y_bot, labels_top[i], fontsize=7.6, fontweight='bold', color='#FFFFFF', ha='center', va='center', zorder=5)
        else:
            ax1.add_patch(patches.Circle((xi, y_bot), node_r, facecolor=C_NODE_TL, edgecolor='#0F172A', lw=1.2, zorder=4))
            ax1.text(xi, y_bot, labels_top[i], fontsize=7.2, fontweight='bold', color='#FFFFFF', ha='center', va='center', zorder=5)

    # 靶向萌生的支节 (从 N2 垂直向上连接 TL_trap 与 N_open)
    y_tl_trap = y_bot + 0.46
    y_n_open = y_bot + 0.90
    x_stub = xs_top[2] # 2.6

    ax1.plot([x_stub, x_stub], [y_bot, y_n_open], color=C_LINE, lw=2.0, zorder=2)

    # TL_trap 节点
    ax1.add_patch(patches.Circle((x_stub, y_tl_trap), node_r, facecolor=C_NODE_TL, edgecolor='#0F172A', lw=1.2, zorder=4))
    ax1.text(x_stub, y_tl_trap, 'TL3', fontsize=7.2, fontweight='bold', color='#FFFFFF', ha='center', va='center', zorder=5)

    # N_open 节点 (开路终端，空心红环)
    ax1.add_patch(patches.Circle((x_stub, y_n_open), node_r, facecolor='#FFF1F2', edgecolor=C_NODE_NET, lw=1.8, zorder=4))
    ax1.text(x_stub, y_n_open, 'Open', fontsize=6.8, fontweight='bold', color=C_NODE_NET, ha='center', va='center', zorder=5)

    # 萌生特征高亮虚线框
    trap_card = patches.FancyBboxPatch((x_stub - 0.38, y_bot + 0.18), 2.15, 0.88, boxstyle="Round,pad=0.04,rounding_size=0.10",
                                       facecolor='#F0FDF4', edgecolor='#22C55E', lw=1.2, ls='--', zorder=3)
    ax1.add_patch(trap_card)
    ax1.text(x_stub + 0.38, y_tl_trap + 0.16, "二次谐波陷阱 (2f0 Trap)", fontsize=7.2, fontweight='bold', color=C_SUCCESS_GREEN, ha='left', va='center', zorder=10)
    ax1.text(x_stub + 0.38, y_tl_trap - 0.04, r"$\theta(2f_0) = \pi/2 \; (\lambda_g/4)$", fontsize=7.0, color='#15803D', ha='left', va='center', zorder=10)
    ax1.text(x_stub + 0.38, y_tl_trap - 0.20, "[纯虚地反射壁垒]", fontsize=6.8, color='#166534', ha='left', va='center', zorder=10)

    # 底部图例
    leg_y = 0.22
    ax1.add_patch(patches.Circle((1.1, leg_y), 0.12, facecolor=C_NODE_NET, edgecolor='#9F1239', lw=1.0, zorder=10))
    ax1.text(1.3, leg_y, "电路节点 (Net Junction)", fontsize=7.0, color='#334155', va='center', zorder=10)

    ax1.add_patch(patches.Circle((2.7, leg_y), 0.12, facecolor=C_NODE_TL, edgecolor='#0F172A', lw=1.0, zorder=10))
    ax1.text(2.9, leg_y, "微带元件 (Microstrip)", fontsize=7.0, color='#334155', va='center', zorder=10)

    ax1.add_patch(patches.Circle((4.3, leg_y), 0.12, facecolor='#FFF1F2', edgecolor=C_NODE_NET, lw=1.2, zorder=10))
    ax1.text(4.5, leg_y, "开路终端 (Open)", fontsize=7.0, color='#334155', va='center', zorder=10)

    # --------------------------------------------------------------------------
    # 右侧 Panel (b): 版图物理域
    # --------------------------------------------------------------------------
    ax2.set_xlim(0, 6.0)
    ax2.set_ylim(0, 5.4)
    ax2.axis('off')

    # 背景与外框卡片
    ax2.add_patch(patches.Rectangle((0, 0), 6.0, 5.4, facecolor='#FFFFFF', edgecolor='none', zorder=0))
    ax2.add_patch(patches.FancyBboxPatch((0.08, 0.08), 5.84, 5.24, boxstyle="Round,pad=0.05,rounding_size=0.15",
                                         facecolor='#FAFAFA', edgecolor='#E2E8F0', lw=1.0, zorder=1))

    ax2.text(0.25, 5.15, "(b) 版图物理域：大信号反哺驱动的开路谐波陷阱生长\n    (Physical Layout Domain: Large-Signal Feedback-Driven Open Stub Sprouting)", 
             fontsize=9.2, fontweight='bold', color=C_TEXT, va='top', zorder=10)

    # 1. 萌生前
    ax2.text(0.25, 4.45, "萌生前：主微带通路 (无谐波抑制，漏极交叠耗散严重)", fontsize=8.0, fontweight='bold', color='#475569', zorder=10)

    x_m = 0.55
    l_m = 3.2
    w_m = 0.65
    y_top2 = 3.25

    # 绘制直通微带 (无缝连续铜皮)
    ax2.add_patch(patches.Rectangle((x_m, y_top2 - w_m/2.0), l_m, w_m, facecolor=C_COPPER, edgecolor=C_COPPER_EDGE, lw=1.2, zorder=3))
    ax2.plot([x_m, x_m + l_m], [y_top2, y_top2], color='#FFFFFF', lw=0.9, ls=':', zorder=4)
    ax2.text(x_m + l_m/2.0, y_top2 - 0.02, 'Main Microstrip Line (TL1 + TL2)', fontsize=7.8, fontweight='bold', color='#FFFFFF', ha='center', va='center', zorder=5)

    # 预定萌生靶向点 (T型结中心)
    x_bud = x_m + 1.6
    ax2.plot([x_bud, x_bud], [y_top2 - w_m/2.0 - 0.10, y_top2 + w_m/2.0 + 0.10], color=C_ALERT_RED, lw=1.6, ls='--', zorder=6)
    ax2.text(x_bud, y_top2 + w_m/2.0 + 0.14, "Budding Site (Target T-Junction)", fontsize=6.8, color=C_ALERT_RED, fontweight='bold', ha='center', va='bottom', zorder=10)

    # 右侧微型大信号波形状态卡
    box_wave1 = patches.FancyBboxPatch((4.05, 2.65), 1.68, 1.05, boxstyle="Round,pad=0.03,rounding_size=0.06",
                                       facecolor='#FFF7ED', edgecolor='#F97316', lw=1.0, zorder=4)
    ax2.add_patch(box_wave1)
    ax2.text(4.89, 3.52, "漏极交叠波形 (Overlap)", fontsize=6.8, fontweight='bold', color='#C2410C', ha='center', va='center', zorder=5)
    
    tw = np.linspace(0, 1.2, 40)
    v_wave = 0.5 + 0.35 * np.cos(2 * np.pi * tw / 1.2)
    i_wave = 0.5 - 0.35 * np.cos(2 * np.pi * tw / 1.2 + 0.8)
    ax2.plot(4.25 + tw, 2.85 + v_wave * 0.35, color='#DC2626', lw=1.1, zorder=6)
    ax2.plot(4.25 + tw, 2.85 + i_wave * 0.35, color='#2563EB', lw=1.1, zorder=6)
    ax2.text(4.89, 2.72, "[交叠耗散大, PAE < 58%]", fontsize=6.2, color='#DC2626', fontweight='bold', ha='center', zorder=5)

    # 尺寸标注
    draw_bracket_h(ax2, x1=x_m, x2=x_m + l_m, y=y_top2 - w_m/2.0 - 0.08, h=0.05, tick=0.03, label=r'${\bf L_{\rm main}}$', text_offset=-0.18)
    draw_bracket_v(ax2, y1=y_top2 - w_m/2.0, y2=y_top2 + w_m/2.0, x=x_m - 0.08, w=0.05, tick=0.03, label=r'${\bf W_{\rm main}}$', side='left')

    # 2. 中间过渡箭头 (独立靠左，文字靠右)
    ax2.annotate('', xy=(2.3, 2.12), xytext=(2.3, 2.76),
                 arrowprops=dict(arrowstyle='-|> ,head_width=0.38,head_length=0.55', 
                                 color=C_ACCENT_BLUE, lw=2.2, mutation_scale=12))
    ax2.text(2.65, y_mid + 0.12, "Harmonic Feedback-Driven Sprouting", fontsize=8.2, fontweight='bold', color=C_ACCENT_BLUE, ha='left', va='center', zorder=10)
    ax2.text(2.65, y_mid - 0.12, r"定向生长开路微带支节: $L_{\rm trap} \approx \lambda_g(2f_0)/4$", 
             fontsize=7.4, color='#2563EB', ha='left', va='center', zorder=10)

    # 3. 萌生后 (一体化纯净铜箔，绝对无内部嵌接面或重叠白边)
    ax2.text(0.25, 2.02, "萌生后：布尔一体化开路谐波陷阱 (连续纯净铜箔，无内部嵌接面)", fontsize=8.0, fontweight='bold', color='#475569', zorder=10)

    y_bot2 = 0.60
    l_trap_len = 0.80
    w_trap_w = 0.48

    x_b_l = x_bud - w_trap_w/2.0
    x_b_r = x_bud + w_trap_w/2.0
    y_stub_top = y_bot2 + w_m/2.0 + l_trap_len

    fused_poly_pts = [
        (x_m, y_bot2 - w_m/2.0),
        (x_m + l_m, y_bot2 - w_m/2.0),
        (x_m + l_m, y_bot2 + w_m/2.0),
        (x_b_r, y_bot2 + w_m/2.0),
        (x_b_r, y_stub_top),
        (x_b_l, y_stub_top),
        (x_b_l, y_bot2 + w_m/2.0),
        (x_m, y_bot2 + w_m/2.0)
    ]

    # 一体化多边形：外边缘单轮廓线，内部 100% 熔合为同一铜皮！
    fused_patch = patches.Polygon(fused_poly_pts, closed=True, facecolor=C_COPPER, edgecolor=C_COPPER_EDGE, lw=1.4, zorder=3)
    ax2.add_patch(fused_patch)

    # 中心辅助虚线
    ax2.plot([x_m, x_m + l_m], [y_bot2, y_bot2], color='#FFFFFF', lw=0.9, ls=':', zorder=4)
    ax2.plot([x_bud, x_bud], [y_bot2, y_stub_top], color='#FFFFFF', lw=0.9, ls=':', zorder=4)

    # 标注文字
    ax2.text(x_m + 0.65, y_bot2, 'TL1', fontsize=7.2, fontweight='bold', color='#FFFFFF', ha='center', va='center', zorder=5)
    ax2.text(x_m + l_m - 0.65, y_bot2, 'TL2', fontsize=7.2, fontweight='bold', color='#FFFFFF', ha='center', va='center', zorder=5)
    ax2.text(x_bud, y_bot2 + w_m/2.0 + l_trap_len/2.0, 'TL_trap\n(TL3)', fontsize=6.8, fontweight='bold', color='#FFFFFF', ha='center', va='center', zorder=5)

    # 支节尺寸标注
    draw_bracket_v(ax2, y1=y_bot2 + w_m/2.0, y2=y_stub_top, x=x_b_l - 0.08, w=0.04, tick=0.03, label=r'${\bf L_{\rm trap}}$', side='left')
    draw_bracket_h(ax2, x1=x_b_l, x2=x_b_r, y=y_stub_top + 0.05, h=0.03, tick=0.02, label=r'${\bf W_{\rm trap}}$', text_offset=0.06)

    # 物理特性说明标签 (放在支节右侧，间隙从容)
    stub_info_box = patches.FancyBboxPatch((x_b_r + 0.15, y_stub_top - 0.62), 1.55, 0.68, boxstyle="Round,pad=0.03,rounding_size=0.06",
                                          facecolor='#F0FDF4', edgecolor='#86EFAC', lw=0.9, zorder=8)
    ax2.add_patch(stub_info_box)
    ax2.text(x_b_r + 0.22, y_stub_top - 0.10, "开路谐波反射端 (Open)", fontsize=6.8, color='#15803D', fontweight='bold', va='top', zorder=10)
    ax2.text(x_b_r + 0.22, y_stub_top - 0.26, "• 长度: $\\lambda_g(2f_0)/4$", fontsize=6.5, color='#166534', va='top', zorder=10)
    ax2.text(x_b_r + 0.22, y_stub_top - 0.42, "• $2f_0$ 零电抗短路虚地", fontsize=6.5, color='#166534', va='top', zorder=10)
    ax2.text(x_b_r + 0.22, y_stub_top - 0.56, "• [纯净铜箔] 零内部接缝", fontsize=6.5, color='#15803D', fontweight='bold', va='top', zorder=10)

    # 右侧微型大信号波形状态卡
    box_wave2 = patches.FancyBboxPatch((4.05, 0.30), 1.68, 1.05, boxstyle="Round,pad=0.03,rounding_size=0.06",
                                       facecolor='#F0FDF4', edgecolor='#22C55E', lw=1.0, zorder=4)
    ax2.add_patch(box_wave2)
    ax2.text(4.89, 1.17, "漏极波形纯化 (Continuous F)", fontsize=6.6, fontweight='bold', color='#15803D', ha='center', va='center', zorder=5)
    
    # 理想逆 F 类波形 (方波电压与半波正弦电流正交分离，零交叠！)
    v_purified = 0.5 + 0.38 * np.sign(np.cos(2 * np.pi * tw / 1.2)) * 0.85
    i_purified = np.maximum(0, 0.70 * np.sin(2 * np.pi * tw / 1.2))
    ax2.plot(4.25 + tw, 0.50 + v_purified * 0.25, color='#DC2626', lw=1.1, zorder=6)
    ax2.plot(4.25 + tw, 0.50 + i_purified * 0.35, color='#2563EB', lw=1.1, zorder=6)
    ax2.text(4.89, 0.38, "[交叠耗散归零, PAE > 70%]", fontsize=6.2, color='#16A34A', fontweight='bold', ha='center', zorder=5)

    # 保存高清图件
    png_path = OUT_DIR / "Fig02b_Harmonic_Trap_Growth.png"
    pdf_path = OUT_DIR / "Fig02b_Harmonic_Trap_Growth.pdf"
    
    plt.savefig(png_path, dpi=300, facecolor=fig.get_facecolor(), bbox_inches='tight')
    plt.savefig(pdf_path, facecolor=fig.get_facecolor(), bbox_inches='tight')
    plt.close(fig)
    print(f"[成功] 谐波支路靶向生长高清图已重新生成 (完美间距，零文字重叠):")
    print(f"  PNG: {png_path}")
    print(f"  PDF: {pdf_path}")

    # 同步到 paper_draft/zh/figures 与 会话 Artifact 目录
    zh_png = ZH_FIG_DIR / "Fig02_Harmonic_Trap_Growth.png"
    shutil.copyfile(png_path, zh_png)
    
    artifact_png = ARTIFACT_DIR / "Fig02_Harmonic_Trap_Growth.png"
    shutil.copyfile(png_path, artifact_png)
    print(f"  同步至中文草稿目录: {zh_png}")
    print(f"  同步至会话 Artifact: {artifact_png}")

if __name__ == "__main__":
    generate_harmonic_trap_figure()
