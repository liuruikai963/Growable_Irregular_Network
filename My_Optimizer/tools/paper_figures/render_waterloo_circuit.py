# -*- coding: utf-8 -*-
"""
Render Chen et al. [8] (IEEE T-MTT 2026) Benchmark Circuit Schematic & Layout
(Chen 等 [8] 演化微带匹配网络原理图与物理版图高清渲染脚本)
项目负责人: 柳锐凯
文献源:
  Yuxuan Chen et al., "Automated Broadband Power Amplifier Design via Circuit-Graph Evolution
  and Layout-Aware Synthesis", IEEE Trans. Microw. Theory Techn., 2026. (Fig. 11 & Fig. 13)
"""

import os
import sys
import math
import shutil
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
import matplotlib.patches as patches

# 配置中文与英文字体
plt.rcParams['font.sans-serif'] = ['Microsoft YaHei', 'SimHei', 'DejaVu Sans', 'Arial']
plt.rcParams['axes.unicode_minus'] = False


def _draw_ads_mlin(ax, cx, cy, width, height, name, w_val, l_val, orientation='horizontal'):
    """绘制 Keysight ADS 工业级微带线 MLIN 原理图矩形框符号 (黄底橙框 + 参数标注)"""
    box = patches.Rectangle((cx - width/2.0, cy - height/2.0), width, height,
                            fc='#FFF9C4', ec='#F57F17', lw=1.3, zorder=3)
    ax.add_patch(box)
    if orientation == 'horizontal':
        ax.plot([cx - width/2.0 + 0.15, cx + width/2.0 - 0.15], [cy, cy], color='#F57F17', lw=1.0, linestyle=':')
        ax.text(cx, cy + height/2.0 + 0.22, f"MLIN: {name}", ha='center', va='bottom', fontsize=8.2, fontweight='bold', color='#263238')
        ax.text(cx, cy - height/2.0 - 0.22, f"W={w_val:.3f} mm\nL={l_val:.3f} mm",
                ha='center', va='top', fontsize=7.6, color='#0277BD', fontweight='bold')
    else:
        ax.plot([cx, cx], [cy - height/2.0 + 0.15, cy + height/2.0 - 0.15], color='#F57F17', lw=1.0, linestyle=':')
        ax.text(cx + width/2.0 + 0.22, cy, f"MLIN: {name}\nW={w_val:.3f} mm\nL={l_val:.3f} mm",
                ha='left', va='center', fontsize=7.6, color='#0277BD', fontweight='bold')


def _draw_port_symbol(ax, px, py, port_label, desc, color, align='left'):
    """绘制高频端口符号 (对标 ADS 端口规范)"""
    circ = patches.Circle((px, py), 0.28, fc=color, ec='#000000', lw=1.2, zorder=6)
    ax.add_patch(circ)
    ax.text(px, py, port_label.replace("Port ", "P"), ha='center', va='center', fontsize=8.0, fontweight='bold', color='#FFFFFF', zorder=7)

    ha_val = 'right' if align == 'left' else 'left' if align == 'right' else 'center'
    offset_x = -0.45 if align == 'left' else 0.45 if align == 'right' else 0.0
    offset_y = 0.55 if align == 'top' else -0.55 if align == 'bottom' else 0.0

    ax.text(px + offset_x, py + offset_y, f"[{port_label}]\n{desc}",
            ha=ha_val, va='center', fontsize=8.0, fontweight='bold', color=color)


def render_waterloo_circuit(save_path: str, dpi: int = 300):
    fig, (ax_sch, ax_lay) = plt.subplots(2, 1, figsize=(16.0, 14.8), dpi=dpi)
    fig.patch.set_facecolor('#F8F9FA')

    # =========================================================================
    # 视角 A: 原理图拓扑符号视角 (Schematic View, Keysight ADS 工业级标准规范)
    # =========================================================================
    ax_sch.set_facecolor('#FFFFFF')
    ax_sch.set_xlim(-1.2, 17.2)
    ax_sch.set_ylim(-4.2, 10.5)
    ax_sch.axis('off')

    # 外框
    rect_border_a = patches.FancyBboxPatch((-0.9, -3.9), 17.8, 14.1, boxstyle="round,pad=0.2",
                                          ec='#B0BEC5', fc='#FFFFFF', lw=1.5)
    ax_sch.add_patch(rect_border_a)
    ax_sch.text(-0.4, 9.8, "View (a) Chen 等 [8] 演化微带匹配网络原理图拓扑 (Schematic View, Keysight ADS 工业规范)",
                fontsize=11.5, fontweight='bold', color='#1A237E', ha='left', va='top')
    ax_sch.text(-0.4, 9.2, "文献出处: Y. Chen et al., IEEE T-MTT 2026 (9 根离散矩形微带阶梯级联, 纯无源二端口无直流通路)",
                fontsize=8.5, color='#546E7A', ha='left', va='top')

    # 主干水平基准线 y = 2.8
    y_main = 2.8

    # 1. 绘制 Port 1 (GaN 漏极接口)
    p1_x = 0.5
    _draw_port_symbol(ax_sch, p1_x, y_main, "Port 1", "Drain (管芯漏极接口)\nCGH40010F 宽带 Z_opt", '#1976D2', 'left')

    # 2. 主干段各微带矩形块 (ADS MLIN) 布局
    # TL1: 极宽低阻段 (W=10.000, L=1.758)
    tl1_cx = 2.2
    _draw_ads_mlin(ax_sch, tl1_cx, y_main, 1.4, 0.85, "TL1", 10.000, 1.758, 'horizontal')
    ax_sch.plot([p1_x + 0.3, tl1_cx - 0.7], [y_main, y_main], color='#37474F', lw=2.0)

    # TL6: 阶梯阻抗变换段 (W=2.886, L=6.712)
    tl6_cx = 4.3
    _draw_ads_mlin(ax_sch, tl6_cx, y_main, 1.4, 0.85, "TL6", 2.886, 6.712, 'horizontal')
    ax_sch.plot([tl1_cx + 0.7, tl6_cx - 0.7], [y_main, y_main], color='#37474F', lw=2.0)
    ax_sch.plot((tl1_cx + 0.7 + tl6_cx - 0.7)/2.0, y_main, 'o', color='#263238', markersize=4.5, zorder=5)

    # TL9: 阶梯微带连接 (W=1.317, L=1.041)
    tl9_cx = 6.4
    _draw_ads_mlin(ax_sch, tl9_cx, y_main, 1.4, 0.85, "TL9", 1.317, 1.041, 'horizontal')
    ax_sch.plot([tl6_cx + 0.7, tl9_cx - 0.7], [y_main, y_main], color='#37474F', lw=2.0)
    ax_sch.plot((tl6_cx + 0.7 + tl9_cx - 0.7)/2.0, y_main, 'o', color='#263238', markersize=4.5, zorder=5)

    # 第一个 T 接头 (Tee 1 节点: 下挂 TL7 开路谐波陷阱)
    tee1_x = 7.7
    ax_sch.plot([tl9_cx + 0.7, tee1_x], [y_main, y_main], color='#37474F', lw=2.0)
    ax_sch.plot(tee1_x, y_main, 'o', color='#E65100', markersize=6.0, zorder=5)
    ax_sch.text(tee1_x, y_main + 0.35, "Tee 1", ha='center', va='bottom', fontsize=7.5, color='#BF360C', fontweight='bold')

    # TL7 (二次谐波开路陷阱, 垂直向下: W=1.455, L=5.409)
    tl7_cy = y_main - 2.2
    _draw_ads_mlin(ax_sch, tee1_x, tl7_cy, 0.85, 1.6, "TL7", 1.455, 5.409, 'vertical')
    ax_sch.plot([tee1_x, tee1_x], [y_main, tl7_cy + 0.8], color='#37474F', lw=2.0)
    # TL7 开路端标记
    y_open1 = tl7_cy - 0.8
    ax_sch.plot([tee1_x, tee1_x], [tl7_cy - 0.8, y_open1 - 0.4], color='#37474F', lw=2.0)
    ax_sch.plot(tee1_x, y_open1 - 0.4, 'o', mfc='#FFFFFF', mec='#D32F2F', mew=1.8, markersize=5.0, zorder=6)
    ax_sch.text(tee1_x, y_open1 - 0.7, "开路反射端\n(二次谐波陷阱)", ha='center', va='top', fontsize=7.5, color='#D32F2F', fontweight='bold')

    # TL8: 中间阻抗匹配微带 (W=0.830, L=1.810)
    tl8_cx = 9.2
    _draw_ads_mlin(ax_sch, tl8_cx, y_main, 1.3, 0.85, "TL8", 0.830, 1.810, 'horizontal')
    ax_sch.plot([tee1_x, tl8_cx - 0.65], [y_main, y_main], color='#37474F', lw=2.0)

    # TL2: 中间阻抗平缓过渡 (W=2.056, L=3.007)
    tl2_cx = 11.0
    _draw_ads_mlin(ax_sch, tl2_cx, y_main, 1.3, 0.85, "TL2", 2.056, 3.007, 'horizontal')
    ax_sch.plot([tl8_cx + 0.65, tl2_cx - 0.65], [y_main, y_main], color='#37474F', lw=2.0)
    ax_sch.plot((tl8_cx + 0.65 + tl2_cx - 0.65)/2.0, y_main, 'o', color='#263238', markersize=4.5, zorder=5)

    # 第二个 T 接头 (Tee 2 节点: 上挂 TL5 偏置/开路枝节)
    tee2_x = 12.3
    ax_sch.plot([tl2_cx + 0.65, tee2_x], [y_main, y_main], color='#37474F', lw=2.0)
    ax_sch.plot(tee2_x, y_main, 'o', color='#E65100', markersize=6.0, zorder=5)
    ax_sch.text(tee2_x, y_main - 0.35, "Tee 2", ha='center', va='top', fontsize=7.5, color='#BF360C', fontweight='bold')

    # TL5 (上挂枝节微带: W=1.500, L=6.217)
    tl5_cy = y_main + 2.5
    _draw_ads_mlin(ax_sch, tee2_x, tl5_cy, 0.85, 1.6, "TL5", 1.500, 6.217, 'vertical')
    ax_sch.plot([tee2_x, tee2_x], [y_main, tl5_cy - 0.8], color='#37474F', lw=2.0)
    y_open2 = tl5_cy + 0.8
    ax_sch.plot([tee2_x, tee2_x], [tl5_cy + 0.8, y_open2 + 0.4], color='#37474F', lw=2.0)
    # 标注缺陷: 无隔直电容、无接地旁路电容
    ax_sch.plot(tee2_x, y_open2 + 0.4, 'o', mfc='#FFFFFF', mec='#C2185B', mew=1.8, markersize=5.0, zorder=6)
    ax_sch.text(tee2_x, y_open2 + 0.7, "Port 3 (未集成对地旁路电容)\n[缺陷: 缺乏 C_Bypass 虚地滤波]",
                ha='center', va='bottom', fontsize=7.5, color='#C2185B', fontweight='bold')

    # TL3: 主干终段过渡微带 (W=1.389, L=2.800)
    tl3_cx = 13.8
    _draw_ads_mlin(ax_sch, tl3_cx, y_main, 1.3, 0.85, "TL3", 1.389, 2.800, 'horizontal')
    ax_sch.plot([tee2_x, tl3_cx - 0.65], [y_main, y_main], color='#37474F', lw=2.0)

    # TL4: 50Ω 匹配微带 (W=1.660, L=5.084)
    tl4_cx = 15.5
    _draw_ads_mlin(ax_sch, tl4_cx, y_main, 1.3, 0.85, "TL4", 1.660, 5.084, 'horizontal')
    ax_sch.plot([tl3_cx + 0.65, tl4_cx - 0.65], [y_main, y_main], color='#37474F', lw=2.0)
    ax_sch.plot((tl3_cx + 0.65 + tl4_cx - 0.65)/2.0, y_main, 'o', color='#263238', markersize=4.5, zorder=5)

    # 8. 绘制 Port 2 (RF Out 50Ω 输出接口)
    p2_x = 16.6
    ax_sch.plot([tl4_cx + 0.65, p2_x - 0.3], [y_main, y_main], color='#37474F', lw=2.0)
    _draw_port_symbol(ax_sch, p2_x, y_main, "Port 2", "RF Out 50Ω 射频输出\n(无串联隔直电容 C_Block)", '#388E3C', 'right')

    # 顶部黄色警告条: 突出无源二端口缺陷
    warn_box = patches.FancyBboxPatch((1.5, 7.5), 14.0, 1.3, boxstyle="round,pad=0.15",
                                     fc='#FFF3E0', ec='#FF9800', lw=1.2)
    ax_sch.add_patch(warn_box)
    ax_sch.text(8.5, 8.15,
                "【架构缺陷严密对标】\n"
                "1. 纯无源二端口网络: 缺失隔直电容 C_Block 与旁路对地电容 C_Bypass，工程上必须外挂理想 Bias-Tee 供电；\n"
                "2. 9 段矩形阶梯直角跳跃: 存在严重直角边缘场突变与 92.71 fF 寄生电容，引发高频电流拥挤与反射损耗。",
                ha='center', va='center', fontsize=8.0, color='#E65100', fontweight='bold')

    # =========================================================================
    # 视角 B: 真实物理版图几何视角 (Physical Layout View, 对标 Fig. 13(d))
    # =========================================================================
    ax_lay.set_facecolor('#FFFFFF')
    ax_lay.set_xlim(-4.0, 32.0)
    ax_lay.set_ylim(-11.5, 12.0)
    ax_lay.set_aspect('equal')
    ax_lay.axis('off')

    # 外框
    rect_border_b = patches.FancyBboxPatch((-3.5, -11.0), 35.0, 22.5, boxstyle="round,pad=0.2",
                                          ec='#B0BEC5', fc='#FFFFFF', lw=1.5)
    ax_lay.add_patch(rect_border_b)
    ax_lay.text(-3.0, 10.5, "View (b) Chen 等 [8] 离散矩形微带物理版图 (对标 IEEE T-MTT 2026 Fig. 13(d))",
                fontsize=11.5, fontweight='bold', color='#1A237E', ha='left', va='top')

    # 绘制介质基板背景 (Rogers RO4003C: Er=3.55, H=0.813mm, 32 mil)
    sub_box = patches.Rectangle((-2.5, -10.5), 33.0, 21.0, fc='#F9FBE7', ec='#C0CA33', lw=1.5, linestyle='--')
    ax_lay.add_patch(sub_box)
    ax_lay.text(-2.0, -9.8, "介质基板: Rogers RO4003C (Er=3.55, H=0.813mm / 32mil, 1oz Cu, 实物尺寸 80.4×55.0 mm)",
                fontsize=8.5, color='#827717', fontweight='bold')

    # 铜箔基准配色 (微波镀金/铜箔微带质感)
    cu_color = '#E65100'       # 主铜箔深橙色
    cu_edge = '#BF360C'
    junction_color = '#FFB74D' # 接头区域浅橙色 (对标原论文中半透明接头图层)

    # 物理版图按真实尺寸 (mm) 逐段布局:
    # 1. 漏极焊盘与引线界面 (Landing Pad, Fig. 11 & Fig. 13(d))
    pad_w = 12.0
    pad_l = 1.2
    pad_rect = patches.Rectangle((-pad_l, -pad_w/2.0), pad_l, pad_w, fc='#D84315', ec='#BF360C', lw=1.0)
    ax_lay.add_patch(pad_rect)
    ax_lay.text(-pad_l - 0.4, 0, "Port 1\n(Drain)", ha='right', va='center', fontsize=8.5, fontweight='bold', color='#BF360C')

    # 2. TL1 (W=10.000, L=1.758 mm)
    cur_x = 0.0
    tl1_w, tl1_l = 10.000, 1.758
    r_tl1 = patches.Rectangle((cur_x, -tl1_w/2.0), tl1_l, tl1_w, fc=cu_color, ec=cu_edge, lw=1.2)
    ax_lay.add_patch(r_tl1)
    ax_lay.text(cur_x + tl1_l/2.0, tl1_w/2.0 + 0.4, f"TL1\nW=10.00\nL=1.76", ha='center', va='bottom', fontsize=7.5, fontweight='bold', color='#BF360C')
    cur_x += tl1_l

    # 3. TL6 (W=2.886, L=6.712 mm)
    tl6_w, tl6_l = 2.886, 6.712
    r_tl6 = patches.Rectangle((cur_x, -tl6_w/2.0), tl6_l, tl6_w, fc=cu_color, ec=cu_edge, lw=1.2)
    ax_lay.add_patch(r_tl6)
    ax_lay.text(cur_x + tl6_l/2.0, -tl6_w/2.0 - 0.4, f"TL6: W=2.886, L=6.712 mm", ha='center', va='top', fontsize=7.5, fontweight='bold', color='#E65100')
    cur_x += tl6_l

    # 4. 第一接头区域 (Tee 1 / Cross 区域, TL9 连接)
    j1_l = 1.5
    j1_w = tl6_w
    r_j1 = patches.Rectangle((cur_x, -j1_w/2.0), j1_l, j1_w, fc=junction_color, ec=cu_edge, lw=1.0)
    ax_lay.add_patch(r_j1)

    # 垂直向下支节: TL7 (W=1.455, L=5.409 mm) 开路谐波陷阱
    tl7_w, tl7_l = 1.455, 5.409
    r_tl7 = patches.Rectangle((cur_x + (j1_l - tl7_w)/2.0, -j1_w/2.0 - tl7_l), tl7_w, tl7_l, fc=cu_color, ec=cu_edge, lw=1.2)
    ax_lay.add_patch(r_tl7)
    ax_lay.text(cur_x + j1_l/2.0 + 1.2, -j1_w/2.0 - tl7_l/2.0, f"TL7 (谐波陷阱)\nW=1.455 mm\nL=5.409 mm\n(开路反射端)",
                ha='left', va='center', fontsize=7.5, fontweight='bold', color='#1B5E20')
    cur_x += j1_l

    # 5. 中间过渡段: TL8 (W=0.830, L=1.810) + TL2 (W=2.056, L=3.007)
    tl8_w, tl8_l = 0.830, 1.810
    r_tl8 = patches.Rectangle((cur_x, -tl8_w/2.0), tl8_l, tl8_w, fc=cu_color, ec=cu_edge, lw=1.0)
    ax_lay.add_patch(r_tl8)
    cur_x += tl8_l

    tl2_w, tl2_l = 2.056, 3.007
    r_tl2 = patches.Rectangle((cur_x, -tl2_w/2.0), tl2_l, tl2_w, fc=cu_color, ec=cu_edge, lw=1.2)
    ax_lay.add_patch(r_tl2)
    ax_lay.text(cur_x + tl2_l/2.0, -tl2_w/2.0 - 0.4, f"TL2 (阶梯)\nW=2.056, L=3.007", ha='center', va='top', fontsize=7.5, color='#4A148C')
    cur_x += tl2_l

    # 6. 第二接头区域 (Tee 2: 上引直流偏置支路 TL5)
    j2_l = 1.8
    j2_w = tl2_w
    r_j2 = patches.Rectangle((cur_x, -j2_w/2.0), j2_l, j2_w, fc=junction_color, ec=cu_edge, lw=1.0)
    ax_lay.add_patch(r_j2)

    # 垂直向上支路: TL5 (W=1.500, L=6.217 mm) 到 Port 3 (Bias)
    tl5_w, tl5_l = 1.500, 6.217
    r_tl5 = patches.Rectangle((cur_x + (j2_l - tl5_w)/2.0, j2_w/2.0), tl5_w, tl5_l, fc=cu_color, ec=cu_edge, lw=1.2)
    ax_lay.add_patch(r_tl5)
    ax_lay.text(cur_x + j2_l/2.0, j2_w/2.0 + tl5_l + 0.4, "Port 3 (Bias VDD)\nTL5: W=1.500, L=6.217",
                ha='center', va='bottom', fontsize=7.5, fontweight='bold', color='#880E4F')
    cur_x += j2_l

    # 7. 主干终段输出线: TL3 (W=1.389, L=2.800) + TL4 (W=1.660, L=5.084)
    tl3_w, tl3_l = 1.389, 2.800
    r_tl3 = patches.Rectangle((cur_x, -tl3_w/2.0), tl3_l, tl3_w, fc=cu_color, ec=cu_edge, lw=1.0)
    ax_lay.add_patch(r_tl3)
    cur_x += tl3_l

    tl4_w, tl4_l = 1.660, 5.084
    r_tl4 = patches.Rectangle((cur_x, -tl4_w/2.0), tl4_l, tl4_w, fc=cu_color, ec=cu_edge, lw=1.2)
    ax_lay.add_patch(r_tl4)
    ax_lay.text(cur_x + tl4_l/2.0, tl4_w/2.0 + 0.4, f"TL4 (50Ω输出段)\nW=1.660, L=5.084", ha='center', va='bottom', fontsize=7.5, fontweight='bold', color='#004D40')
    cur_x += tl4_l

    # 8. 输出 50 欧姆接口焊盘 (Port 2 Pad)
    p2_pad_w = 4.0
    p2_pad_l = 1.5
    r_p2_pad = patches.Rectangle((cur_x, -p2_pad_w/2.0), p2_pad_l, p2_pad_w, fc='#0D47A1', ec='#0D47A1', lw=1.2)
    ax_lay.add_patch(r_p2_pad)
    ax_lay.text(cur_x + p2_pad_l + 0.5, 0, "Port 2\n(RF Out 50Ω)", ha='left', va='center', fontsize=8.5, fontweight='bold', color='#0D47A1')

    # 绘制真实 5 mm 尺寸物理比例尺 (Scale Bar)
    scale_x, scale_y = 20.0, -8.0
    ax_lay.plot([scale_x, scale_x + 5.0], [scale_y, scale_y], color='#212121', lw=3.0)
    ax_lay.plot([scale_x, scale_x], [scale_y - 0.4, scale_y + 0.4], color='#212121', lw=2.0)
    ax_lay.plot([scale_x + 5.0, scale_x + 5.0], [scale_y - 0.4, scale_y + 0.4], color='#212121', lw=2.0)
    ax_lay.text(scale_x + 2.5, scale_y + 0.5, "5.0 mm (真实物理尺度)", ha='center', va='bottom', fontsize=8.5, fontweight='bold', color='#212121')

    # 底部学术归档铭牌
    info_text = (
        "【Chen 等 [8] 顶刊网络核心拓扑特征】\n"
        "1. 主干多节阶梯阻抗变换: TL1 (W=10.0mm) -> TL6 (W=2.886mm) -> TL2/TL3/TL4 (W=1.389~1.660mm)，大电流低阻到 50Ω 阶梯分担;\n"
        "2. 谐波陷阱与偏置线垂直布局: TL7 (5.409mm 开路陷阱) + TL5 (6.217mm 偏置线)，正交排布降低互耦;\n"
        "3. 核心物理缺陷: 传统离散微带阶梯在相邻段存在剧烈直角跳变，引起 92.71 fF 边缘寄生电容与局部电流拥挤。"
    )
    fig.text(0.5, 0.015, info_text, ha='center', va='bottom', fontsize=9.0, color='#37474F',
             linespacing=1.4, bbox=dict(boxstyle="round,pad=0.5", fc="#ECEFF1", ec="#CFD8DC", lw=1.0))

    plt.subplots_adjust(top=0.97, bottom=0.08, left=0.03, right=0.97, hspace=0.18)
    os.makedirs(os.path.dirname(os.path.abspath(save_path)), exist_ok=True)
    plt.savefig(save_path, dpi=dpi, facecolor=fig.get_facecolor(), edgecolor='none')
    plt.close(fig)
    print(f"[完成] 对标电路原理图与物理版图已生成: {save_path}")
    return save_path


if __name__ == "__main__":
    current_dir = os.path.dirname(os.path.abspath(__file__))
    output_png = os.path.join(os.path.abspath(os.path.join(current_dir, "..", "..", "..")), "tools", "figure_sources", "optimizer_previews", "waterloo_benchmark", "Chen_2026_TMTT_Circuit_Topology.png")
    render_waterloo_circuit(output_png, dpi=300)

    # 复制至图表标准引用目录
    fig_zh = r"d:\study\research\project\HFSS\Growable_Irregular_Network\paper_draft\zh\figures\fig1_waterloo_benchmark.png"
    fig_en = r"d:\study\research\project\HFSS\Growable_Irregular_Network\paper_draft\en\figures\fig1_waterloo_benchmark.png"
    fig_root = r"d:\study\research\project\HFSS\Growable_Irregular_Network\paper_draft\figures\fig1_waterloo_benchmark.png"
    
    os.makedirs(os.path.dirname(fig_zh), exist_ok=True)
    os.makedirs(os.path.dirname(fig_en), exist_ok=True)
    os.makedirs(os.path.dirname(fig_root), exist_ok=True)
    
    shutil.copyfile(output_png, fig_zh)
    shutil.copyfile(output_png, fig_en)
    shutil.copyfile(output_png, fig_root)
    print(f"  [OK] 生成 300 DPI 原理图与真实版图: {fig_zh}")
    print(f"  [OK] 同步至英文草稿目录: {fig_en}")
    print(f"  [OK] 同步至根草稿目录: {fig_root}")

    # 同步至当前会话 Artifacts
    artifact_dir = r"C:\Users\27277\.gemini\antigravity\brain\c6bc8204-3887-421e-97a2-51196bce258d"
    if os.path.exists(artifact_dir):
        artifact_copy = os.path.join(artifact_dir, "Chen_2026_TMTT_Circuit_Topology.png")
        shutil.copyfile(output_png, artifact_copy)
        print(f"[完成] 已同步至会话 Artifacts: {artifact_copy}")
