# -*- coding: utf-8 -*-
"""
Figure 1c (Fig02c) Generator: Bias Choke Adaptive Growth (偏置低通扼流自适应生长算子)
IEEE Transactions on Microwave Theory and Techniques 标准单栏排版 (左 a 右 b)
彻底解决粘连与排版瑕疵：
1. 二部图采用标准解耦结构：N1 -> TL_b -> P3 (VDD)，侧向支路 P3 -> C_bp -> GND；
2. 垂直距离拉大至 0.85，横向圆心距拉开至 0.85，线段与圆圈极其通透；
3. 导向箭头：左侧 (a) 箭头精确放置在 x=2.1 中央开阔带；右侧 (b) 箭头精确放置在 x=2.8 独立开阔带，绝不与 GND/电容发生任何冲突；
4. 绝对正圆锁定。
Author: 柳锐凯 (Ruikai Liu)
"""
import os
import shutil
from pathlib import Path
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
import matplotlib.patches as patches

plt.rcParams['font.sans-serif'] = ['Microsoft YaHei', 'Arial', 'DejaVu Sans']
plt.rcParams['mathtext.fontset'] = 'cm'
plt.rcParams['axes.unicode_minus'] = False

OUT_DIR = Path(r"d:\study\research\project\HFSS\Growable_Irregular_Network\tools\figure_sources\methodology\Fig02_Growth_Pruning")
OUT_DIR.mkdir(parents=True, exist_ok=True)
ZH_FIG_DIR = Path(r"d:\study\research\project\HFSS\Growable_Irregular_Network\paper_draft\zh\figures")
PAPER_FIG_DIR = Path(r"d:\study\research\project\HFSS\Growable_Irregular_Network\paper_draft\figures")

# 顶刊经典微波配色
C_NODE_TL = '#1E293B'       # 深板岩黑 (元件节点 TL)
C_NODE_NET = '#BE123C'      # 典雅暗深红 (网络连接节点 N)
C_NODE_CAP = '#C2410C'      # 经典深橙 (电容元件 C)
C_LINE = '#334155'          # 稳重深灰走线
C_TEXT = '#0F172A'          # 正文字体深黑
C_ACCENT_BLUE = '#1D4ED8'   # 导向蓝
C_COPPER = '#D97706'        # 质感覆铜琥珀金
C_COPPER_NEW = '#F59E0B'    # 新生微带亮琥珀金
C_COPPER_EDGE = '#78350F'   # 覆铜边界暗金

def draw_fig02c_bias_growth():
    # 左右并排，尺寸 3.8 x 3.0 英寸，纵向高度充分舒展以彻底消除粘连感
    fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(3.8, 3.0), dpi=300)
    fig.subplots_adjust(left=0.03, right=0.97, top=0.94, bottom=0.06, wspace=0.18)

    # =========================================================================
    # 左侧 (a): 拓扑图论域 (Circuit-Graph Domain)
    # =========================================================================
    ax1.set_xlim(0, 4.4)
    ax1.set_ylim(0, 3.6)
    ax1.set_aspect('equal', adjustable='box')
    ax1.axis('off')

    ax1.text(0.1, 3.45, "(a)", fontsize=10.0, fontweight='bold', color=C_TEXT, va='top', ha='left')

    r = 0.22  # 标准节点半径 (锁定绝对正圆)

    # ----------------- 生长前 (Before: 水平主干) -----------------
    y_before = 3.10
    xs_b = [0.65, 2.05, 3.45]
    ax1.plot([xs_b[0], xs_b[-1]], [y_before, y_before], color=C_LINE, lw=1.8, zorder=2)
    # N1
    ax1.add_patch(patches.Circle((xs_b[0], y_before), r, facecolor=C_NODE_NET, edgecolor='#9F1239', lw=1.1, zorder=4))
    ax1.text(xs_b[0], y_before, 'N1', fontsize=6.8, fontweight='bold', color='#FFFFFF', ha='center', va='center', zorder=5)
    # TL1
    ax1.add_patch(patches.Circle((xs_b[1], y_before), r, facecolor=C_NODE_TL, edgecolor='#0F172A', lw=1.1, zorder=4))
    ax1.text(xs_b[1], y_before, 'TL1', fontsize=5.6, fontweight='bold', color='#FFFFFF', ha='center', va='center', zorder=5)
    # N2
    ax1.add_patch(patches.Circle((xs_b[2], y_before), r, facecolor=C_NODE_NET, edgecolor='#9F1239', lw=1.1, zorder=4))
    ax1.text(xs_b[2], y_before, 'N2', fontsize=6.8, fontweight='bold', color='#FFFFFF', ha='center', va='center', zorder=5)

    # ----------------- 演进导向箭头 -----------------
    # 精确放置在右侧独立开阔通道 x=2.95，四周完全无遮挡
    ax1.annotate('', xy=(2.95, 1.35), xytext=(2.95, 2.30),
                 arrowprops=dict(arrowstyle='-|> ,head_width=0.32,head_length=0.45', color=C_ACCENT_BLUE, lw=1.8))

    # ----------------- 生长后 (After: 主干保留 + 偏置低通支路) -----------------
    # 彻底舒展的坐标架构：
    # 主干底部: y_after = 0.50
    # 垂直扼流线 TL_b: y = 1.35 (距 N1 达 0.85，中间连接导线长度 0.41)
    # 供电端口 P3: y = 2.20 (距 TL_b 达 0.85，距 Before N1 达 0.90，纵向呼吸感极其通透)
    # 滤波电容 C_bp: x = 1.50, y = 2.20 (横向距 P3 达 0.85，中间导线长 0.43)
    # 接地端 GND: x = 2.25, y = 2.20 (距 C_bp 达 0.75，距导向箭头 x=2.95 达 0.70，彻底根除一切粘连)
    y_after = 0.50
    y_tl_b = 1.35
    y_p3 = 2.20
    x_c = 0.65
    x_cbp = 1.50
    x_gnd = 2.25

    # 主干连线
    ax1.plot([xs_b[0], xs_b[-1]], [y_after, y_after], color=C_LINE, lw=1.8, zorder=2)
    # 垂直偏置走线 (N1 -> TL_b -> P3)
    ax1.plot([x_c, x_c], [y_after, y_p3], color=C_LINE, lw=1.8, zorder=2)
    # 水平旁路走线 (P3 -> C_bp -> GND)
    ax1.plot([x_c, x_gnd], [y_p3, y_p3], color=C_LINE, lw=1.8, zorder=2)

    # 主干节点
    ax1.add_patch(patches.Circle((x_c, y_after), r, facecolor=C_NODE_NET, edgecolor='#9F1239', lw=1.1, zorder=4))
    ax1.text(x_c, y_after, 'N1', fontsize=6.8, fontweight='bold', color='#FFFFFF', ha='center', va='center', zorder=5)

    ax1.add_patch(patches.Circle((xs_b[1], y_after), r, facecolor=C_NODE_TL, edgecolor='#0F172A', lw=1.1, zorder=4))
    ax1.text(xs_b[1], y_after, 'TL1', fontsize=5.6, fontweight='bold', color='#FFFFFF', ha='center', va='center', zorder=5)

    ax1.add_patch(patches.Circle((xs_b[2], y_after), r, facecolor=C_NODE_NET, edgecolor='#9F1239', lw=1.1, zorder=4))
    ax1.text(xs_b[2], y_after, 'N2', fontsize=6.8, fontweight='bold', color='#FFFFFF', ha='center', va='center', zorder=5)

    # 偏置支路节点
    # 1. 垂直高阻扼流线 TL_b
    ax1.add_patch(patches.Circle((x_c, y_tl_b), r, facecolor=C_COPPER_NEW, edgecolor=C_COPPER_EDGE, lw=1.3, zorder=4))
    ax1.text(x_c, y_tl_b, r'$\mathrm{TL}_b$', fontsize=5.4, fontweight='bold', color='#FFFFFF', ha='center', va='center', zorder=5)

    # 2. 直流供电端口 P3 (VDD)
    ax1.add_patch(patches.Circle((x_c, y_p3), r, facecolor=C_NODE_NET, edgecolor='#9F1239', lw=1.1, zorder=4))
    ax1.text(x_c, y_p3, 'P3', fontsize=6.8, fontweight='bold', color='#FFFFFF', ha='center', va='center', zorder=5)

    # 3. 旁路滤波电容 C_bp
    r_cap = 0.20
    ax1.add_patch(patches.Circle((x_cbp, y_p3), r_cap, facecolor=C_NODE_CAP, edgecolor='#9A3412', lw=1.1, zorder=4))
    ax1.text(x_cbp, y_p3, r'$C_{\mathrm{bp}}$', fontsize=5.2, fontweight='bold', color='#FFFFFF', ha='center', va='center', zorder=5)

    # 4. 接地终端 GND (稳重深板岩灰，杜绝与蓝色导向箭头视觉混淆)
    r_gnd = 0.18
    ax1.add_patch(patches.Circle((x_gnd, y_p3), r_gnd, facecolor='#334155', edgecolor='#0F172A', lw=1.1, zorder=4))
    ax1.text(x_gnd, y_p3, 'GND', fontsize=5.0, fontweight='bold', color='#FFFFFF', ha='center', va='center', zorder=5)

    # =========================================================================
    # 右侧 (b): 物理微带域 (Physical Layout Domain)
    # =========================================================================
    ax2.set_xlim(0, 4.4)
    ax2.set_ylim(0, 3.6)
    ax2.set_aspect('equal', adjustable='box')
    ax2.axis('off')

    ax2.text(0.1, 3.45, "(b)", fontsize=10.0, fontweight='bold', color=C_TEXT, va='top', ha='left')

    # ----------------- 生长前 (Before: 水平主干) -----------------
    y_m_before = 3.10
    l_m1 = 2.80
    w_m1 = 0.44
    x_m1 = 0.65
    ax2.add_patch(patches.Rectangle((x_m1, y_m_before - w_m1/2), l_m1, w_m1,
                                    facecolor=C_COPPER, edgecolor=C_COPPER_EDGE, lw=1.2, zorder=3))
    ax2.text(x_m1 + l_m1/2, y_m_before, r'$\mathrm{TL}_1$',
             fontsize=7.8, fontweight='bold', color='#FFFFFF', ha='center', va='center', zorder=5)

    # ----------------- 演进导向箭头 -----------------
    # 与 (a) 保持完全对称的 x=2.95
    ax2.annotate('', xy=(2.95, 1.35), xytext=(2.95, 2.30),
                 arrowprops=dict(arrowstyle='-|> ,head_width=0.32,head_length=0.45', color=C_ACCENT_BLUE, lw=1.8))

    # ----------------- 生长后 (After: 主干 + 偏置线 + 阶梯 + 电容焊盘 + 过孔) -----------------
    y_m_after = 0.50
    # 主干
    ax2.add_patch(patches.Rectangle((x_m1, y_m_after - w_m1/2), l_m1, w_m1,
                                    facecolor=C_COPPER, edgecolor=C_COPPER_EDGE, lw=1.2, zorder=3))
    ax2.text(x_m1 + l_m1/2, y_m_after, r'$\mathrm{TL}_1$',
             fontsize=7.8, fontweight='bold', color='#FFFFFF', ha='center', va='center', zorder=5)

    # 垂直高阻扼流线 TL_b1 (细线，高阻抗)
    w_b1 = 0.16
    l_b1 = 1.15
    x_b1 = x_m1 + 0.12
    y_b1 = y_m_after + w_m1/2
    ax2.add_patch(patches.Rectangle((x_b1, y_b1), w_b1, l_b1,
                                    facecolor=C_COPPER_NEW, edgecolor=C_COPPER_EDGE, lw=1.2, zorder=4))

    # 水平低阻阶梯变换段 TL_b2 (宽线，低阻抗)
    w_b2 = 0.36
    l_b2 = 0.95
    x_b2 = x_b1
    y_b2 = y_b1 + l_b1
    ax2.add_patch(patches.Rectangle((x_b2, y_b2), l_b2, w_b2,
                                    facecolor=C_COPPER_NEW, edgecolor=C_COPPER_EDGE, lw=1.2, zorder=4))

    # 旁路滤波电容 C_bp 焊盘
    x_cap = x_b2 + l_b2
    y_cap = y_b2
    w_cap = 0.44
    h_cap = 0.44
    ax2.add_patch(patches.Rectangle((x_cap, y_cap - 0.04), w_cap, h_cap,
                                    facecolor='#E2E8F0', edgecolor='#64748B', lw=1.1, zorder=4))
    ax2.text(x_cap + w_cap/2, y_cap + h_cap/2 - 0.04, r'$C_{\mathrm{bp}}$',
             fontsize=6.0, fontweight='bold', color='#1E293B', ha='center', va='center', zorder=6)

    # 接地金属过孔 Via (放置在焊盘下侧接地过孔)
    r_via = 0.12
    x_via = x_cap + w_cap/2
    y_via = y_cap - 0.28
    # 过孔引线
    ax2.plot([x_via, x_via], [y_cap - 0.04, y_via], color='#64748B', lw=1.2, zorder=3)
    ax2.add_patch(patches.Circle((x_via, y_via), r_via, facecolor='#334155', edgecolor='#0F172A', lw=1.1, zorder=5))

    # 保存
    png_path = OUT_DIR / "Fig02c_Bias_Choke_Growth.png"
    pdf_path = OUT_DIR / "Fig02c_Bias_Choke_Growth.pdf"
    plt.savefig(png_path, dpi=300, bbox_inches='tight')
    plt.savefig(pdf_path, bbox_inches='tight')
    plt.close()

    shutil.copy2(png_path, ZH_FIG_DIR / "Fig02c_Bias_Choke_Growth.png")
    shutil.copy2(png_path, PAPER_FIG_DIR / "Fig02c_Bias_Choke_Growth.png")
    print(f"Fig02c generated successfully: {png_path}")

if __name__ == '__main__':
    draw_fig02c_bias_growth()
