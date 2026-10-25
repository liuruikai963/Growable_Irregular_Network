# -*- coding: utf-8 -*-
"""
Figure: Skeleton Growth Decision Flowchart (骨架生长决策流程图)
IEEE Transactions on Microwave Theory and Techniques 跨左右双栏标准排版 (Full-Width Figure)
极简工科文字、词组化标签、零废话
四个水平演进阶段：实时状态 -> 目标牵引 -> 生长决策 -> 执行算法，带大信号 HB 代际反馈闭环
Author: 柳锐凯 (Ruikai Liu)
"""
import os
from pathlib import Path
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
import matplotlib.patches as patches

plt.rcParams['font.sans-serif'] = ['Microsoft YaHei', 'Arial', 'DejaVu Sans']
plt.rcParams['mathtext.fontset'] = 'cm'
plt.rcParams['axes.unicode_minus'] = False

OUT_DIR = Path(r"d:\study\research\project\HFSS\Growable_Irregular_Network\tools\figure_sources\methodology")
OUT_DIR.mkdir(parents=True, exist_ok=True)

# 顶刊经典微波工科配色
C_TEXT_MAIN = '#0F172A'      # 正文字体深板岩黑
C_TEXT_MUTED = '#475569'     # 次级说明深灰
C_BORDER = '#94A3B8'         # 稳重轮廓灰
C_ARROW_MAIN = '#2563EB'     # 主流向明亮皇家蓝
C_ARROW_BRANCH = '#D97706'   # 分流琥珀金
C_ARROW_LOOP = '#475569'     # 回环灰

# 各阶段容器底色与强调色
C_STAGE1_BG = '#F8FAFC'      # 阶段 1：极淡板岩灰
C_STAGE1_BORDER = '#64748B'  # 阶段 1 边框
C_STAGE1_HDR = '#334155'     # 阶段 1 标题色

C_STAGE2_BG = '#F0F9FF'      # 阶段 2：极淡天蓝
C_STAGE2_BORDER = '#0284C7'  # 阶段 2 边框
C_STAGE2_HDR = '#0369A1'     # 阶段 2 标题色

C_STAGE3_BG = '#FFFBEB'      # 阶段 3：极淡琥珀黄
C_STAGE3_BORDER = '#D97706'  # 阶段 3 边框
C_STAGE3_HDR = '#B45309'     # 阶段 3 标题色

C_STAGE4_BG = '#FFF1F2'      # 阶段 4：极淡绯红
C_STAGE4_BORDER = '#BE123C'  # 阶段 4 边框
C_STAGE4_HDR = '#9F1239'     # 阶段 4 标题色

def draw_skeleton_growth_decision_flowchart():
    # 尺寸设定为标准 IEEE Transactions 跨双栏规格：宽 7.1 英寸，高 2.2 英寸
    fig, ax = plt.subplots(figsize=(7.1, 2.25), dpi=300)
    fig.subplots_adjust(left=0.015, right=0.985, top=0.96, bottom=0.04)

    ax.set_xlim(0, 10.0)
    ax.set_ylim(0, 3.2)
    ax.axis('off')

    # 容器通用高度与四阶段 X 坐标
    y_card_bot = 0.62
    y_card_top = 3.10
    h_card = y_card_top - y_card_bot

    x_s1 = 0.35
    w_s1 = 1.95

    x_s2 = 2.75
    w_s2 = 1.95

    x_s3 = 5.15
    w_s3 = 2.10

    x_s4 = 7.65
    w_s4 = 2.05

    # =========================================================================
    # 阶段 1：实时状态 (Real-Time State)
    # =========================================================================
    # 外层容器卡片
    ax.add_patch(patches.FancyBboxPatch((x_s1, y_card_bot), w_s1, h_card,
                                        boxstyle="round,pad=0.02,rounding_size=0.08",
                                        facecolor=C_STAGE1_BG, edgecolor=C_STAGE1_BORDER, lw=1.2, zorder=1))
    # 阶段顶部徽标
    ax.text(x_s1 + w_s1/2, y_card_top - 0.22, "1. 实时状态感知",
            fontsize=8.2, fontweight='bold', color=C_STAGE1_HDR, ha='center', va='center', zorder=3)

    # 子模块 1-A: 漏极输出网络
    y_m1a = 1.80
    h_m1 = 0.85
    ax.add_patch(patches.FancyBboxPatch((x_s1 + 0.12, y_m1a), w_s1 - 0.24, h_m1,
                                        boxstyle="round,pad=0.01,rounding_size=0.06",
                                        facecolor='#FFFFFF', edgecolor='#94A3B8', lw=1.0, zorder=2))
    ax.text(x_s1 + w_s1/2, y_m1a + 0.52, "漏极输出网络", fontsize=7.2, fontweight='bold', color=C_TEXT_MAIN, ha='center', va='center', zorder=4)
    ax.text(x_s1 + w_s1/2, y_m1a + 0.24, "Drain OMN", fontsize=6.0, color=C_TEXT_MUTED, ha='center', va='center', zorder=4)

    # 子模块 1-B: 栅极输入网络
    y_m1b = 0.78
    ax.add_patch(patches.FancyBboxPatch((x_s1 + 0.12, y_m1b), w_s1 - 0.24, h_m1,
                                        boxstyle="round,pad=0.01,rounding_size=0.06",
                                        facecolor='#FFFFFF', edgecolor='#94A3B8', lw=1.0, zorder=2))
    ax.text(x_s1 + w_s1/2, y_m1b + 0.52, "栅极输入网络", fontsize=7.2, fontweight='bold', color=C_TEXT_MAIN, ha='center', va='center', zorder=4)
    ax.text(x_s1 + w_s1/2, y_m1b + 0.24, "Gate IMN", fontsize=6.0, color=C_TEXT_MUTED, ha='center', va='center', zorder=4)

    # =========================================================================
    # 阶段 2：目标牵引 (Target Pull Trajectory)
    # =========================================================================
    ax.add_patch(patches.FancyBboxPatch((x_s2, y_card_bot), w_s2, h_card,
                                        boxstyle="round,pad=0.02,rounding_size=0.08",
                                        facecolor=C_STAGE2_BG, edgecolor=C_STAGE2_BORDER, lw=1.2, zorder=1))
    ax.text(x_s2 + w_s2/2, y_card_top - 0.22, "2. 五频目标牵引",
            fontsize=8.2, fontweight='bold', color=C_STAGE2_HDR, ha='center', va='center', zorder=3)

    # 子模块 2-A: 漏极目标牵引
    ax.add_patch(patches.FancyBboxPatch((x_s2 + 0.12, y_m1a), w_s2 - 0.24, h_m1,
                                        boxstyle="round,pad=0.01,rounding_size=0.06",
                                        facecolor='#FFFFFF', edgecolor='#38BDF8', lw=1.0, zorder=2))
    ax.text(x_s2 + w_s2/2, y_m1a + 0.54, "漏极阻抗牵引", fontsize=7.2, fontweight='bold', color='#0284C7', ha='center', va='center', zorder=4)
    ax.text(x_s2 + w_s2/2, y_m1a + 0.24, r'$Z_{\mathrm{opt}}(f) \in \mathbb{C}^5$', fontsize=6.6, color=C_TEXT_MAIN, ha='center', va='center', zorder=4)

    # 子模块 2-B: 栅极目标牵引
    ax.add_patch(patches.FancyBboxPatch((x_s2 + 0.12, y_m1b), w_s2 - 0.24, h_m1,
                                        boxstyle="round,pad=0.01,rounding_size=0.06",
                                        facecolor='#FFFFFF', edgecolor='#38BDF8', lw=1.0, zorder=2))
    ax.text(x_s2 + w_s2/2, y_m1b + 0.54, "栅极复共轭匹配", fontsize=7.2, fontweight='bold', color='#0284C7', ha='center', va='center', zorder=4)
    ax.text(x_s2 + w_s2/2, y_m1b + 0.24, r'$\Gamma_{\mathrm{match}}(f) \in \mathbb{C}^5$', fontsize=6.6, color=C_TEXT_MAIN, ha='center', va='center', zorder=4)

    # 阶段 1 -> 阶段 2 导向箭头 (水平平行)
    ax.annotate('', xy=(x_s2, y_m1a + h_m1/2), xytext=(x_s1 + w_s1, y_m1a + h_m1/2),
                arrowprops=dict(arrowstyle='-|> ,head_width=0.22,head_length=0.32', color=C_ARROW_MAIN, lw=1.5))
    ax.annotate('', xy=(x_s2, y_m1b + h_m1/2), xytext=(x_s1 + w_s1, y_m1b + h_m1/2),
                arrowprops=dict(arrowstyle='-|> ,head_width=0.22,head_length=0.32', color=C_ARROW_MAIN, lw=1.5))

    # =========================================================================
    # 阶段 3：生长决策 (Priority Decision Tree)
    # =========================================================================
    ax.add_patch(patches.FancyBboxPatch((x_s3, y_card_bot), w_s3, h_card,
                                        boxstyle="round,pad=0.02,rounding_size=0.08",
                                        facecolor=C_STAGE3_BG, edgecolor=C_STAGE3_BORDER, lw=1.2, zorder=1))
    ax.text(x_s3 + w_s3/2, y_card_top - 0.22, "3. 生长决策判决",
            fontsize=8.2, fontweight='bold', color=C_STAGE3_HDR, ha='center', va='center', zorder=3)

    h_m3 = 0.56
    y_m3a = 2.05
    y_m3b = 1.41
    y_m3c = 0.77

    # 判据 1：偏置缺失
    ax.add_patch(patches.FancyBboxPatch((x_s3 + 0.12, y_m3a), w_s3 - 0.24, h_m3,
                                        boxstyle="round,pad=0.01,rounding_size=0.05",
                                        facecolor='#FFFFFF', edgecolor='#F59E0B', lw=1.0, zorder=2))
    ax.text(x_s3 + 0.22, y_m3a + h_m3/2, r'$\Delta\epsilon_{\mathrm{dc}} > 0$', fontsize=6.8, fontweight='bold', color='#B45309', va='center', zorder=4)
    ax.text(x_s3 + w_s3 - 0.20, y_m3a + h_m3/2, "偏置缺失", fontsize=6.6, color=C_TEXT_MAIN, ha='right', va='center', zorder=4)

    # 判据 2：谐波超标
    ax.add_patch(patches.FancyBboxPatch((x_s3 + 0.12, y_m3b), w_s3 - 0.24, h_m3,
                                        boxstyle="round,pad=0.01,rounding_size=0.05",
                                        facecolor='#FFFFFF', edgecolor='#F59E0B', lw=1.0, zorder=2))
    ax.text(x_s3 + 0.22, y_m3b + h_m3/2, r'$\Delta\epsilon_{\mathrm{harm}} > \epsilon_{\mathrm{h}}$', fontsize=6.8, fontweight='bold', color='#B45309', va='center', zorder=4)
    ax.text(x_s3 + w_s3 - 0.20, y_m3b + h_m3/2, "谐波超标", fontsize=6.6, color=C_TEXT_MAIN, ha='right', va='center', zorder=4)

    # 判据 3：基波失配
    ax.add_patch(patches.FancyBboxPatch((x_s3 + 0.12, y_m3c), w_s3 - 0.24, h_m3,
                                        boxstyle="round,pad=0.01,rounding_size=0.05",
                                        facecolor='#FFFFFF', edgecolor='#F59E0B', lw=1.0, zorder=2))
    ax.text(x_s3 + 0.22, y_m3c + h_m3/2, r'$\Delta\epsilon_{\mathrm{match}} > \epsilon_{\mathrm{m}}$', fontsize=6.8, fontweight='bold', color='#B45309', va='center', zorder=4)
    ax.text(x_s3 + w_s3 - 0.20, y_m3c + h_m3/2, "基波失配", fontsize=6.6, color=C_TEXT_MAIN, ha='right', va='center', zorder=4)

    # 阶段 2 -> 阶段 3 汇聚导向箭头
    ax.annotate('', xy=(x_s3, 1.70), xytext=(x_s2 + w_s2, 1.70),
                arrowprops=dict(arrowstyle='-|> ,head_width=0.22,head_length=0.32', color=C_ARROW_MAIN, lw=1.5))

    # =========================================================================
    # 阶段 4：执行算法 (Growth Operators)
    # =========================================================================
    ax.add_patch(patches.FancyBboxPatch((x_s4, y_card_bot), w_s4, h_card,
                                        boxstyle="round,pad=0.02,rounding_size=0.08",
                                        facecolor=C_STAGE4_BG, edgecolor=C_STAGE4_BORDER, lw=1.2, zorder=1))
    ax.text(x_s4 + w_s4/2, y_card_top - 0.22, "4. 具体执行算法",
            fontsize=8.2, fontweight='bold', color=C_STAGE4_HDR, ha='center', va='center', zorder=3)

    # 算法 1：偏置低通扼流
    ax.add_patch(patches.FancyBboxPatch((x_s4 + 0.12, y_m3a), w_s4 - 0.24, h_m3,
                                        boxstyle="round,pad=0.01,rounding_size=0.05",
                                        facecolor='#FFFFFF', edgecolor='#E11D48', lw=1.0, zorder=2))
    ax.text(x_s4 + w_s4/2, y_m3a + 0.35, "偏置低通扼流算法", fontsize=6.8, fontweight='bold', color='#BE123C', ha='center', va='center', zorder=4)
    ax.text(x_s4 + w_s4/2, y_m3a + 0.15, "高阻线 + 滤波电容", fontsize=5.6, color=C_TEXT_MUTED, ha='center', va='center', zorder=4)

    # 算法 2：谐波短路支节
    ax.add_patch(patches.FancyBboxPatch((x_s4 + 0.12, y_m3b), w_s4 - 0.24, h_m3,
                                        boxstyle="round,pad=0.01,rounding_size=0.05",
                                        facecolor='#FFFFFF', edgecolor='#E11D48', lw=1.0, zorder=2))
    ax.text(x_s4 + w_s4/2, y_m3b + 0.35, "谐波短路支节算法", fontsize=6.8, fontweight='bold', color='#BE123C', ha='center', va='center', zorder=4)
    ax.text(x_s4 + w_s4/2, y_m3b + 0.15, "黄金解耦面并联反解", fontsize=5.6, color=C_TEXT_MUTED, ha='center', va='center', zorder=4)

    # 算法 3：主干前向顺延
    ax.add_patch(patches.FancyBboxPatch((x_s4 + 0.12, y_m3c), w_s4 - 0.24, h_m3,
                                        boxstyle="round,pad=0.01,rounding_size=0.05",
                                        facecolor='#FFFFFF', edgecolor='#E11D48', lw=1.0, zorder=2))
    ax.text(x_s4 + w_s4/2, y_m3c + 0.35, "主干前向顺延算法", fontsize=6.8, fontweight='bold', color='#BE123C', ha='center', va='center', zorder=4)
    ax.text(x_s4 + w_s4/2, y_m3c + 0.15, "等 Q 阶梯阻抗闭合", fontsize=5.6, color=C_TEXT_MUTED, ha='center', va='center', zorder=4)

    # 阶段 3 -> 阶段 4 严格平行的三对分支箭头
    ax.annotate('', xy=(x_s4, y_m3a + h_m3/2), xytext=(x_s3 + w_s3, y_m3a + h_m3/2),
                arrowprops=dict(arrowstyle='-|> ,head_width=0.20,head_length=0.30', color='#E11D48', lw=1.4))
    ax.annotate('', xy=(x_s4, y_m3b + h_m3/2), xytext=(x_s3 + w_s3, y_m3b + h_m3/2),
                arrowprops=dict(arrowstyle='-|> ,head_width=0.20,head_length=0.30', color='#E11D48', lw=1.4))
    ax.annotate('', xy=(x_s4, y_m3c + h_m3/2), xytext=(x_s3 + w_s3, y_m3c + h_m3/2),
                arrowprops=dict(arrowstyle='-|> ,head_width=0.20,head_length=0.30', color='#E11D48', lw=1.4))

    # =========================================================================
    # 底部代际大信号 HB 仿真反馈闭环 (Feedback Loop)
    # =========================================================================
    y_loop = 0.22
    x_loop_start = x_s4 + w_s4/2
    x_loop_end = x_s1 + w_s1/2

    # 从阶段 4 底部引出折线向下 -> 水平折向左 -> 向上注入阶段 1
    ax.plot([x_loop_start, x_loop_start], [y_card_bot, y_loop], color=C_ARROW_LOOP, lw=1.3, ls='--', zorder=2)
    ax.plot([x_loop_start, x_loop_end], [y_loop, y_loop], color=C_ARROW_LOOP, lw=1.3, ls='--', zorder=2)
    ax.annotate('', xy=(x_loop_end, y_card_bot), xytext=(x_loop_end, y_loop),
                arrowprops=dict(arrowstyle='-|> ,head_width=0.20,head_length=0.30', color=C_ARROW_LOOP, lw=1.3, ls='--'))

    # 回环注释文字（极简居中）
    ax.text(5.0, y_loop + 0.12, "大信号 HB 仿真代际反馈 (HB Feedback Loop)",
            fontsize=6.2, color=C_TEXT_MUTED, ha='center', va='bottom', zorder=4)

    # 保存文件
    png_path = OUT_DIR / "Fig01_Skeleton_Growth_Decision_Flowchart.png"
    pdf_path = OUT_DIR / "Fig01_Skeleton_Growth_Decision_Flowchart.pdf"
    plt.savefig(png_path, dpi=300, bbox_inches='tight')
    plt.savefig(pdf_path, bbox_inches='tight')
    plt.close()
    print(f"Generated successfully: {png_path}")

if __name__ == '__main__':
    draw_skeleton_growth_decision_flowchart()
