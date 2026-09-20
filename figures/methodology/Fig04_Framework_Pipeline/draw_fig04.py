# -*- coding: utf-8 -*-
"""
Figure 4 Generator: Macro-Micro Co-Evolutionary Synthesis Pipeline
IEEE Transactions on Microwave Theory and Techniques Publication-Ready Figure 1
Author: 柳锐凯 (Ruikai Liu)
"""
from pathlib import Path
import matplotlib.pyplot as plt
import matplotlib.patches as patches
import numpy as np

plt.rcParams['font.sans-serif'] = ['DejaVu Sans', 'Arial', 'Microsoft YaHei']
plt.rcParams['mathtext.fontset'] = 'cm'
plt.rcParams['axes.unicode_minus'] = False

def draw_fig04():
    out_dir = Path(r"d:\study\research\project\HFSS\Growable_Irregular_Network\figures\methodology\Fig04_Framework_Pipeline")
    out_dir.mkdir(parents=True, exist_ok=True)
    png_path = out_dir / "Fig04_Framework_Pipeline.png"
    pdf_path = out_dir / "Fig04_Framework_Pipeline.pdf"

    fig, ax = plt.subplots(figsize=(15.0, 5.0), dpi=300)
    ax.set_xlim(0, 15.0)
    ax.set_ylim(0, 5.0)
    ax.axis('off')

    # 极简纯白大底板与经典石板灰外框 (Tufte 轴脊极简哲学)
    ax.add_patch(patches.FancyBboxPatch((0.15, 0.15), 14.7, 4.7,
                                        boxstyle='round,pad=0.08,rounding_size=0.15',
                                        facecolor='#FFFFFF', edgecolor='#CBD5E1', lw=1.2))

    # 顶部专业主标题
    ax.text(7.5, 4.62, "Macro-Micro Co-Evolutionary Synthesis Pipeline (1.8–3.6 GHz GaN PA)",
            fontsize=12.5, fontweight='bold', color='#0F172A', ha='center')

    # --------------------------------------------------------------------------
    # 阶段 1: Specs & Active Device (0.4 ~ 3.3)
    # --------------------------------------------------------------------------
    ax.add_patch(patches.Rectangle((0.4, 0.45), 3.0, 3.85, facecolor='#F8FAFC', edgecolor='#E2E8F0', lw=1.0))
    ax.text(1.9, 4.05, "(a) Specs & Active Device", fontsize=9.2, fontweight='bold', color='#1E293B', ha='center')
    
    # Cree CGH40010F 封装微缩图
    ax.add_patch(patches.Rectangle((0.7, 2.55), 2.4, 1.2, facecolor='#0F172A', edgecolor='none'))
    ax.text(1.9, 3.25, "Cree CGH40010F", fontsize=8.5, fontweight='bold', color='#FFFFFF', ha='center')
    ax.text(1.9, 2.85, "10W GaN HEMT | VDS=28V", fontsize=7.2, color='#94A3B8', ha='center')
    
    # 目标宽带 Smith 阻抗圆图微缩
    ax.add_patch(patches.Rectangle((0.7, 0.75), 2.4, 1.5, facecolor='#FFFFFF', edgecolor='#CBD5E1', lw=0.8))
    circle = plt.Circle((1.9, 1.5), 0.58, color='#E2E8F0', fill=False, lw=1.0)
    ax.add_patch(circle)
    ax.plot([1.32, 2.48], [1.5, 1.5], color='#CBD5E1', lw=0.8)
    th = np.linspace(0.2, 1.8, 30)
    zx = 1.9 - 0.25 * np.cos(th)
    zy = 1.5 + 0.35 * np.sin(th)
    ax.plot(zx, zy, color='#2563EB', lw=2.0)
    ax.text(1.9, 0.95, "f: 1.8–3.6 GHz (FBW 66.7%)", fontsize=7.2, fontweight='bold', color='#0F172A', ha='center')

    # 流转箭头 1
    ax.annotate('', xy=(3.75, 2.4), xytext=(3.45, 2.4), arrowprops=dict(arrowstyle='->', lw=2.0, color='#64748B'))

    # --------------------------------------------------------------------------
    # 阶段 2: Discrete Topology Evolution (3.8 ~ 7.3)
    # --------------------------------------------------------------------------
    ax.add_patch(patches.Rectangle((3.8, 0.45), 3.4, 3.85, facecolor='#F8FAFC', edgecolor='#E2E8F0', lw=1.0))
    ax.text(5.5, 4.05, "(b) Discrete Graph Evolution", fontsize=9.2, fontweight='bold', color='#1E293B', ha='center')
    
    # 初始 1 根骨架
    ax.add_patch(patches.Rectangle((4.2, 3.1), 2.6, 0.5, facecolor='#EA580C', edgecolor='#000000', lw=1.0))
    ax.text(5.5, 3.35, "Initial Skeleton: 1 TL", fontsize=7.5, color='#FFFFFF', fontweight='bold', ha='center', va='center')
    ax.annotate('', xy=(5.5, 2.65), xytext=(5.5, 2.95), arrowprops=dict(arrowstyle='->', lw=1.5, color='#2563EB'))
    ax.text(5.95, 2.8, "Physics Fission", fontsize=7.0, color='#2563EB', fontweight='bold')
    
    # 裂变成阶梯微带 + 支节
    ax.add_patch(patches.Rectangle((4.1, 1.4), 0.8, 0.7, facecolor='#EA580C', edgecolor='#000000', lw=1.0))
    ax.add_patch(patches.Rectangle((4.9, 1.5), 0.9, 0.5, facecolor='#EA580C', edgecolor='#000000', lw=1.0))
    ax.add_patch(patches.Rectangle((5.8, 1.55), 0.8, 0.4, facecolor='#EA580C', edgecolor='#000000', lw=1.0))
    ax.add_patch(patches.Rectangle((4.9, 2.0), 0.35, 0.55, facecolor='#EA580C', edgecolor='#000000', lw=1.0))
    ax.text(5.5, 0.85, "Optimal: N_TL = 6, R_dc < 0.3Ω", fontsize=7.5, fontweight='bold', color='#0F172A', ha='center')

    # 流转箭头 2
    ax.annotate('', xy=(7.55, 2.4), xytext=(7.25, 2.4), arrowprops=dict(arrowstyle='->', lw=2.0, color='#64748B'))

    # --------------------------------------------------------------------------
    # 阶段 3: CSTL Continuous Profiling & Folding (7.6 ~ 11.1)
    # --------------------------------------------------------------------------
    ax.add_patch(patches.Rectangle((7.6, 0.45), 3.4, 3.85, facecolor='#F8FAFC', edgecolor='#E2E8F0', lw=1.0))
    ax.text(9.3, 4.05, "(c) CSTL Profiling & Bending", fontsize=9.2, fontweight='bold', color='#1E293B', ha='center')
    
    s = np.linspace(0, np.pi, 50)
    cx = 9.3 + 1.1 * np.cos(s)
    cy_top = 2.4 + 0.9 * np.sin(s) + 0.15 * np.sin(3 * s)
    cy_bot = 2.4 + 0.5 * np.sin(s) - 0.15 * np.sin(3 * s)
    ax.fill_between(cx, cy_bot, cy_top, color='#FDBA74', edgecolor='#EA580C', lw=1.2)
    ax.text(9.3, 2.4, "Frenet Frame Folding\nArea -41.2%", fontsize=8.0, fontweight='bold', color='#9A3412', ha='center', va='center')
    ax.text(9.3, 0.85, "Fourier C¹ Smooth: No Step Parasitics", fontsize=7.5, fontweight='bold', color='#0F172A', ha='center')

    # 流转箭头 3
    ax.annotate('', xy=(11.35, 2.4), xytext=(11.05, 2.4), arrowprops=dict(arrowstyle='->', lw=2.0, color='#64748B'))

    # --------------------------------------------------------------------------
    # 阶段 4: 3D Full-Wave & Large-Signal Closure (11.4 ~ 14.6)
    # --------------------------------------------------------------------------
    ax.add_patch(patches.Rectangle((11.4, 0.45), 3.2, 3.85, facecolor='#F8FAFC', edgecolor='#E2E8F0', lw=1.0))
    ax.text(13.0, 4.05, "(d) 3D EM & Large-Signal Closure", fontsize=9.2, fontweight='bold', color='#1E293B', ha='center')
    
    # HFSS 3D 立体网格与 Rogers 介质板
    ax.add_patch(patches.Polygon([[11.8, 2.9], [13.4, 2.9], [14.0, 3.5], [12.4, 3.5]], closed=True, facecolor='#065F46', edgecolor='#047857', lw=1.2))
    ax.add_patch(patches.Polygon([[12.2, 3.05], [13.2, 3.05], [13.6, 3.4], [12.6, 3.4]], closed=True, facecolor='#FDE047', edgecolor='#B45309', lw=1.0))
    ax.text(13.0, 2.65, "HFSS 3D FEM -> S3P", fontsize=7.5, fontweight='bold', color='#047857', ha='center')
    
    # ADS HB PAE 功率扫描曲线微缩
    ax.add_patch(patches.Rectangle((11.8, 0.95), 2.4, 1.4, facecolor='#FFFFFF', edgecolor='#CBD5E1', lw=0.8))
    px = np.linspace(12.0, 14.0, 20)
    py = 1.05 + 1.1 / (1 + np.exp(-(px - 12.8) * 6))
    ax.plot(px, py, color='#16A34A', lw=2.2)
    ax.text(13.0, 0.72, "PAE=69.27%, Pout=41.31dBm", fontsize=7.2, fontweight='bold', color='#15803D', ha='center')

    plt.savefig(png_path, dpi=300, bbox_inches='tight')
    plt.savefig(pdf_path, dpi=300, bbox_inches='tight')
    
    # 同步覆盖 paper_draft 资源目录
    for copy_dest in [
        Path(r"d:\study\research\project\HFSS\Growable_Irregular_Network\paper_draft\figures\Fig04_Framework_Pipeline.png"),
        Path(r"d:\study\research\project\HFSS\Growable_Irregular_Network\paper_draft\zh\figures\Fig04_Framework_Pipeline.png")
    ]:
        copy_dest.parent.mkdir(parents=True, exist_ok=True)
        import shutil
        shutil.copyfile(png_path, copy_dest)
        
    plt.close()
    print(f"[SUCCESS] 图 1 顶刊学术级全资产流程图已生成: {png_path}")

if __name__ == '__main__':
    draw_fig04()
