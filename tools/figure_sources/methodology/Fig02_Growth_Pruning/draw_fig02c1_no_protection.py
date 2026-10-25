# -*- coding: utf-8 -*-
"""
Figure 2c1 Generator: Conventional Baseline without Protection (Premature Elimination)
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
C_ALERT_RED = '#DC2626'     # 贪婪淘汰警示红
C_MUTED_GRAY = '#94A3B8'    # 夭折虚线灰

def draw_fig02c1_no_protection():
    fig, ax = plt.subplots(figsize=(5.6, 5.2), dpi=300)
    fig.subplots_adjust(left=0.03, right=0.97, top=0.97, bottom=0.03)
    ax.set_xlim(0, 5.6)
    ax.set_ylim(0, 5.2)
    ax.axis('off')

    # 背景纯白与微细边框
    ax.add_patch(patches.Rectangle((0, 0), 5.6, 5.2, facecolor='#FFFFFF', edgecolor='none', zorder=0))
    ax.add_patch(patches.FancyBboxPatch((0.12, 0.12), 5.36, 4.96, boxstyle="Round,pad=0.04,rounding_size=0.12",
                                        facecolor='#FAFAFA', edgecolor='#E2E8F0', lw=1.0, zorder=1))

    # 子图标题 (左图：立靶子 - 传统无保护贪婪淘汰)
    ax.text(0.32, 4.88, "(a) 传统演化：无幼苗保护机制的贪婪淘汰\n    (Conventional GA: Premature Elimination without Protection)", 
            fontsize=8.6, fontweight='bold', color=C_TEXT, va='top', zorder=10)

    # --------------------------------------------------------------------------
    # 上部：新分支诞生 (Age = 0)，但无任何免死保护
    # --------------------------------------------------------------------------
    y_top = 3.30
    node_r = 0.20

    ax.text(0.32, 4.35, "阶段 1 (Age = 0代)：新支节萌生 (尚未谐振微调)", fontsize=7.6, fontweight='bold', color='#475569', zorder=10)

    xs = [0.8, 1.4, 2.0, 2.6, 3.2]
    n1 = (xs[0], y_top)
    tl1 = (xs[1], y_top)
    n2 = (xs[2], y_top)
    tl2 = (xs[3], y_top)
    n3 = (xs[4], y_top)

    # 垂直新支节 (附着于 N2)
    tls = (xs[2], y_top + 0.40)
    n4 = (xs[2], y_top + 0.80)

    # 绘制连接线
    ax.plot([n1[0], n3[0]], [y_top, y_top], color=C_LINE, lw=2.0, zorder=2)
    ax.plot([n2[0], n4[0]], [n2[1], n4[1]], color=C_LINE, lw=2.0, zorder=2)

    # 绘制主节点
    for pos, lbl in [(n1, 'N1'), (n2, 'N2'), (n3, 'N3'), (n4, 'N4')]:
        ax.add_patch(patches.Circle(pos, node_r, facecolor=C_NODE_NET, edgecolor='#9F1239', lw=1.1, zorder=4))
        ax.text(pos[0], pos[1], lbl, fontsize=7.0, fontweight='bold', color='#FFFFFF', ha='center', va='center', zorder=5)

    for pos, lbl in [(tl1, 'TL1'), (tl2, 'TL2'), (tls, 'TL_new')]:
        ax.add_patch(patches.Circle(pos, node_r, facecolor=C_NODE_TL, edgecolor='#0F172A', lw=1.1, zorder=4))
        ax.text(pos[0], pos[1], lbl, fontsize=6.2, fontweight='bold', color='#FFFFFF', ha='center', va='center', zorder=5)

    # 缺陷说明卡片 (右侧展开)
    ax.add_patch(patches.FancyBboxPatch((3.55, y_top + 0.05), 1.72, 0.82, boxstyle="Round,pad=0.03,rounding_size=0.08",
                                        facecolor='#FFF1F2', edgecolor='#FDA4AF', lw=1.0, zorder=6))
    ax.text(4.41, y_top + 0.46, "[无免死保护]\n尺寸偏离失谐\n能流灵敏度未显现", 
            fontsize=6.8, color='#BE123C', fontweight='bold', ha='center', va='center', zorder=10)

    # --------------------------------------------------------------------------
    # 中部：贪婪扼杀演化指示大箭头
    # --------------------------------------------------------------------------
    ax.annotate('', xy=(2.0, 2.30), xytext=(2.0, 2.88),
                arrowprops=dict(arrowstyle='-|> ,head_width=0.38,head_length=0.55', 
                                color=C_ALERT_RED, lw=2.2, mutation_scale=12))

    ax.text(2.35, 2.68, "传统贪婪算法无耐心", fontsize=8.0, fontweight='bold', color=C_ALERT_RED, ha='left', va='center', zorder=10)
    ax.text(2.35, 2.45, "未等参数自愈即判定为无效支节切除", fontsize=7.2, color='#DC2626', ha='left', va='center', zorder=10)

    # --------------------------------------------------------------------------
    # 下部：支节夭折被剪除 (Age = 1)，退化回原样
    # --------------------------------------------------------------------------
    y_bot = 0.85
    ax.text(0.32, 2.05, "阶段 2 (Age = 1代)：新生支节惨遭早熟扼杀", fontsize=7.6, fontweight='bold', color='#475569', zorder=10)

    n1_b = (xs[0], y_bot)
    tl1_b = (xs[1], y_bot)
    n2_b = (xs[2], y_bot)
    tl2_b = (xs[3], y_bot)
    n3_b = (xs[4], y_bot)

    ax.plot([n1_b[0], n3_b[0]], [y_bot, y_bot], color=C_LINE, lw=2.0, zorder=2)

    # 被剪除的虚线残影
    ax.plot([xs[2], xs[2]], [y_bot, y_bot + 0.45], color=C_MUTED_GRAY, lw=1.5, ls='--', zorder=2)
    ax.add_patch(patches.Circle((xs[2], y_bot + 0.45), 0.11, facecolor='none', edgecolor=C_MUTED_GRAY, lw=1.2, ls='--', zorder=3))

    for pos, lbl in [(n1_b, 'N1'), (n2_b, 'N2'), (n3_b, 'N3')]:
        ax.add_patch(patches.Circle(pos, node_r, facecolor=C_NODE_NET, edgecolor='#9F1239', lw=1.1, zorder=4))
        ax.text(pos[0], pos[1], lbl, fontsize=7.0, fontweight='bold', color='#FFFFFF', ha='center', va='center', zorder=5)

    for pos, lbl in [(tl1_b, 'TL1'), (tl2_b, 'TL2')]:
        ax.add_patch(patches.Circle(pos, node_r, facecolor=C_NODE_TL, edgecolor='#0F172A', lw=1.1, zorder=4))
        ax.text(pos[0], pos[1], lbl, fontsize=6.5, fontweight='bold', color='#FFFFFF', ha='center', va='center', zorder=5)

    # 警告卡片
    ax.add_patch(patches.FancyBboxPatch((3.55, y_bot - 0.28), 1.72, 0.62, boxstyle="Round,pad=0.03,rounding_size=0.08",
                                        facecolor='#FEE2E2', edgecolor='#EF4444', lw=1.2, zorder=6))
    ax.text(4.41, y_bot + 0.03, "[早熟夭折] 优质支节扼杀\n拓扑退化陷入局部极值", 
            fontsize=6.8, color='#991B1B', fontweight='bold', ha='center', va='center', zorder=10)

    png_path = OUT_DIR / "Fig02c1_No_Protection.png"
    pdf_path = OUT_DIR / "Fig02c1_No_Protection.pdf"
    plt.savefig(png_path, dpi=300, bbox_inches='tight')
    plt.savefig(pdf_path, dpi=300, bbox_inches='tight')
    plt.close()
    print(f"[SUCCESS] Fig02c1 (无保护基准) 生成完毕: {png_path}")

if __name__ == '__main__':
    draw_fig02c1_no_protection()
