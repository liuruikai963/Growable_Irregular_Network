# -*- coding: utf-8 -*-
"""
Fig04: Methodology Architecture Pipeline
自适应骨架生长与协同演进方法论架构图 (IEEE Transactions 标准版 - 单栏紧凑纯净版)
消除过多空白，比例紧凑，适合排版在双栏正文的左侧或右侧单栏中。
"""

import matplotlib.pyplot as plt
from matplotlib.patches import FancyBboxPatch, Polygon
import os
import shutil

plt.rcParams['font.sans-serif'] = ['SimHei', 'Microsoft YaHei', 'Arial', 'DejaVu Sans']
plt.rcParams['axes.unicode_minus'] = False

def create_pipeline_figure():
    # 尺寸修改为适合单栏的高宽比：宽度 3.8 英寸，高度 4.8 英寸
    fig, ax = plt.subplots(figsize=(3.8, 4.8), dpi=300)
    ax.set_xlim(0, 3.8)
    ax.set_ylim(0, 4.8)
    ax.axis('off')

    # 背景纯白
    fig.patch.set_facecolor('#FFFFFF')
    ax.set_facecolor('#FFFFFF')

    steps = [
        {
            'title_zh': '漏极输出网络自适应生长',
            'title_en': 'Drain Output Network Adaptive Growth',
        },
        {
            'title_zh': '栅极输入网络自适应生长',
            'title_en': 'Gate Input Network Adaptive Growth',
        },
        {
            'title_zh': '双网联合大信号协同优化',
            'title_en': 'Joint Large-Signal Co-Optimization',
        },
        {
            'title_zh': '全波电磁验证与物理版图制造',
            'title_en': 'Full-Wave EM Verification & Layout Fabrication',
        }
    ]

    card_w = 3.60
    card_h = 0.78
    card_x = (3.8 - card_w) / 2.0  # 居中 x = 0.10
    
    # 紧凑垂直中心坐标 (消除大片空白)
    y_centers = [4.20, 3.00, 1.80, 0.60]

    for i, step in enumerate(steps):
        yc = y_centers[i]
        y_bot = yc - card_h / 2.0

        # 主卡片背景框
        box = FancyBboxPatch(
            (card_x, y_bot), card_w, card_h,
            boxstyle="round,pad=0.0,rounding_size=0.10",
            facecolor='#F8FAFC',
            edgecolor='#0F172A',
            linewidth=1.4,
            zorder=2
        )
        ax.add_patch(box)

        content_x = 3.8 / 2.0

        # 中文大标题
        ax.text(
            content_x, yc + 0.13, step['title_zh'],
            ha='center', va='center',
            fontsize=10.5, fontweight='bold', color='#0F172A',
            zorder=4
        )

        # 英文副标题
        ax.text(
            content_x, yc - 0.15, step['title_en'],
            ha='center', va='center',
            fontsize=6.8, color='#475569',
            fontfamily='Arial', zorder=4
        )

        # 连接箭头
        if i < len(steps) - 1:
            next_yc = y_centers[i + 1]
            gap_top = y_bot - 0.05
            gap_bottom = (next_yc + card_h / 2.0) + 0.06
            
            cx = 3.8 / 2.0
            stem_w = 0.04
            head_w = 0.18
            head_h = 0.14
            stem_bottom = gap_bottom + head_h
            
            arrow_pts = [
                (cx - stem_w / 2.0, gap_top),
                (cx + stem_w / 2.0, gap_top),
                (cx + stem_w / 2.0, stem_bottom),
                (cx + head_w / 2.0, stem_bottom),
                (cx, gap_bottom),
                (cx - head_w / 2.0, stem_bottom),
                (cx - stem_w / 2.0, stem_bottom)
            ]
            arrow_poly = Polygon(arrow_pts, closed=True, facecolor='#0F172A', edgecolor='#0F172A', zorder=5)
            ax.add_patch(arrow_poly)

    plt.subplots_adjust(left=0.01, right=0.99, top=0.99, bottom=0.01)

    out_dir = r"d:\study\research\project\HFSS\Growable_Irregular_Network\tools\figure_sources\methodology\Fig04_Framework_Pipeline"
    os.makedirs(out_dir, exist_ok=True)
    png_path = os.path.join(out_dir, "Fig04_Framework_Pipeline.png")
    pdf_path = os.path.join(out_dir, "Fig04_Framework_Pipeline.pdf")

    plt.savefig(png_path, dpi=300, facecolor='#FFFFFF', bbox_inches='tight', pad_inches=0.02)
    plt.savefig(pdf_path, dpi=300, facecolor='#FFFFFF', bbox_inches='tight', pad_inches=0.02)
    plt.close()

    print(f"Fig04 generated successfully at: {png_path}")

    # 同步至各目录
    sync_dirs = [
        r"d:\study\research\project\HFSS\Growable_Irregular_Network\paper_draft\figures",
        r"d:\study\research\project\HFSS\Growable_Irregular_Network\paper_draft\zh\figures"
    ]
    for s_dir in sync_dirs:
        os.makedirs(s_dir, exist_ok=True)
        shutil.copy(png_path, os.path.join(s_dir, "Fig04_Framework_Pipeline.png"))
        shutil.copy(pdf_path, os.path.join(s_dir, "Fig04_Framework_Pipeline.pdf"))
        print(f"Synced to: {s_dir}")

if __name__ == '__main__':
    create_pipeline_figure()
