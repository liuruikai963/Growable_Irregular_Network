# -*- coding: utf-8 -*-
"""
Figure 2b2 Generator: Physical Microstrip Layout Pruning (Layout Domain)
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

# 顶刊经典微带覆铜配色 (低饱和典雅铜金色 + 沉稳深蓝尺寸标注)
C_COPPER = '#D97706'        # 质感覆铜琥珀金
C_COPPER_EDGE = '#78350F'   # 覆铜边界暗金
C_BRACKET = '#0369A1'       # 尺寸标注沉稳蔚蓝
C_TEXT = '#0F172A'          # 正文字体深黑
C_ACCENT_BLUE = '#1D4ED8'   # 演化导向皇家蓝
C_PRUNE_ALERT = '#BE123C'   # 剪枝预警深红

def draw_bracket_h(ax, x1, x2, y, h=0.06, tick=0.04, label='', text_offset=0.10, color=C_BRACKET, lw=1.1):
    xm = (x1 + x2) / 2.0
    xs = [x1, x1, xm, x2, x2]
    ys = [y - h, y, y + tick, y, y - h]
    ax.plot(xs, ys, color=color, lw=lw, solid_capstyle='round', zorder=10)
    if label:
        ax.text(xm, y + tick + text_offset, label, fontsize=7.5, fontweight='bold', color=C_TEXT, ha='center', va='bottom', zorder=11)

def draw_bracket_v(ax, y1, y2, x, w=0.06, tick=0.04, label='', text_offset=0.10, side='left', color=C_BRACKET, lw=1.1):
    ym = (y1 + y2) / 2.0
    if side == 'left':
        xs = [x + w, x, x - tick, x, x + w]
        ys = [y2, y2, ym, y1, y1]
        ax.plot(xs, ys, color=color, lw=lw, solid_capstyle='round', zorder=10)
        if label:
            ax.text(x - tick - text_offset, ym, label, fontsize=7.5, fontweight='bold', color=C_TEXT, ha='right', va='center', zorder=11)
    else:
        xs = [x - w, x, x + tick, x, x - w]
        ys = [y2, y2, ym, y1, y1]
        ax.plot(xs, ys, color=color, lw=lw, solid_capstyle='round', zorder=10)
        if label:
            ax.text(x + tick + text_offset, ym, label, fontsize=7.5, fontweight='bold', color=C_TEXT, ha='left', va='center', zorder=11)

def draw_fig02b_layout():
    fig, ax = plt.subplots(figsize=(6.0, 4.8), dpi=300)
    fig.subplots_adjust(left=0.04, right=0.96, top=0.94, bottom=0.04)
    ax.set_xlim(0, 6.0)
    ax.set_ylim(0, 4.8)
    ax.axis('off')

    # 背景纯白
    ax.add_patch(patches.Rectangle((0, 0), 6.0, 4.8, facecolor='#FFFFFF', edgecolor='none', zorder=0))

    # 外围极细微学术卡片框
    ax.add_patch(patches.FancyBboxPatch((0.15, 0.15), 5.7, 4.5, boxstyle="Round,pad=0.05,rounding_size=0.15",
                                        facecolor='#FAFAFA', edgecolor='#E2E8F0', lw=1.0, zorder=1))

    # 子图标题 (全中文为主，英文为辅)
    ax.text(0.35, 4.48, "(b) 版图物理域：近零能流死区支节剔除\n    (Physical Elimination of Near-Zero Current Stub)", 
            fontsize=9.2, fontweight='bold', color=C_TEXT, va='top', zorder=10)

    # --------------------------------------------------------------------------
    # 上部：修剪前带有死区开路微带支节 (y = 2.70)
    # --------------------------------------------------------------------------
    y_top = 2.70
    ax.text(0.35, 3.86, "修剪前：含有未调谐开路寄生微带 (T型交汇)", fontsize=8.0, fontweight='bold', color='#475569', zorder=10)

    x_s = 0.85
    w_main = 0.55
    l1 = 1.9
    l2 = 1.9

    # 主干微带 TL1 & TL2
    ax.add_patch(patches.Rectangle((x_s, y_top - w_main/2.0), l1, w_main, facecolor=C_COPPER, edgecolor=C_COPPER_EDGE, lw=1.2, zorder=3))
    ax.add_patch(patches.Rectangle((x_s + l1, y_top - w_main/2.0), l2, w_main, facecolor=C_COPPER, edgecolor=C_COPPER_EDGE, lw=1.2, zorder=3))

    # 垂直开路支节 (TLs) - 适当缩短高度避免撞到副标题
    w_s = 0.40
    l_s = 0.75
    x_mid = x_s + l1
    ax.add_patch(patches.Rectangle((x_mid - w_s/2.0, y_top + w_main/2.0), w_s, l_s, facecolor=C_COPPER, edgecolor=C_COPPER_EDGE, lw=1.2, zorder=3))

    # 中心对称虚线
    ax.plot([x_s, x_s + l1 + l2], [y_top, y_top], color='#FFFFFF', lw=0.9, ls=':', zorder=4)
    ax.plot([x_mid, x_mid], [y_top, y_top + w_main/2.0 + l_s], color='#FFFFFF', lw=0.9, ls=':', zorder=4)

    # 剪枝预警红虚线框
    ax.add_patch(patches.Rectangle((x_mid - w_s/2.0 - 0.06, y_top + w_main/2.0 - 0.02), w_s + 0.12, l_s + 0.08,
                                   facecolor='none', edgecolor=C_PRUNE_ALERT, ls='--', lw=1.6, zorder=6))
    ax.text(x_mid + w_s/2.0 + 0.16, y_top + w_main/2.0 + l_s/2.0, "[拟修剪死区支节]\n(传导能流比 ρe < 0.5%)", 
            fontsize=7.2, color=C_PRUNE_ALERT, fontweight='bold', ha='left', va='center', zorder=10)

    # 尺寸标注
    draw_bracket_h(ax, x1=x_s, x2=x_s + l1, y=y_top - w_main/2.0 - 0.08, h=0.06, tick=0.04, label=r'${\bf L_1}$')
    draw_bracket_h(ax, x1=x_s + l1, x2=x_s + l1 + l2, y=y_top - w_main/2.0 - 0.08, h=0.06, tick=0.04, label=r'${\bf L_2}$')
    draw_bracket_v(ax, y1=y_top - w_main/2.0, y2=y_top + w_main/2.0, x=x_s + l1 + l2 + 0.12, w=0.06, tick=0.04, label=r'${\bf W_0}$', side='right')
    draw_bracket_v(ax, y1=y_top + w_main/2.0, y2=y_top + w_main/2.0 + l_s, x=x_mid - w_s/2.0 - 0.08, w=0.06, tick=0.04, label=r'${\bf L_s}$', side='left')

    # --------------------------------------------------------------------------
    # 中间演化过渡箭头
    # --------------------------------------------------------------------------
    y_mid = 1.90
    ax.annotate('', xy=(2.75, 1.50), xytext=(2.75, 2.20),
                arrowprops=dict(arrowstyle='-|> ,head_width=0.4,head_length=0.6', 
                                color=C_ACCENT_BLUE, lw=2.2, mutation_scale=12))

    ax.text(3.00, y_mid + 0.12, "能流灵敏度定向修剪", fontsize=8.2, fontweight='bold', color=C_ACCENT_BLUE, ha='left', va='center', zorder=10)
    ax.text(3.00, y_mid - 0.12, "消除结寄生电容与直角倏逝模", fontsize=7.5, color='#3B82F6', ha='left', va='center', zorder=10)

    # --------------------------------------------------------------------------
    # 下部：修剪后平直连续微带主干 (y = 0.75)
    # --------------------------------------------------------------------------
    y_bot = 0.75
    ax.text(0.35, 1.35, "修剪后：恢复低插损平直主干通路 (结寄生完全消除)", fontsize=8.0, fontweight='bold', color='#475569', zorder=10)

    ax.add_patch(patches.Rectangle((x_s, y_bot - w_main/2.0), l1, w_main, facecolor=C_COPPER, edgecolor=C_COPPER_EDGE, lw=1.2, zorder=3))
    ax.add_patch(patches.Rectangle((x_s + l1, y_bot - w_main/2.0), l2, w_main, facecolor=C_COPPER, edgecolor=C_COPPER_EDGE, lw=1.2, zorder=3))
    ax.plot([x_s, x_s + l1 + l2], [y_bot, y_bot], color='#FFFFFF', lw=0.9, ls=':', zorder=4)

    draw_bracket_h(ax, x1=x_s, x2=x_s + l1, y=y_bot - w_main/2.0 - 0.08, h=0.06, tick=0.04, label=r'${\bf L_1}$')
    draw_bracket_h(ax, x1=x_s + l1, x2=x_s + l1 + l2, y=y_bot - w_main/2.0 - 0.08, h=0.06, tick=0.04, label=r'${\bf L_2}$')
    draw_bracket_v(ax, y1=y_bot - w_main/2.0, y2=y_bot + w_main/2.0, x=x_s + l1 + l2 + 0.12, w=0.06, tick=0.04, label=r'${\bf W_0}$', side='right')

    # 成功标注 (放在右侧空白处，彻底杜绝文字重叠)
    ax.text(x_s + l1 + l2 - 0.1, y_bot + w_main/2.0 + 0.22, "[传导损耗优化] 消除结寄生电容", 
            fontsize=7.2, color='#15803D', fontweight='bold', ha='right', zorder=10)

    png_path = OUT_DIR / "Fig02b2_Layout_Pruning.png"
    pdf_path = OUT_DIR / "Fig02b2_Layout_Pruning.pdf"
    plt.savefig(png_path, dpi=300, bbox_inches='tight')
    plt.savefig(pdf_path, dpi=300, bbox_inches='tight')
    plt.close()
    print(f"[SUCCESS] Fig02b2 生成完毕: {png_path}")

if __name__ == '__main__':
    draw_fig02b_layout()
