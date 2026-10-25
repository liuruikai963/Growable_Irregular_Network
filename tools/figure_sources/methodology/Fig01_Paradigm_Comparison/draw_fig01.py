# -*- coding: utf-8 -*-
"""
================================================================================
Figure 1 Generator: Paradigm Comparison (Abstract Symbol & Mapping Flow)
【图 1：设计范式对比图】（纯图元三元映射 · 上下双行代际对照版）
- 上行：Chen 等 [8] (纯二端口离散二部图范式)
  原理图符号 <=> 离散二部图 <=> 阶梯像素微带
- 下行：本文方法 (三端口连续可生长图范式)
  三端口原理图 <=> 可生长三端口图 <=> CSTL 流线平滑微带
================================================================================
"""

import os
from pathlib import Path
import matplotlib.pyplot as plt
import matplotlib.patches as patches
from matplotlib.patches import FancyArrowPatch, Polygon, Circle, Rectangle
import numpy as np

# 设置绘图字体与风格
plt.rcParams['font.sans-serif'] = ['Microsoft YaHei', 'SimHei', 'DejaVu Sans']
plt.rcParams['mathtext.fontset'] = 'cm'
plt.rcParams['axes.unicode_minus'] = False

def draw_fig01():
    out_dir = Path(r"d:\study\research\project\HFSS\Growable_Irregular_Network\tools\figure_sources\methodology\Fig01_Paradigm_Comparison")
    out_dir.mkdir(parents=True, exist_ok=True)
    png_path = out_dir / "Fig01_Paradigm_Comparison.png"
    pdf_path = out_dir / "Fig01_Paradigm_Comparison.pdf"

    # 画布比例：宽幅清爽 (14.0 x 7.6 英寸, 300 DPI)
    fig, ax = plt.subplots(figsize=(14.0, 7.6), dpi=300)
    fig.subplots_adjust(left=0.03, right=0.97, top=0.92, bottom=0.04)
    ax.set_xlim(0, 14.0)
    ax.set_ylim(0, 7.6)
    ax.axis('off')

    # 高级学术配色
    c_navy = "#0B2545"
    c_slate = "#475569"
    c_copper = "#D97706"
    c_copper_light = "#FDE68A"
    c_cstl = "#EA580C"
    c_cstl_light = "#FED7AA"
    c_blue = "#2563EB"
    c_red = "#DC2626"
    c_green = "#16A34A"
    c_purple = "#9333EA"

    # 顶栏总标题（仅极简一行）
    fig.suptitle("图 1：电路图论表征与版图生成范式对比 (Paradigm Comparison)",
                 fontsize=14.0, fontweight='bold', color=c_navy, y=0.96)

    # --------------------------------------------------------------------------
    # 辅助绘图函数：接地符号
    # --------------------------------------------------------------------------
    def draw_gnd(x, y, scale=0.15):
        ax.plot([x, x], [y, y - scale*1.2], color="black", lw=1.5)
        ax.plot([x - scale, x + scale], [y - scale*1.2, y - scale*1.2], color="black", lw=1.8)
        ax.plot([x - scale*0.6, x + scale*0.6], [y - scale*1.6, y - scale*1.6], color="black", lw=1.4)
        ax.plot([x - scale*0.2, x + scale*0.2], [y - scale*2.0, y - scale*2.0], color="black", lw=1.0)

    # 辅助绘图函数：电容符号
    def draw_cap(x, y, label="C", horizontal=True, scale=0.18):
        if horizontal:
            ax.plot([x - scale*1.2, x - scale*0.3], [y, y], color="black", lw=1.5)
            ax.plot([x - scale*0.3, x - scale*0.3], [y - scale*1.0, y + scale*1.0], color="black", lw=2.0)
            ax.plot([x + scale*0.3, x + scale*0.3], [y - scale*1.0, y + scale*1.0], color="black", lw=2.0)
            ax.plot([x + scale*0.3, x + scale*1.2], [y, y], color="black", lw=1.5)
            ax.text(x, y + scale*1.3, label, fontsize=8.0, fontweight='bold', ha='center', va='bottom', color=c_navy)
        else:
            ax.plot([x, x], [y + scale*1.2, y + scale*0.3], color="black", lw=1.5)
            ax.plot([x - scale*1.0, x + scale*1.0], [y + scale*0.3, y + scale*0.3], color="black", lw=2.0)
            ax.plot([x - scale*1.0, x + scale*1.0], [y - scale*0.3, y - scale*0.3], color="black", lw=2.0)
            ax.plot([x, x], [y - scale*0.3, y - scale*1.2], color="black", lw=1.5)
            ax.text(x + scale*1.3, y, label, fontsize=8.0, fontweight='bold', ha='left', va='center', color=c_navy)

    # 辅助绘图函数：双向宽箭头
    def draw_double_arrow(x1, y1, x2, y2, label=""):
        mid_x = (x1 + x2) / 2
        mid_y = (y1 + y2) / 2
        ax.annotate('', xy=(x2, y2), xytext=(x1, y1),
                    arrowprops=dict(arrowstyle="<|-|>,head_width=0.4,head_length=0.6",
                                    lw=2.0, color="#1E293B"))
        if label:
            ax.text(mid_x, mid_y + 0.35, label, fontsize=8.8, fontweight='bold',
                    color="#1E293B", ha='center', va='bottom')

    # ==============================================================================
    # ROW 1: Chen 等人 [8] (纯二端口离散阶梯微带范式)
    # y 范围：约 4.0 ~ 7.0
    # ==============================================================================
    # 行背景槽
    row1_bg = patches.FancyBboxPatch((0.4, 4.0), 13.2, 3.0, boxstyle="round,pad=0.1,rounding_size=0.15",
                                     facecolor="#F8FAFC", edgecolor="#E2E8F0", lw=1.2, zorder=0)
    ax.add_patch(row1_bg)
    ax.text(0.7, 6.7, "(a) Chen 等 [8]：纯二端口离散二部图范式 (Discrete 2-Port Bipartite Graph)",
            fontsize=10.0, fontweight='bold', color="#334155")

    # 1.1 原理图 (x: 0.8 ~ 3.6, y: 4.5 ~ 6.5)
    # 主干传输线 (黑块)
    t1 = Rectangle((1.0, 5.2), 0.7, 0.22, facecolor="black", zorder=2)
    t2 = Rectangle((2.0, 5.2), 0.7, 0.22, facecolor="black", zorder=2)
    ax.add_patch(t1); ax.add_patch(t2)
    ax.plot([0.8, 1.0], [5.31, 5.31], color="black", lw=1.5)
    ax.plot([1.7, 2.0], [5.31, 5.31], color="black", lw=1.5)
    ax.plot([2.7, 3.2], [5.31, 5.31], color="black", lw=1.5)

    # 垂直支节 (黑块)
    t_v1 = Rectangle((1.75, 5.6), 0.22, 0.65, facecolor="black", zorder=2)
    t_v2 = Rectangle((1.75, 4.55), 0.22, 0.55, facecolor="black", zorder=2)
    ax.add_patch(t_v1); ax.add_patch(t_v2)
    ax.plot([1.86, 1.86], [5.31, 5.6], color="black", lw=1.5)
    ax.plot([1.86, 1.86], [5.1, 5.31], color="black", lw=1.5)
    # 短路地与开路
    draw_gnd(1.86, 4.55, scale=0.10)

    # 端口三角
    p1_tri = Polygon([(0.8, 5.45), (0.8, 5.17), (0.6, 5.31)], closed=True, facecolor="white", edgecolor="black", lw=1.5)
    p2_tri = Polygon([(3.2, 5.45), (3.2, 5.17), (3.4, 5.31)], closed=True, facecolor="white", edgecolor="black", lw=1.5)
    ax.add_patch(p1_tri); ax.add_patch(p2_tri)
    ax.text(0.55, 5.58, "Port 1", fontsize=8.0, fontweight='bold', color=c_blue, ha='center')
    ax.text(3.45, 5.58, "Port 2", fontsize=8.0, fontweight='bold', color=c_green, ha='center')
    ax.text(2.0, 4.15, "纯无源二端口 (无供电 / 无隔直)", fontsize=7.6, color="#64748B", ha='center')

    # 双向箭头 1
    draw_double_arrow(3.65, 5.31, 4.65, 5.31, label="图论映射")

    # 1.2 离散二部图 (x: 4.8 ~ 7.8, y: 4.3 ~ 6.5)
    # 节点坐标
    n_p1 = (5.0, 5.31)
    n_t1 = (5.6, 5.31)
    n_j1 = (6.2, 5.31)
    n_t2 = (6.8, 5.31)
    n_p2 = (7.4, 5.31)
    n_tv1 = (6.2, 6.15)
    n_tv2 = (6.2, 4.55)

    # 绘制边
    edges1 = [(n_p1, n_t1), (n_t1, n_j1), (n_j1, n_t2), (n_t2, n_p2), (n_j1, n_tv1), (n_j1, n_tv2)]
    for e in edges1:
        ax.plot([e[0][0], e[1][0]], [e[0][1], e[1][1]], color="#1E293B", lw=1.8, zorder=1)

    # 绘制节点
    ax.add_patch(Circle(n_p1, 0.14, facecolor=c_blue, edgecolor="black", lw=1.2, zorder=3))
    ax.add_patch(Circle(n_p2, 0.14, facecolor=c_green, edgecolor="black", lw=1.2, zorder=3))
    ax.add_patch(Circle(n_j1, 0.14, facecolor=c_red, edgecolor="black", lw=1.2, zorder=3))
    for t_pt in [n_t1, n_t2, n_tv1, n_tv2]:
        ax.add_patch(Circle(t_pt, 0.12, facecolor="black", edgecolor="black", lw=1.0, zorder=3))

    ax.text(n_p1[0], n_p1[1]-0.3, "P1", fontsize=7.5, fontweight='bold', color=c_blue, ha='center')
    ax.text(n_p2[0], n_p2[1]-0.3, "P2", fontsize=7.5, fontweight='bold', color=c_green, ha='center')
    ax.text(n_j1[0]+0.25, n_j1[1]+0.1, "Junction", fontsize=7.0, color=c_red)
    ax.text(6.2, 4.15, "二部图表示 (Bipartite Graph)", fontsize=7.6, color="#64748B", ha='center')

    # 双向箭头 2
    draw_double_arrow(7.85, 5.31, 8.85, 5.31, label="版图映射")

    # 1.3 阶梯直角微带版图 (x: 9.1 ~ 13.2, y: 4.3 ~ 6.5)
    # 绘制阶梯微带多边形 (粗糙阶梯突变)
    m1 = Rectangle((9.2, 5.11), 1.1, 0.40, facecolor=c_copper, edgecolor="#92400E", lw=1.2)
    m2 = Rectangle((10.3, 4.96), 0.8, 0.70, facecolor=c_copper, edgecolor="#92400E", lw=1.2)
    m3 = Rectangle((11.1, 5.16), 1.0, 0.30, facecolor=c_copper, edgecolor="#92400E", lw=1.2)
    m_stub = Rectangle((10.5, 5.66), 0.40, 0.70, facecolor=c_copper, edgecolor="#92400E", lw=1.2)
    m_short = Rectangle((10.5, 4.46), 0.40, 0.50, facecolor=c_copper, edgecolor="#92400E", lw=1.2)
    for m in [m1, m2, m3, m_stub, m_short]:
        ax.add_patch(m)

    # 直角突变高亮红色折线标记
    ax.plot([10.3, 10.3, 10.3], [5.11, 4.96, 5.51], color=c_red, lw=2.2, zorder=4)
    ax.plot([11.1, 11.1, 11.1], [4.96, 5.16, 5.66], color=c_red, lw=2.2, zorder=4)
    ax.text(10.7, 6.55, "90° 直角电磁阶梯突变", fontsize=7.5, fontweight='bold', color=c_red, ha='center')
    ax.text(11.2, 4.15, "离散阶梯铜皮 (梯级突变寄生损耗)", fontsize=7.6, color="#64748B", ha='center')

    # ==============================================================================
    # ROW 2: 本文方法 (三端口可生长 CSTL 连续流线网络)
    # y 范围：约 0.6 ~ 3.6
    # ==============================================================================
    # 行背景槽
    row2_bg = patches.FancyBboxPatch((0.4, 0.6), 13.2, 3.1, boxstyle="round,pad=0.1,rounding_size=0.15",
                                     facecolor="#F0F9FF", edgecolor="#BAE6FD", lw=1.4, zorder=0)
    ax.add_patch(row2_bg)
    ax.text(0.7, 3.4, "(b) 本文方法：三端口可生长图流形与 CSTL 连续微带范式 (Proposed 3-Port Growable & CSTL)",
            fontsize=10.0, fontweight='bold', color="#0369A1")

    # 2.1 三端口原理图 (x: 0.8 ~ 3.6, y: 0.8 ~ 3.1)
    # 主传输线
    t2_1 = Rectangle((1.0, 1.6), 0.65, 0.22, facecolor="black", zorder=2)
    t2_2 = Rectangle((1.9, 1.6), 0.65, 0.22, facecolor="black", zorder=2)
    ax.add_patch(t2_1); ax.add_patch(t2_2)
    ax.plot([0.8, 1.0], [1.71, 1.71], color="black", lw=1.5)
    ax.plot([1.65, 1.9], [1.71, 1.71], color="black", lw=1.5)
    ax.plot([2.55, 2.75], [1.71, 1.71], color="black", lw=1.5)

    # 隔直电容与 Port 2
    draw_cap(2.9, 1.71, label="$C_{\\mathrm{blk}}$", horizontal=True, scale=0.14)
    ax.plot([3.08, 3.3], [1.71, 1.71], color="black", lw=1.5)

    # 直流供电通路 (从中间节点垂直向上引出，含去耦电容)
    ax.plot([1.78, 1.78], [1.71, 2.7], color="black", lw=1.5)
    t2_bias = Rectangle((1.67, 1.95), 0.22, 0.55, facecolor="black", zorder=2)
    ax.add_patch(t2_bias)
    draw_cap(2.2, 2.7, label="$C_{\\mathrm{byp}}$", horizontal=False, scale=0.14)
    draw_gnd(2.2, 2.45, scale=0.10)
    ax.plot([1.78, 2.2], [2.7, 2.7], color="black", lw=1.5)

    # 端口符号
    p1_tri2 = Polygon([(0.8, 1.85), (0.8, 1.57), (0.6, 1.71)], closed=True, facecolor=c_blue, edgecolor="black", lw=1.2)
    p2_tri2 = Polygon([(3.3, 1.85), (3.3, 1.57), (3.5, 1.71)], closed=True, facecolor=c_green, edgecolor="black", lw=1.2)
    p3_box = Rectangle((1.63, 2.75), 0.3, 0.22, facecolor=c_purple, edgecolor="black", lw=1.2)
    ax.add_patch(p1_tri2); ax.add_patch(p2_tri2); ax.add_patch(p3_box)

    ax.text(0.55, 1.98, "Port 1 (Drain)", fontsize=7.5, fontweight='bold', color=c_blue, ha='center')
    ax.text(3.55, 1.98, "Port 2 (RF)", fontsize=7.5, fontweight='bold', color=c_green, ha='center')
    ax.text(1.78, 3.08, "Port 3 (VDD)", fontsize=7.5, fontweight='bold', color=c_purple, ha='center')
    ax.text(2.1, 0.8, "漏极-RF-VDD 三端口一体化硬约束", fontsize=7.6, fontweight='bold', color="#0369A1", ha='center')

    # 双向箭头 3
    draw_double_arrow(3.65, 1.75, 4.65, 1.75, label="图论映射")

    # 2.2 三端口可生长图拓扑 (x: 4.8 ~ 7.8, y: 0.8 ~ 3.1)
    np_1 = (5.0, 1.75)
    np_j1 = (5.6, 1.75)
    np_t1 = (6.2, 1.75)
    np_blk = (6.8, 1.75)
    np_2 = (7.4, 1.75)
    np_bias = (5.6, 2.45)
    np_3 = (5.6, 3.05)
    np_byp = (6.3, 2.45)
    np_gnd = (6.3, 1.95)
    np_harm = (5.0, 2.45)

    edges2 = [
        (np_1, np_j1), (np_j1, np_t1), (np_t1, np_blk), (np_blk, np_2),
        (np_j1, np_bias), (np_bias, np_3), (np_bias, np_byp), (np_j1, np_harm)
    ]
    for e in edges2:
        ax.plot([e[0][0], e[1][0]], [e[0][1], e[1][1]], color="#0284C7", lw=2.0, zorder=1)

    # 节点绘制 (三端口彩色分明)
    ax.add_patch(Circle(np_1, 0.14, facecolor=c_blue, edgecolor="black", lw=1.2, zorder=3))
    ax.add_patch(Circle(np_2, 0.14, facecolor=c_green, edgecolor="black", lw=1.2, zorder=3))
    ax.add_patch(Circle(np_3, 0.14, facecolor=c_purple, edgecolor="black", lw=1.2, zorder=3))
    ax.add_patch(Circle(np_j1, 0.13, facecolor=c_red, edgecolor="black", lw=1.2, zorder=3))
    ax.add_patch(Circle(np_t1, 0.11, facecolor="black", edgecolor="black", lw=1.0, zorder=3))
    ax.add_patch(Circle(np_bias, 0.11, facecolor="black", edgecolor="black", lw=1.0, zorder=3))
    ax.add_patch(Circle(np_blk, 0.12, facecolor="#F59E0B", edgecolor="black", lw=1.0, zorder=3))
    ax.add_patch(Circle(np_byp, 0.12, facecolor="#F59E0B", edgecolor="black", lw=1.0, zorder=3))
    ax.add_patch(Circle(np_harm, 0.11, facecolor="#10B981", edgecolor="black", lw=1.0, zorder=3))

    ax.text(np_1[0], np_1[1]-0.28, "P1", fontsize=7.5, fontweight='bold', color=c_blue, ha='center')
    ax.text(np_2[0], np_2[1]-0.28, "P2", fontsize=7.5, fontweight='bold', color=c_green, ha='center')
    ax.text(np_3[0]+0.28, np_3[1], "P3", fontsize=7.5, fontweight='bold', color=c_purple, va='center')
    ax.text(np_harm[0]-0.28, np_harm[1], "Harm", fontsize=6.8, color="#059669", ha='right', va='center')
    ax.text(6.2, 0.8, "三端口可生长图流形 (双轨不变量)", fontsize=7.6, fontweight='bold', color="#0369A1", ha='center')

    # 双向箭头 4
    draw_double_arrow(7.85, 1.75, 8.85, 1.75, label="连续映射")

    # 2.3 CSTL 连续平滑微带版图 (x: 9.1 ~ 13.2, y: 0.8 ~ 3.1)
    # 绘制连续平滑傅里叶轮廓多边形 (消除直角阶梯)
    t_pts = np.linspace(0, 1, 60)
    # 主干平滑轮廓
    x_main = 9.2 + t_pts * 2.8
    w_top = 1.95 + 0.35 * np.sin(np.pi * t_pts) + 0.15 * np.cos(2 * np.pi * t_pts)
    w_bot = 1.45 - 0.25 * np.sin(np.pi * t_pts) - 0.10 * np.cos(2 * np.pi * t_pts)

    verts_smooth = list(zip(x_main, w_top)) + list(zip(x_main[::-1], w_bot[::-1]))
    ax.add_patch(Polygon(verts_smooth, closed=True, facecolor=c_cstl, edgecolor="#9A3412", lw=1.5, zorder=2))

    # 向上平滑弯曲的 VDD 偏置支路
    bias_x = [10.2, 10.35, 10.5, 10.7, 10.7, 10.4, 10.2]
    bias_y = [1.95, 2.35, 2.75, 2.95, 2.75, 2.25, 1.95]
    ax.add_patch(Polygon(list(zip(bias_x, bias_y)), closed=True, facecolor=c_cstl, edgecolor="#9A3412", lw=1.2, zorder=2))

    # 绿色谐波平滑陷阱
    harm_x = [9.7, 9.85, 10.0, 9.8]
    harm_y = [1.45, 1.05, 1.05, 1.45]
    ax.add_patch(Polygon(list(zip(harm_x, harm_y)), closed=True, facecolor=c_cstl, edgecolor="#9A3412", lw=1.2, zorder=2))

    # 绿色流线型箭头高亮平滑无突变
    ax.plot(x_main, (w_top + w_bot)/2, color="white", lw=1.5, linestyle="--", zorder=3)
    ax.text(11.0, 3.15, "CSTL 傅里叶平滑轮廓", fontsize=8.0, fontweight='bold', color="#15803D", ha='center')
    ax.text(11.0, 0.75, "100% 消除阶梯突变 (零寄生电容跳变)", fontsize=7.6, fontweight='bold', color="#15803D", ha='center')

    # 保存图片
    plt.savefig(png_path, dpi=300, bbox_inches='tight')
    print(f"[OK] Fig01 saved to: {png_path}")
    try:
        plt.savefig(pdf_path, dpi=300, bbox_inches='tight')
        print(f"[OK] Fig01 PDF saved to: {pdf_path}")
    except PermissionError:
        print(f"[WARN] Fig01 PDF locked by reader.")
    plt.close()

if __name__ == "__main__":
    draw_fig01()
