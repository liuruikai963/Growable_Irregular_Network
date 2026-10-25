# -*- coding: utf-8 -*-
"""
Figure 2: Potential-Driven Adaptive Growth Operators (自适应生长算子体系示意图)
展示两大核心生长算子:
(a) 主干前向顺延生长机制 (Forward Cascade Growth: 一节后面直接顺延追加一节)
(b) 谐波短路支节靶向接入机制 (Targeted Harmonic Stub Insertion: λg/4 谐波短路自吸收)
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
from matplotlib.patches import FancyBboxPatch, Rectangle, Circle
import numpy as np

plt.rcParams['font.sans-serif'] = ['Microsoft YaHei', 'Arial', 'DejaVu Sans']
plt.rcParams['mathtext.fontset'] = 'cm'
plt.rcParams['axes.unicode_minus'] = False

OUT_DIR = Path(r"d:\study\research\project\HFSS\Growable_Irregular_Network\tools\figure_sources\methodology\Fig02_Growth_Pruning")
OUT_DIR.mkdir(parents=True, exist_ok=True)
ZH_FIG_DIR = Path(r"d:\study\research\project\HFSS\Growable_Irregular_Network\paper_draft\zh\figures")
ZH_FIG_DIR.mkdir(parents=True, exist_ok=True)
PAPER_FIG_DIR = Path(r"d:\study\research\project\HFSS\Growable_Irregular_Network\paper_draft\figures")
PAPER_FIG_DIR.mkdir(parents=True, exist_ok=True)

# 顶刊经典配色
C_BG = '#FFFFFF'
C_FRAME = '#CBD5E1'
C_TITLE = '#0F172A'
C_TEXT = '#1E293B'
C_MUTED = '#475569'
C_DARK_BLUE = '#1E293B'
C_ACCENT_BLUE = '#2563EB'
C_COPPER = '#D97706'
C_COPPER_LIGHT = '#FDE68A'
C_COPPER_EDGE = '#92400E'
C_CRIMSON = '#BE123C'
C_GREEN = '#16A34A'

def draw_fig02():
    fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(16.0, 6.2), dpi=300)
    fig.patch.set_facecolor(C_BG)

    for ax in [ax1, ax2]:
        ax.set_facecolor(C_BG)
        ax.axis('off')

    # =========================================================================
    # 子图 (a): 主干前向顺延生长机制 (Forward Cascade Growth)
    # =========================================================================
    ax1.set_xlim(0, 10.0)
    ax1.set_ylim(0, 7.5)

    # 外框卡片
    ax1.add_patch(FancyBboxPatch((0.15, 0.15), 9.7, 7.2,
                                 boxstyle='Round,pad=0.05,rounding_size=0.12',
                                 facecolor='#F8FAFC', edgecolor=C_FRAME, lw=1.2))

    # 子图大标题
    ax1.text(5.0, 7.05, "(a) 主干前向顺延生长算子 (Forward Cascade Growth)",
             fontsize=11.5, fontweight='bold', color=C_TITLE, ha='center', va='top')
    ax1.text(5.0, 6.70, "由等 Q 导纳残差驱动，在当前末端直接顺延追加新微带节",
             fontsize=8.5, color=C_MUTED, ha='center', va='top')

    # Step 0: 最简单微带胚胎
    y_s0 = 5.30
    ax1.text(0.6, y_s0 + 0.35, "步骤 0: 初始最简主干胚胎 (1 节微带)", fontsize=8.8, fontweight='bold', color=C_DARK_BLUE)
    # 绘制单微带
    ax1.add_patch(Rectangle((2.0, y_s0 - 0.25), 3.0, 0.50,
                            facecolor=C_COPPER, edgecolor=C_COPPER_EDGE, lw=1.2, zorder=5))
    ax1.text(3.5, y_s0, r"$\mathrm{TL}_1\ (W_1, L_1)$", fontsize=8.2, fontweight='bold', color='#FFFFFF', ha='center', va='center', zorder=6)
    # 端口标注
    ax1.plot([1.3, 2.0], [y_s0, y_s0], color='#64748B', lw=1.8, ls='--')
    ax1.text(1.2, y_s0, "Drain\n(Port 1)", fontsize=7.2, color=C_MUTED, ha='right', va='center')
    ax1.text(5.5, y_s0, r"残差 $\Delta Y_{\mathrm{match}} > \epsilon$", fontsize=7.8, color=C_CRIMSON, fontweight='bold', va='center')

    # 顺延生长驱动箭头
    ax1.annotate('', xy=(3.5, 4.45), xytext=(3.5, 4.85),
                 arrowprops=dict(arrowstyle='->', lw=2.0, color=C_ACCENT_BLUE, mutation_scale=14))
    ax1.text(3.7, 4.65, "末端顺延追加生长", fontsize=7.8, color=C_ACCENT_BLUE, fontweight='bold', va='center')

    # Step 1: 顺延追加第 2 节
    y_s1 = 3.65
    ax1.text(0.6, y_s1 + 0.38, "步骤 1: 末端顺延生长出第 2 节阶梯", fontsize=8.8, fontweight='bold', color=C_DARK_BLUE)
    ax1.add_patch(Rectangle((2.0, y_s1 - 0.25), 2.2, 0.50,
                            facecolor=C_COPPER, edgecolor=C_COPPER_EDGE, lw=1.2, zorder=5))
    ax1.text(3.1, y_s1, r"$\mathrm{TL}_1$", fontsize=8.2, fontweight='bold', color='#FFFFFF', ha='center', va='center', zorder=6)
    # 新生节
    ax1.add_patch(Rectangle((4.2, y_s1 - 0.18), 2.4, 0.36,
                            facecolor='#F59E0B', edgecolor=C_CRIMSON, lw=1.4, ls='--', zorder=5))
    ax1.text(5.4, y_s1, r"$\mathrm{TL}_2\ (W_2, L_2)$ [新生]", fontsize=7.8, fontweight='bold', color='#FFFFFF', ha='center', va='center', zorder=6)
    ax1.text(7.0, y_s1, r"级联等 $Q$ 台阶计算", fontsize=7.8, color=C_MUTED, va='center')

    # 进一步顺延生长箭头
    ax1.annotate('', xy=(3.5, 2.75), xytext=(3.5, 3.15),
                 arrowprops=dict(arrowstyle='->', lw=2.0, color=C_ACCENT_BLUE, mutation_scale=14))
    ax1.text(3.7, 2.95, "连续顺延迭代至带宽闭环", fontsize=7.8, color=C_ACCENT_BLUE, fontweight='bold', va='center')

    # Step 2: 最终级联成型的 4 阶递减等 Q 主干
    y_s2 = 1.65
    ax1.text(0.6, y_s2 + 0.48, "步骤 2: 自主涌现 4 阶等 Q 递减阻抗主干", fontsize=8.8, fontweight='bold', color=C_DARK_BLUE)
    w_list = [0.60, 0.44, 0.32, 0.24]
    l_list = [1.6, 1.4, 1.3, 1.2]
    x_curr = 1.8
    labels = [r"$\mathrm{TL}_1$", r"$\mathrm{TL}_2$", r"$\mathrm{TL}_3$", r"$\mathrm{TL}_4$"]
    for i, (w_t, l_t, lbl) in enumerate(zip(w_list, l_list, labels)):
        ax1.add_patch(Rectangle((x_curr, y_s2 - w_t/2), l_t, w_t,
                                facecolor=C_COPPER, edgecolor=C_COPPER_EDGE, lw=1.2, zorder=5))
        ax1.text(x_curr + l_t/2, y_s2, lbl, fontsize=7.8, fontweight='bold', color='#FFFFFF', ha='center', va='center', zorder=6)
        x_curr += l_t

    # 终端隔直输出
    ax1.plot([x_curr, x_curr + 0.8], [y_s2, y_s2], color='#64748B', lw=1.8, ls='--')
    ax1.text(x_curr + 0.9, y_s2, "RF Out\n(50 Ω)", fontsize=7.2, color=C_MUTED, ha='left', va='center')

    ax1.text(5.0, 0.52, "核心机理: 拒斥中间切断裂变，以等 Q 导纳解析步长实现前向级联延伸",
             fontsize=8.0, fontweight='bold', color=C_DARK_BLUE, ha='center', va='center')

    # =========================================================================
    # 子图 (b): 谐波短路支节靶向接入机制 (Targeted Harmonic Stub Insertion)
    # =========================================================================
    ax2.set_xlim(0, 10.0)
    ax2.set_ylim(0, 7.5)

    # 外框卡片
    ax2.add_patch(FancyBboxPatch((0.15, 0.15), 9.7, 7.2,
                                 boxstyle='Round,pad=0.05,rounding_size=0.12',
                                 facecolor='#F8FAFC', edgecolor=C_FRAME, lw=1.2))

    # 子图大标题
    ax2.text(5.0, 7.05, r"(b) 谐波陷波支节靶向接入算子 (Harmonic Stub Insertion)",
             fontsize=11.5, fontweight='bold', color=C_TITLE, ha='center', va='top')
    ax2.text(5.0, 6.70, r"在 $D_{\mathrm{stub}} \approx \lambda_g(2f_0)/4$ 处垂直接入，实现二次谐波自吸收",
             fontsize=8.5, color=C_MUTED, ha='center', va='top')

    y_mid = 3.60
    # 绘制主干微带
    ax2.add_patch(Rectangle((1.5, y_mid - 0.28), 7.0, 0.56,
                            facecolor=C_COPPER, edgecolor=C_COPPER_EDGE, lw=1.2, zorder=5))
    ax2.text(2.6, y_mid, "主干传输线 (Trunk Line)", fontsize=8.2, fontweight='bold', color='#FFFFFF', ha='center', va='center', zorder=6)

    # 漏极端
    ax2.plot([0.8, 1.5], [y_mid, y_mid], color='#64748B', lw=2.0, ls='--')
    ax2.text(0.7, y_mid, "Drain\n(管芯参考面)", fontsize=7.5, color=C_MUTED, ha='right', va='center')

    # 负载端
    ax2.plot([8.5, 9.2], [y_mid, y_mid], color='#64748B', lw=2.0, ls='--')
    ax2.text(9.3, y_mid, "RF Out\n(负载终端)", fontsize=7.5, color=C_MUTED, ha='left', va='center')

    # 谐波支节接入点坐标
    x_tap = 4.80
    w_stub = 0.40
    l_stub = 2.10

    # 谐波短路支节
    ax2.add_patch(Rectangle((x_tap - w_stub/2, y_mid + 0.28), w_stub, l_stub,
                            facecolor='#2563EB', edgecolor='#1E3A8A', lw=1.4, zorder=7))
    ax2.text(x_tap, y_mid + 0.28 + l_stub/2, r"$\mathrm{Stub}_{2f_0}$" + "\n" + r"$(W_s, L_s)$",
             fontsize=7.8, fontweight='bold', color='#FFFFFF', ha='center', va='center', zorder=8)

    # 支节末端开路/短路特征
    ax2.plot([x_tap - 0.35, x_tap + 0.35], [y_mid + 0.28 + l_stub, y_mid + 0.28 + l_stub],
             color=C_CRIMSON, lw=2.2, zorder=9)
    ax2.text(x_tap, y_mid + 0.28 + l_stub + 0.22, r"开路终端 $\to$ 根部短路 ($Z_{2f_0} \approx 0$)",
             fontsize=7.5, fontweight='bold', color=C_CRIMSON, ha='center', va='bottom')

    # 物理距离标注
    # D_stub: 从管芯到接入点的距离
    y_dim = y_mid - 0.70
    ax2.annotate('', xy=(1.5, y_dim), xytext=(x_tap, y_dim),
                 arrowprops=dict(arrowstyle='<->', color='#0284C7', lw=1.3))
    ax2.text((1.5 + x_tap)/2, y_dim - 0.26, r"$D_{\mathrm{stub}} \approx \lambda_g(2f_0) / 4$",
             fontsize=8.5, fontweight='bold', color='#0284C7', ha='center', va='top')

    # 支节长度标注
    x_dim = x_tap + 0.65
    ax2.annotate('', xy=(x_dim, y_mid + 0.28), xytext=(x_dim, y_mid + 0.28 + l_stub),
                 arrowprops=dict(arrowstyle='<->', color='#0284C7', lw=1.3))
    ax2.text(x_dim + 0.15, y_mid + 0.28 + l_stub/2, r"$L_{\mathrm{stub}} \approx \lambda_g / 4$",
             fontsize=8.5, fontweight='bold', color='#0284C7', ha='left', va='center')

    # 波形整形反哺说明
    ax2.add_patch(FancyBboxPatch((1.0, 0.85), 8.0, 1.20,
                                 boxstyle='Round,pad=0.04,rounding_size=0.10',
                                 facecolor='#EFF6FF', edgecolor='#93C5FD', lw=1.0))
    ax2.text(5.0, 1.70, "[物理陷波机制]", fontsize=8.2, fontweight='bold', color=C_ACCENT_BLUE, ha='center', va='top')
    ax2.text(5.0, 1.40, r"二次谐波入射在 $x_{\mathrm{tap}}$ 处遭受完全全反射，杜绝基波-谐波电压电流交叠，" + "\n" +
                        r"实现在额定频带 2.6–4.0 GHz 内高能效连续 Class-F 动态波形整形锁定。",
             fontsize=7.8, color=C_TEXT, ha='center', va='top')

    plt.tight_layout()
    png_path = OUT_DIR / "Fig02_Growth_Operators.png"
    pdf_path = OUT_DIR / "Fig02_Growth_Operators.pdf"
    plt.savefig(png_path, dpi=300, bbox_inches='tight', facecolor=C_BG)
    plt.savefig(pdf_path, dpi=300, bbox_inches='tight', facecolor=C_BG)
    plt.close(fig)

    print(f"[OK] Fig02 生长算子图生成完毕: {png_path}")

    # 同步分发
    for target_dir in [ZH_FIG_DIR, PAPER_FIG_DIR]:
        shutil.copyfile(png_path, target_dir / "Fig02_Growth_Operators.png")
        shutil.copyfile(pdf_path, target_dir / "Fig02_Growth_Operators.pdf")
        # 也保留原名字作为兼容备份
        shutil.copyfile(png_path, target_dir / "Fig02a_Growth_Fission.png")
        shutil.copyfile(png_path, target_dir / "Fig02_Harmonic_Trap_Growth.png")
    print(f"[OK] 同步分发至论文图库目录完成！")

if __name__ == '__main__':
    draw_fig02()
