# -*- coding: utf-8 -*-
"""
Figure 2c2 Generator: Proposed Seedling Protection Mechanism (Mature Convergence)
IEEE Transactions on Microwave Theory and Techniques Publication-Ready Subfigure
Author: 柳锐凯 (Ruikai Liu)
"""
from pathlib import Path
import matplotlib.pyplot as plt
import matplotlib.patches as patches

plt.rcParams['font.sans-serif'] = ['Microsoft YaHei', 'Arial', 'DejaVu Sans']
plt.rcParams['mathtext.fontset'] = 'cm'
plt.rcParams['axes.unicode_minus'] = False

OUT_DIR = Path(r"d:\study\research\project\HFSS\Growable_Irregular_Network\tools\figure_sources\methodology\Fig02_Growth_Pruning")
OUT_DIR.mkdir(parents=True, exist_ok=True)

C_NODE_TL = '#1E293B'       # 深板岩黑 (微带传输线 TL)
C_NODE_NET = '#BE123C'      # 典雅暗深红 (网络节点 N)
C_LINE = '#334155'          # 稳重深灰走线
C_TEXT = '#0F172A'          # 标注文档黑
C_ACCENT_BLUE = '#1D4ED8'   # 演化导向皇家蓝
C_SEED_GOLD = '#D97706'     # 幼苗免死保护金
C_SUCCESS_GREEN = '#15803D' # 成熟收敛翠绿

def draw_fig02c2_seedling_protection():
    fig, ax = plt.subplots(figsize=(5.6, 5.2), dpi=300)
    fig.subplots_adjust(left=0.03, right=0.97, top=0.97, bottom=0.03)
    ax.set_xlim(0, 5.6)
    ax.set_ylim(0, 5.2)
    ax.axis('off')

    # 背景纯白与微细边框
    ax.add_patch(patches.Rectangle((0, 0), 5.6, 5.2, facecolor='#FFFFFF', edgecolor='none', zorder=0))
    ax.add_patch(patches.FancyBboxPatch((0.12, 0.12), 5.36, 4.96, boxstyle="Round,pad=0.04,rounding_size=0.12",
                                        facecolor='#FAFAFA', edgecolor='#E2E8F0', lw=1.0, zorder=1))

    # 子图标题 (右图：本文解法 - 幼苗免死保护与拉马克微调)
    ax.text(0.32, 4.88, "(b) 本文机制：幼苗免死保护与充分谐振微调\n    (Proposed: Seedling Protection & Lamarckian Tuning)", 
            fontsize=8.6, fontweight='bold', color=C_TEXT, va='top', zorder=10)

    # --------------------------------------------------------------------------
    # 上部：新分支诞生 (Age ≤ 2代)，笼罩金黄色免死护盾
    # --------------------------------------------------------------------------
    y_top = 3.30
    node_r = 0.20

    ax.text(0.32, 4.35, "阶段 1 (Age ≤ 2代)：笼罩免疫免死护盾", fontsize=7.6, fontweight='bold', color='#475569', zorder=10)

    xs = [0.8, 1.4, 2.0, 2.6, 3.2]
    n1 = (xs[0], y_top)
    tl1 = (xs[1], y_top)
    n2 = (xs[2], y_top)
    tl2 = (xs[3], y_top)
    n3 = (xs[4], y_top)

    # 垂直新支节 (带金色免死护盾)
    tls_seed = (xs[2], y_top + 0.40)
    n4 = (xs[2], y_top + 0.80)

    # 连线
    ax.plot([n1[0], n3[0]], [y_top, y_top], color=C_LINE, lw=2.0, zorder=2)
    ax.plot([n2[0], n4[0]], [n2[1], n4[1]], color=C_LINE, lw=2.0, zorder=2)

    # 金黄色免死免疫护盾
    shield_box = patches.FancyBboxPatch((xs[2] - 0.36, y_top + 0.18), 0.72, 0.82, boxstyle="Round,pad=0.04,rounding_size=0.08",
                                        facecolor='#FEF9C3', edgecolor='#EAB308', ls='-', lw=1.5, zorder=1)
    ax.add_patch(shield_box)

    # 绘制主节点
    for pos, lbl in [(n1, 'N1'), (n2, 'N2'), (n3, 'N3'), (n4, 'N4')]:
        ax.add_patch(patches.Circle(pos, node_r, facecolor=C_NODE_NET, edgecolor='#9F1239', lw=1.1, zorder=4))
        ax.text(pos[0], pos[1], lbl, fontsize=7.0, fontweight='bold', color='#FFFFFF', ha='center', va='center', zorder=5)

    for pos, lbl in [(tl1, 'TL1'), (tl2, 'TL2')]:
        ax.add_patch(patches.Circle(pos, node_r, facecolor=C_NODE_TL, edgecolor='#0F172A', lw=1.1, zorder=4))
        ax.text(pos[0], pos[1], lbl, fontsize=6.5, fontweight='bold', color='#FFFFFF', ha='center', va='center', zorder=5)

    # 幼苗节点 (金色高亮)
    ax.add_patch(patches.Circle(tls_seed, node_r, facecolor='#451A03', edgecolor='#F59E0B', lw=1.4, zorder=4))
    ax.text(tls_seed[0], tls_seed[1], 'TL_seed', fontsize=5.8, fontweight='bold', color='#FEF08A', ha='center', va='center', zorder=5)

    # 护盾文字卡片 (右侧展开)
    ax.add_patch(patches.FancyBboxPatch((3.55, y_top + 0.05), 1.72, 0.82, boxstyle="Round,pad=0.03,rounding_size=0.08",
                                        facecolor='#FEFCE8', edgecolor='#FACC15', lw=1.0, zorder=6))
    ax.text(4.41, y_top + 0.46, "[绝对免死金牌]\n豁免剪除 P_prune ≡ 0\n为参数自愈保留窗口", 
            fontsize=6.8, color='#A16207', fontweight='bold', ha='center', va='center', zorder=10)

    # --------------------------------------------------------------------------
    # 中部：拉马克参数微调指示大箭头
    # --------------------------------------------------------------------------
    ax.annotate('', xy=(2.0, 2.30), xytext=(2.0, 2.88),
                arrowprops=dict(arrowstyle='-|> ,head_width=0.38,head_length=0.55', 
                                color=C_ACCENT_BLUE, lw=2.2, mutation_scale=12))

    ax.text(2.35, 2.68, "内层拉马克极速微调介入", fontsize=8.0, fontweight='bold', color=C_ACCENT_BLUE, ha='left', va='center', zorder=10)
    ax.text(2.35, 2.45, "极速解析调谐谐波陷阱电长度", fontsize=7.2, color='#2563EB', ha='left', va='center', zorder=10)

    # --------------------------------------------------------------------------
    # 下部：支节成熟收敛 (Age > 2代)，护盾褪去成为谐波陷阱
    # --------------------------------------------------------------------------
    y_bot = 0.85
    ax.text(0.32, 2.05, "阶段 2 (Age > 2代)：护盾褪去，成长为高性能谐波陷阱", fontsize=7.6, fontweight='bold', color='#475569', zorder=10)

    n1_b = (xs[0], y_bot)
    tl1_b = (xs[1], y_bot)
    n2_b = (xs[2], y_bot)
    tl2_b = (xs[3], y_bot)
    n3_b = (xs[4], y_bot)

    # 成熟支节 (TL_trap)
    tls_trap = (xs[2], y_bot + 0.40)
    n4_b = (xs[2], y_bot + 0.80)

    ax.plot([n1_b[0], n3_b[0]], [y_bot, y_bot], color=C_LINE, lw=2.0, zorder=2)
    ax.plot([n2_b[0], n4_b[0]], [n2_b[1], n4_b[1]], color=C_LINE, lw=2.0, zorder=2)

    for pos, lbl in [(n1_b, 'N1'), (n2_b, 'N2'), (n3_b, 'N3'), (n4_b, 'N4')]:
        ax.add_patch(patches.Circle(pos, node_r, facecolor=C_NODE_NET, edgecolor='#9F1239', lw=1.1, zorder=4))
        ax.text(pos[0], pos[1], lbl, fontsize=7.0, fontweight='bold', color='#FFFFFF', ha='center', va='center', zorder=5)

    for pos, lbl in [(tl1_b, 'TL1'), (tl2_b, 'TL2')]:
        ax.add_patch(patches.Circle(pos, node_r, facecolor=C_NODE_TL, edgecolor='#0F172A', lw=1.1, zorder=4))
        ax.text(pos[0], pos[1], lbl, fontsize=6.5, fontweight='bold', color='#FFFFFF', ha='center', va='center', zorder=5)

    # 成熟谐波陷阱节点 (深板岩黑 + 翠绿边框)
    ax.add_patch(patches.Circle(tls_trap, node_r, facecolor=C_NODE_TL, edgecolor=C_SUCCESS_GREEN, lw=1.5, zorder=4))
    ax.text(tls_trap[0], tls_trap[1], 'TL_trap', fontsize=5.8, fontweight='bold', color='#86EFAC', ha='center', va='center', zorder=5)

    # 成功收获卡片 (右侧展开)
    ax.add_patch(patches.FancyBboxPatch((3.55, y_bot - 0.28), 1.72, 0.62, boxstyle="Round,pad=0.03,rounding_size=0.08",
                                        facecolor='#DCFCE7', edgecolor='#22C55E', lw=1.2, zorder=6))
    ax.text(4.41, y_bot + 0.03, "[成熟收敛] 锁死2f0谐波\n有效抑制漏极瞬态交叠耗散", 
            fontsize=6.8, color='#14532D', fontweight='bold', ha='center', va='center', zorder=10)

    png_path = OUT_DIR / "Fig02c2_Seedling_Protection.png"
    pdf_path = OUT_DIR / "Fig02c2_Seedling_Protection.pdf"
    plt.savefig(png_path, dpi=300, bbox_inches='tight')
    plt.savefig(pdf_path, dpi=300, bbox_inches='tight')
    plt.close()
    print(f"[SUCCESS] Fig02c2 (幼苗保护创新) 生成完毕: {png_path}")

if __name__ == '__main__':
    draw_fig02c2_seedling_protection()
