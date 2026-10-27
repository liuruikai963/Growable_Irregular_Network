# -*- coding: utf-8 -*-
"""
Figure 2: Three Core Physical Directional Growth Operators Stacked (三大核心物理定向生长算子垂直三联图)
IEEE Transactions / Letters 标准单栏排版 (宽度严格锁定 3.5 英寸 / 88.9 mm)
版本二十五重构要求：
1. 彻底解除 set_aspect('equal') 机械锁死，消除画布左右超 60% 死白虚空；
2. 紧贴微带外轮廓与二部图节点边界，大幅放大微带铜皮块与拓扑节点；
3. 左右分栏紧凑撑满单栏 3.5 英寸宽度，呈现顶刊高密度密实工科质感。

自上而下顺序严格对齐正文：
(a) 偏置低通扼流支路定向生成 (Bias Choke Adaptive Growth)
(b) 谐波与去电抗支路定向挂载 (Harmonic Stub Adaptive Mounting)
(c) 主干阻抗阶梯自由顺延 (Mainline Cascade Growth)
每一行左侧为【拓扑图论域 (二部图)】，右侧为【物理微带域 (版图)】
Author: 柳锐凯 (Ruikai Liu)
"""
import os
import shutil
from pathlib import Path
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
import matplotlib.patches as patches
from matplotlib.transforms import Affine2D

plt.rcParams['font.sans-serif'] = ['Microsoft YaHei', 'Arial', 'DejaVu Sans']
plt.rcParams['mathtext.fontset'] = 'cm'
plt.rcParams['axes.unicode_minus'] = False

OUT_DIR = Path(r"d:\study\research\project\HFSS\Growable_Irregular_Network\tools\figure_sources\methodology\Fig02_Growth_Pruning")
OUT_DIR.mkdir(parents=True, exist_ok=True)
ZH_FIG_DIR = Path(r"d:\study\research\project\HFSS\Growable_Irregular_Network\paper_draft\zh\figures")
ZH_FIG_DIR.mkdir(parents=True, exist_ok=True)
PAPER_FIG_DIR = Path(r"d:\study\research\project\HFSS\Growable_Irregular_Network\paper_draft\figures")
PAPER_FIG_DIR.mkdir(parents=True, exist_ok=True)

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


def draw_operator_schematic(ax, kind):
    """Local operator correspondence, not a scaled PCB or final network."""
    ax.set(xlim=(0,10),ylim=(0,10));ax.axis('off')
    title=ax.text(5,9.7,'电路原理图（局部示意）',fontsize=7.2,weight='bold',va='top',ha='center',color=C_TEXT)
    def center_group():
        transform=Affine2D().translate(1.8 if kind==0 else -.1,0)+ax.transData
        for artist in [*ax.lines,*ax.patches,*ax.texts]:
            if artist is not title and artist is not arrow:
                artist.set_transform(transform)
    def wire(points):
        ax.plot(*zip(*points),color=C_LINE,lw=1.2,zorder=2)
    def tl(x,y,name,vertical=False,height=.6):
        w,h=(.55,1.15) if vertical else (1.6,.6)
        if not vertical: h=height
        ax.add_patch(patches.Rectangle((x-w/2,y-h/2),w,h,fc='#FFF8E8',ec='#E28A22',lw=1.1,zorder=4))
        ax.text(x+.45 if vertical else x,y if vertical else y+.65,name,fontsize=6.3,
                ha='left' if vertical else 'center',va='center',color='#176CA4')
    def main(y,two=False,tee=False):
        if two:
            if tee:
                wire([(4.3,y),(4.55,y)]);wire([(5.45,y),(5.9,y)])
            else:
                wire([(4.3,y),(5.9,y)])
            tl(3.5,y,r'$\mathrm{TL}_1$',height=.77 if kind==2 else .6);tl(6.7,y,r'$\mathrm{TL}_2$',height=.36 if kind==2 else .42)
        else:
            center=3.5 if kind==2 else 3.4
            if tee: wire([(2.15,y),(center-.8,y)])
            tl(center,y,r'$\mathrm{TL}_1$',height=.77 if kind==2 else .6)
        if tee:
            x=5 if two else 1.7
            ax.add_patch(patches.Polygon([(x-.45,y-.17),(x+.45,y-.17),(x+.45,y+.17),
                (x+.15,y+.17),(x+.15,y+.5),(x-.15,y+.5),(x-.15,y+.17),(x-.45,y+.17)],
                fc='#EEF0FA',ec='#4B50B2',lw=1,zorder=5))
            ax.text(x,y-.6,'MTEE',fontsize=5.8,ha='center',color='#4B50B2')
            return x
    top,bottom=(7.5,1.8) if kind==2 else (8.2,1.4)
    main(top,two=False)
    arrow_x=5.2 if kind==0 else 3.4
    arrow_bottom,arrow_top=(4.5,5.55) if kind==2 else (6.25,7.3)
    arrow=ax.annotate('',xy=(arrow_x,arrow_bottom),xytext=(arrow_x,arrow_top),arrowprops=dict(arrowstyle='-|>',color=C_ACCENT_BLUE,lw=1.5,mutation_scale=9,shrinkA=0,shrinkB=0))
    if kind==2:
        main(bottom,two=True)
        center_group()
        return
    if kind==1:
        tl(3.4,bottom,r'$\mathrm{TL}_1$')
        wire([(4.2,bottom),(4.55,bottom)])
        x=5.0
        ax.add_patch(patches.Polygon([(x-.45,bottom-.17),(x+.45,bottom-.17),(x+.45,bottom+.17),
            (x+.15,bottom+.17),(x+.15,bottom+.5),(x-.15,bottom+.5),(x-.15,bottom+.17),(x-.45,bottom+.17)],
            fc='#EEF0FA',ec='#4B50B2',lw=1,zorder=5))
        ax.text(x,bottom-.6,'MTEE',fontsize=5.8,ha='center',color='#4B50B2')
    else:
        x=main(bottom,tee=True)
    wire([(x,bottom+.5),(x,2.925 if kind==1 else 5.5)])
    tl(x,3.5,r'$\mathrm{TL}_b$' if kind==0 else r'$\mathrm{TL}_s$',vertical=True)
    if kind==0:
        ax.plot(x,5.5,'o',mfc='white',mec='#8E24AA',ms=4)
        ax.text(x-.45,5.5,'P3',fontsize=6,ha='right',va='center',color='#8E24AA')
        wire([(x,5.5),(x+2.0,5.5),(x+2.0,5.05)])
        for y in (5.05,4.8):wire([(x+1.65,y),(x+2.35,y)])
        wire([(x+2.0,4.8),(x+2.0,4.45)])
        for dy,w in ((0,.4),(-.16,.27),(-.32,.13)):wire([(x+2.0-w,4.45+dy),(x+2.0+w,4.45+dy)])
        ax.text(x+2.6,4.95,r'$C_{\mathrm{bp}}$',fontsize=6,va='center',color='#176CA4')
    center_group()

def generate_stacked_fig02():
    # 3行2列，高度 4.8 英寸，宽度严格 3.5 英寸 (88.9 mm)，消除大面积空白
    fig, axes = plt.subplots(3, 2, figsize=(5.2, 7.3), dpi=300)
    fig.patch.set_facecolor('#FFFFFF')
    # 极紧凑边距，将内容推满四周边界
    fig.subplots_adjust(left=0.01, right=0.99, top=0.96, bottom=0.02, hspace=0.25, wspace=0.04)

    for r_idx in range(3):
        for c_idx in range(2):
            ax = axes[r_idx, c_idx]
            ax.set_facecolor('#FFFFFF')
            # 彻底去除 set_aspect('equal')，使用满屏坐标系
            ax.axis('off')

    # =========================================================================
    # 第一行: (a) 偏置低通扼流支路定向生成
    # =========================================================================
    ax_a1, ax_a2 = axes[0, 0], axes[0, 1]

    # --- 左侧 (a) 图论域 ---
    ax_a1.set_xlim(0, 10.0)
    ax_a1.set_ylim(0, 10.0)
    ax_a1.text(0.1, 9.7, "(a) 偏置扼流 (二部图)", fontsize=7.2, fontweight='bold', color=C_TEXT, va='top', ha='left')

    r_node = 0.58
    y_before_a = 8.2
    # 初始单线状态：N1 - TL1 - N2
    xs_a = [1.5, 5.0, 8.5]
    ax_a1.plot([xs_a[0], xs_a[-1]], [y_before_a, y_before_a], color=C_LINE, lw=1.8, zorder=2)
    ax_a1.add_patch(patches.Circle((xs_a[0], y_before_a), r_node, facecolor=C_NODE_NET, edgecolor='#9F1239', lw=1.1, zorder=4))
    ax_a1.text(xs_a[0], y_before_a, 'N1', fontsize=6.2, fontweight='bold', color='#FFFFFF', ha='center', va='center', zorder=5)
    ax_a1.add_patch(patches.Circle((xs_a[1], y_before_a), r_node, facecolor=C_NODE_TL, edgecolor='#0F172A', lw=1.1, zorder=4))
    ax_a1.text(xs_a[1], y_before_a, 'TL1', fontsize=5.2, fontweight='bold', color='#FFFFFF', ha='center', va='center', zorder=5)
    ax_a1.add_patch(patches.Circle((xs_a[2], y_before_a), r_node, facecolor=C_NODE_NET, edgecolor='#9F1239', lw=1.1, zorder=4))
    ax_a1.text(xs_a[2], y_before_a, 'N2', fontsize=6.2, fontweight='bold', color='#FFFFFF', ha='center', va='center', zorder=5)

    # 导向箭头 (短粗饱满)
    ax_a1.annotate('', xy=(5.0, 6.25), xytext=(5.0, 7.3),
                   arrowprops=dict(arrowstyle='-|>', color=C_ACCENT_BLUE, lw=1.5, mutation_scale=9, shrinkA=0, shrinkB=0))

    # 生长后状态
    y_after_a = 1.4
    y_tl_b = 3.45
    y_p3 = 5.5
    x_c = 1.5
    x_cbp = 3.7
    x_gnd = 5.8

    ax_a1.plot([xs_a[0], xs_a[-1]], [y_after_a, y_after_a], color=C_LINE, lw=1.8, zorder=2)
    ax_a1.plot([x_c, x_c], [y_after_a, y_p3], color=C_LINE, lw=1.8, zorder=2)
    ax_a1.plot([x_c, x_gnd], [y_p3, y_p3], color=C_LINE, lw=1.8, zorder=2)

    ax_a1.add_patch(patches.Circle((x_c, y_after_a), r_node, facecolor=C_NODE_NET, edgecolor='#9F1239', lw=1.1, zorder=4))
    ax_a1.text(x_c, y_after_a, 'N1', fontsize=6.2, fontweight='bold', color='#FFFFFF', ha='center', va='center', zorder=5)
    ax_a1.add_patch(patches.Circle((xs_a[1], y_after_a), r_node, facecolor=C_NODE_TL, edgecolor='#0F172A', lw=1.1, zorder=4))
    ax_a1.text(xs_a[1], y_after_a, 'TL1', fontsize=5.2, fontweight='bold', color='#FFFFFF', ha='center', va='center', zorder=5)
    ax_a1.add_patch(patches.Circle((xs_a[2], y_after_a), r_node, facecolor=C_NODE_NET, edgecolor='#9F1239', lw=1.1, zorder=4))
    ax_a1.text(xs_a[2], y_after_a, 'N2', fontsize=6.2, fontweight='bold', color='#FFFFFF', ha='center', va='center', zorder=5)

    ax_a1.add_patch(patches.Circle((x_c, y_tl_b), r_node + 0.05, facecolor=C_COPPER_NEW, edgecolor=C_COPPER_EDGE, lw=1.3, zorder=4))
    ax_a1.text(x_c, y_tl_b, r'$\mathrm{TL}_b$', fontsize=5.2, fontweight='bold', color='#FFFFFF', ha='center', va='center', zorder=5)
    ax_a1.add_patch(patches.Circle((x_c, y_p3), r_node, facecolor=C_NODE_NET, edgecolor='#9F1239', lw=1.1, zorder=4))
    ax_a1.text(x_c, y_p3, 'P3', fontsize=6.0, fontweight='bold', color='#FFFFFF', ha='center', va='center', zorder=5)

    ax_a1.add_patch(patches.Circle((x_cbp, y_p3), r_node - 0.05, facecolor=C_NODE_CAP, edgecolor='#9A3412', lw=1.1, zorder=4))
    ax_a1.text(x_cbp, y_p3, r'$C_{\mathrm{bp}}$', fontsize=4.8, fontweight='bold', color='#FFFFFF', ha='center', va='center', zorder=5)

    ax_a1.add_patch(patches.Circle((x_gnd, y_p3), r_node - 0.1, facecolor='#334155', edgecolor='#0F172A', lw=1.1, zorder=4))
    ax_a1.text(x_gnd, y_p3, 'GND', fontsize=4.6, fontweight='bold', color='#FFFFFF', ha='center', va='center', zorder=5)

    draw_operator_schematic(axes[0, 1], 0)

    # =========================================================================
    # 第二行: (b) 谐波与去电抗支路定向挂载
    # =========================================================================
    ax_b1, ax_b2 = axes[1, 0], axes[1, 1]

    # --- 左侧 (b) 图论域 ---
    ax_b1.set_xlim(0, 10.0)
    ax_b1.set_ylim(0, 10.0)
    ax_b1.text(0.1, 9.7, "(b) 谐波支节 (二部图)", fontsize=7.2, fontweight='bold', color=C_TEXT, va='top', ha='left')

    y_before_b = 8.0
    xs_hb = [1.0, 3.0, 5.0, 7.0, 9.0]
    ax_b1.plot([xs_hb[0], xs_hb[2]], [y_before_b, y_before_b], color=C_LINE, lw=1.8, zorder=2)
    for idx, (x_pos, name, col) in enumerate([(xs_hb[0], 'N1', C_NODE_NET), (xs_hb[1], 'TL1', C_NODE_TL),
                                              (xs_hb[2], 'N2', C_NODE_NET)]):
        ax_b1.add_patch(patches.Circle((x_pos, y_before_b), r_node, facecolor=col, edgecolor='#0F172A' if col==C_NODE_TL else '#9F1239', lw=1.1, zorder=4))
        ax_b1.text(x_pos, y_before_b, name, fontsize=5.6, fontweight='bold', color='#FFFFFF', ha='center', va='center', zorder=5)

    ax_b1.annotate('', xy=(3.0, 6.15), xytext=(3.0, 7.20),
                   arrowprops=dict(arrowstyle='-|>', color=C_ACCENT_BLUE, lw=1.5, mutation_scale=9, shrinkA=0, shrinkB=0))

    y_after_b = 1.4
    y_stub_tl = 3.4
    y_stub_net = 5.4
    ax_b1.plot([xs_hb[0], xs_hb[2]], [y_after_b, y_after_b], color=C_LINE, lw=1.8, zorder=2)
    ax_b1.plot([xs_hb[2], xs_hb[2]], [y_after_b, y_stub_net], color=C_LINE, lw=1.8, zorder=2)

    for idx, (x_pos, name, col) in enumerate([(xs_hb[0], 'N1', C_NODE_NET), (xs_hb[1], 'TL1', C_NODE_TL),
                                              (xs_hb[2], 'N2', C_NODE_NET)]):
        ax_b1.add_patch(patches.Circle((x_pos, y_after_b), r_node, facecolor=col, edgecolor='#0F172A' if col==C_NODE_TL else '#9F1239', lw=1.1, zorder=4))
        ax_b1.text(x_pos, y_after_b, name, fontsize=5.6, fontweight='bold', color='#FFFFFF', ha='center', va='center', zorder=5)

    ax_b1.add_patch(patches.Circle((xs_hb[2], y_stub_tl), r_node + 0.05, facecolor=C_COPPER_NEW, edgecolor=C_COPPER_EDGE, lw=1.3, zorder=4))
    ax_b1.text(xs_hb[2], y_stub_tl, r'$\mathrm{TL}_s$', fontsize=5.5, fontweight='bold', color='#FFFFFF', ha='center', va='center', zorder=5)
    ax_b1.add_patch(patches.Circle((xs_hb[2], y_stub_net), 0.40, facecolor='#475569', edgecolor='#1E293B', lw=1.1, zorder=4))

    draw_operator_schematic(axes[1, 1], 1)

    # =========================================================================
    # 第三行: (c) 主干阻抗阶梯自由顺延
    # =========================================================================
    ax_c1, ax_c2 = axes[2, 0], axes[2, 1]

    # --- 左侧 (c) 图论域 ---
    ax_c1.set_xlim(0, 10.0)
    ax_c1.set_ylim(0, 10.0)
    ax_c1.text(0.1, 9.7, "(c) 主干顺延 (二部图)", fontsize=7.2, fontweight='bold', color=C_TEXT, va='top', ha='left')

    y_before_c = 7.5
    ax_c1.plot([1.0, 5.0], [y_before_c, y_before_c], color=C_LINE, lw=1.8, zorder=2)
    for x_pos, name, col in [(1.0, 'N1', C_NODE_NET), (3.0, 'TL1', C_NODE_TL), (5.0, 'N2', C_NODE_NET)]:
        ax_c1.add_patch(patches.Circle((x_pos, y_before_c), r_node, facecolor=col, edgecolor='#0F172A' if col==C_NODE_TL else '#9F1239', lw=1.1, zorder=4))
        ax_c1.text(x_pos, y_before_c, name, fontsize=5.6, fontweight='bold', color='#FFFFFF', ha='center', va='center', zorder=5)

    ax_c1.annotate('', xy=(3.0, 4.5), xytext=(3.0, 5.55),
                   arrowprops=dict(arrowstyle='-|>', color=C_ACCENT_BLUE, lw=1.5, mutation_scale=9, shrinkA=0, shrinkB=0))

    y_after_c = 1.8
    xs_c = [1.0, 3.0, 5.0, 7.0, 9.0]
    ax_c1.plot([xs_c[0], xs_c[-1]], [y_after_c, y_after_c], color=C_LINE, lw=1.8, zorder=2)
    for x_pos, name, col in [(xs_c[0], 'N1', C_NODE_NET), (xs_c[1], 'TL1', C_NODE_TL),
                             (xs_c[2], 'N2', C_NODE_NET), (xs_c[3], 'TL2', C_COPPER_NEW), (xs_c[4], 'N3', C_NODE_NET)]:
        edge_c = C_COPPER_EDGE if col==C_COPPER_NEW else ('#0F172A' if col==C_NODE_TL else '#9F1239')
        ax_c1.add_patch(patches.Circle((x_pos, y_after_c), r_node + (0.05 if col==C_COPPER_NEW else 0), facecolor=col, edgecolor=edge_c, lw=1.2, zorder=4))
        ax_c1.text(x_pos, y_after_c, name, fontsize=5.6, fontweight='bold', color='#FFFFFF', ha='center', va='center', zorder=5)

    draw_operator_schematic(axes[2, 1], 2)

    # 保存文件
    png_path = OUT_DIR / "Fig02_Growth_Operators_Stacked.png"
    pdf_path = OUT_DIR / "Fig02_Growth_Operators_Stacked.pdf"
    plt.savefig(png_path, dpi=300, bbox_inches='tight', facecolor='#FFFFFF')
    plt.savefig(pdf_path, bbox_inches='tight', facecolor='#FFFFFF')
    plt.close()

    print(f"[预览] {png_path}")

if __name__ == '__main__':
    generate_stacked_fig02()
