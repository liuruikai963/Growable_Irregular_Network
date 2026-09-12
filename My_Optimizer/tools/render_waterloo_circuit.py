# -*- coding: utf-8 -*-
"""
Render Waterloo University Benchmark Circuit Schematic & Layout
(滑铁卢大学顶刊 IEEE T-MTT 2026 输出匹配网络原理图与物理版图高清渲染脚本)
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


def render_waterloo_circuit(save_path: str, dpi: int = 300):
    fig, (ax_sch, ax_lay) = plt.subplots(2, 1, figsize=(15.5, 14.5), dpi=dpi)
    fig.patch.set_facecolor('#F8F9FA')

    # =========================================================================
    # 视角 A: 原理图拓扑符号视角 (Schematic View, 对标 Fig. 13(b))
    # =========================================================================
    ax_sch.set_facecolor('#FFFFFF')
    ax_sch.set_xlim(-1.0, 16.5)
    ax_sch.set_ylim(-3.8, 10.5)
    ax_sch.axis('off')

    # 外框
    rect_border_a = patches.FancyBboxPatch((-0.8, -3.5), 17.0, 13.6, boxstyle="round,pad=0.2",
                                          ec='#B0BEC5', fc='#FFFFFF', lw=1.5)
    ax_sch.add_patch(rect_border_a)
    ax_sch.text(-0.3, 9.7, "View (a) 滑铁卢大学顶刊电路原理图拓扑 (Schematic View, 对标 IEEE T-MTT 2026 Fig. 13(b))",
                fontsize=11.5, fontweight='bold', color='#1A237E', ha='left', va='top')
    ax_sch.text(-0.3, 9.1, "文献出处: Y. Chen et al., 'Automated Broadband PA Design via Circuit-Graph Evolution', 2026 (9 根微带阶梯网络)",
                fontsize=8.5, color='#546E7A', ha='left', va='top')

    # 定义关键拓扑节点坐标 (X, Y)
    # 主干水平线 y = 2.8
    y_main = 2.8
    x_p1 = 1.0
    x_n1 = 2.8
    x_n10 = 5.2
    x_tee1 = 7.0     # 第一个T接头 (下挂 TL7 开路谐波枝节)
    x_tee2 = 11.2    # 第二个T接头 (上挂 TL5 直流偏置/辅助枝节)
    x_p2 = 15.0      # 输出 50 欧姆端口

    # 1. 绘制 Port 1 (GaN 漏极输入接口)
    p1_marker = patches.RegularPolygon((x_p1, y_main), numVertices=3, radius=0.35, orientation=math.pi/2,
                                       fc='#2E7D32', ec='#1B5E20', lw=1.2)
    ax_sch.add_patch(p1_marker)
    ax_sch.text(x_p1 - 0.5, y_main, "Port 1\n(Drain)\nZ_opt", ha='right', va='center',
                fontsize=9, fontweight='bold', color='#1B5E20')

    # 2. TL1 (漏极极宽低阻抗微带: W=10.000, L=1.758)
    ax_sch.plot([x_p1 + 0.35, x_n1], [y_main, y_main], color='#C62828', lw=8.0, solid_capstyle='butt')
    ax_sch.text((x_p1 + 0.35 + x_n1)/2.0, y_main + 0.75, "TL1 (漏极低阻段)\nW = 10.000 mm\nL = 1.758 mm",
                ha='center', va='bottom', fontsize=8.0, fontweight='bold', color='#B71C1C',
                bbox=dict(boxstyle="round,pad=0.2", fc="#FFEBEE", ec="#E57373", lw=0.8))

    # 3. TL6 (主干阶梯收窄段: W=2.886, L=6.712)
    ax_sch.plot([x_n1, x_n10], [y_main, y_main], color='#D84315', lw=5.0, solid_capstyle='butt')
    ax_sch.text((x_n1 + x_n10)/2.0, y_main + 0.75, "TL6 (阶梯阻抗变换)\nW = 2.886 mm\nL = 6.712 mm",
                ha='center', va='bottom', fontsize=8.0, fontweight='bold', color='#BF360C',
                bbox=dict(boxstyle="round,pad=0.2", fc="#FBE9E7", ec="#FF8A65", lw=0.8))

    # 节点 N10 / 接头段
    ax_sch.plot([x_n10, x_tee1], [y_main, y_main], color='#0288D1', lw=3.0, solid_capstyle='butt')
    ax_sch.text((x_n10 + x_tee1)/2.0, y_main - 0.75, "TL9 (阶梯连接)\nW = 1.317 mm\nL = 1.041 mm",
                ha='center', va='top', fontsize=7.5, color='#01579B')

    # 4. 第一个 T 接头 (Tee 1 @ x_tee1, y_main)
    circle_tee1 = patches.Circle((x_tee1, y_main), 0.18, fc='#E65100', ec='#BF360C', lw=1.2)
    ax_sch.add_patch(circle_tee1)

    # 谐波陷阱枝节 TL7 (垂直向下: W=1.455, L=5.409)
    y_stub1_end = y_main - 4.5
    ax_sch.plot([x_tee1, x_tee1], [y_main, y_stub1_end], color='#2E7D32', lw=3.5, solid_capstyle='butt')
    # 开路末端标记
    ax_sch.plot([x_tee1 - 0.35, x_tee1 + 0.35], [y_stub1_end, y_stub1_end], color='#2E7D32', lw=2.0)
    ax_sch.text(x_tee1 + 0.3, (y_main + y_stub1_end)/2.0,
                "TL7 (二次谐波开路陷阱)\nW = 1.455 mm\nL = 5.409 mm\n(开路反射端)",
                ha='left', va='center', fontsize=8.0, fontweight='bold', color='#1B5E20',
                bbox=dict(boxstyle="round,pad=0.2", fc="#E8F5E9", ec="#81C784", lw=0.8))

    # 5. 中间级联段 (TL8 & TL2: 从 tee1 延伸至 tee2)
    x_mid = (x_tee1 + x_tee2) / 2.0
    ax_sch.plot([x_tee1, x_mid], [y_main, y_main], color='#4527A0', lw=2.5, solid_capstyle='butt')
    ax_sch.text((x_tee1 + x_mid)/2.0, y_main + 0.75, "TL8\nW = 0.830 mm\nL = 1.810 mm",
                ha='center', va='bottom', fontsize=7.5, color='#311B92')

    ax_sch.plot([x_mid, x_tee2], [y_main, y_main], color='#6A1B9A', lw=4.0, solid_capstyle='butt')
    ax_sch.text((x_mid + x_tee2)/2.0, y_main - 0.75, "TL2 (阻抗平缓过渡)\nW = 2.056 mm\nL = 3.007 mm",
                ha='center', va='top', fontsize=7.5, fontweight='bold', color='#4A148C')

    # 6. 第二个 T 接头 (Tee 2 @ x_tee2, y_main)
    circle_tee2 = patches.Circle((x_tee2, y_main), 0.18, fc='#E65100', ec='#BF360C', lw=1.2)
    ax_sch.add_patch(circle_tee2)

    # 上挂直流偏置/辅助端口枝节 TL5 (垂直向上: W=1.500, L=6.217)
    y_stub2_end = y_main + 4.5
    ax_sch.plot([x_tee2, x_tee2], [y_main, y_stub2_end], color='#C2185B', lw=3.5, solid_capstyle='butt')
    p3_marker = patches.RegularPolygon((x_tee2, y_stub2_end + 0.35), numVertices=3, radius=0.35, orientation=0,
                                       fc='#C2185B', ec='#880E4F', lw=1.2)
    ax_sch.add_patch(p3_marker)
    ax_sch.text(x_tee2 + 0.4, (y_main + y_stub2_end)/2.0,
                "TL5 (直流偏置支节)\nW = 1.500 mm\nL = 6.217 mm",
                ha='left', va='center', fontsize=8.0, fontweight='bold', color='#880E4F',
                bbox=dict(boxstyle="round,pad=0.2", fc="#FCE4EC", ec="#F48FB1", lw=0.8))
    ax_sch.text(x_tee2, y_stub2_end + 0.9, "Port 3 (Bias / VDD)", ha='center', va='bottom',
                fontsize=8.5, fontweight='bold', color='#880E4F')

    # 7. 主干终段输出线 (TL3 & TL4: 到 Port 2 50Ω)
    x_step3 = x_tee2 + 1.8
    ax_sch.plot([x_tee2, x_step3], [y_main, y_main], color='#00695C', lw=3.0, solid_capstyle='butt')
    ax_sch.text((x_tee2 + x_step3)/2.0, y_main - 0.75, "TL3\nW = 1.389 mm\nL = 2.800 mm",
                ha='center', va='top', fontsize=7.5, color='#004D40')

    ax_sch.plot([x_step3, x_p2], [y_main, y_main], color='#00897B', lw=3.5, solid_capstyle='butt')
    ax_sch.text((x_step3 + x_p2)/2.0, y_main + 0.75, "TL4 (50Ω 匹配终段)\nW = 1.660 mm\nL = 5.084 mm",
                ha='center', va='bottom', fontsize=8.0, fontweight='bold', color='#004D40',
                bbox=dict(boxstyle="round,pad=0.2", fc="#E0F2F1", ec="#80CBC4", lw=0.8))

    # 8. 绘制 Port 2 (50 欧姆射频输出接口)
    p2_marker = patches.RegularPolygon((x_p2 + 0.35, y_main), numVertices=3, radius=0.35, orientation=-math.pi/2,
                                       fc='#1565C0', ec='#0D47A1', lw=1.2)
    ax_sch.add_patch(p2_marker)
    ax_sch.text(x_p2 + 0.8, y_main, "Port 2\n(RF Out 50Ω)", ha='left', va='center',
                fontsize=9, fontweight='bold', color='#0D47A1')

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
    ax_lay.text(-3.0, 10.5, "View (b) 真实物理几何版图俯视图 (Physical Layout View, 真实毫米尺度比例, 对标 Fig. 13(d))",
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
    # 原点 (0, 0) 为 Port 1 界面中心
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
        "【滑铁卢顶刊电路核心拓扑特征】\n"
        "1. 主干多节阶梯阻抗平缓变换: TL1 (W=10.0mm) -> TL6 (W=2.886mm) -> TL2/TL3/TL4 (W=1.389~1.660mm)，实现大电流低阻到 50Ω 的平缓阶梯分担;\n"
        "2. 谐波陷阱与偏置解耦: TL7 (垂直向下 5.409mm 开路陷阱) + TL5 (垂直向上 6.217mm 偏置引出线)，形成正交空间布局，杜绝线间互耦;\n"
        "3. 容差钝化物理实现: 依靠 9 段微带线的低局部 Q 值阶梯级联，使得电路在 PCB 实物加工蚀刻误差 (±25μm) 下仍保持大信号高性能。"
    )
    fig.text(0.5, 0.015, info_text, ha='center', va='bottom', fontsize=9.0, color='#37474F',
             linespacing=1.4, bbox=dict(boxstyle="round,pad=0.5", fc="#ECEFF1", ec="#CFD8DC", lw=1.0))

    plt.subplots_adjust(top=0.97, bottom=0.08, left=0.03, right=0.97, hspace=0.18)
    os.makedirs(os.path.dirname(os.path.abspath(save_path)), exist_ok=True)
    plt.savefig(save_path, dpi=dpi, facecolor=fig.get_facecolor(), edgecolor='none')
    plt.close(fig)
    print(f"[完成] 滑铁卢电路结构原理图与物理版图已生成: {save_path}")
    return save_path


if __name__ == "__main__":
    current_dir = os.path.dirname(os.path.abspath(__file__))
    output_png = os.path.join(current_dir, "results", "waterloo_benchmark", "滑铁卢顶刊电路结构原理图.png")
    render_waterloo_circuit(output_png, dpi=300)

    # 同步至当前会话 Artifacts
    artifact_dir = r"C:\Users\27277\.gemini\antigravity\brain\c6bc8204-3887-421e-97a2-51196bce258d"
    if os.path.exists(artifact_dir):
        artifact_copy = os.path.join(artifact_dir, "滑铁卢顶刊电路结构原理图.png")
        shutil.copyfile(output_png, artifact_copy)
        print(f"[完成] 已同步至会话 Artifacts: {artifact_copy}")
