# -*- coding: utf-8 -*-
"""
Plotter Module for Circuit-Graph Evolution (IEEE T-MTT 顶刊风格四合一学术分析图生成器)
严格复刻 IEEE 顶刊方案 A:
  (a) 世代进化收敛曲线 (Fitness & S11 Convergence vs Generations)
  (b) 电路拓扑与微带网络结构图 (Circuit Graph Topology & Microstrip Network)
  (c) 全频带 S 参数频率响应 (Broadband S-Parameters 2.0 - 3.0 GHz)
  (d) 史密斯/极坐标反射系数轨迹 (Polar / Smith Chart Trajectory)

同时负责严格清理 results/ 目录，保证每次只保留最新一次训练的唯一成果物。
"""

import os
import sys
import shutil
import math
import numpy as np
import matplotlib
matplotlib.use('Agg')  # 后台无头渲染
import matplotlib.pyplot as plt
import matplotlib.patches as patches

# 配置中文与负号正常显示
plt.rcParams['font.sans-serif'] = ['Microsoft YaHei', 'SimHei', 'DejaVu Sans', 'Arial']
plt.rcParams['axes.unicode_minus'] = False


def clean_results_directory(results_dir: str):
    """
    严格清理 results 目录，清空所有旧文件，确保只包含最新一次训练的成果
    """
    if not os.path.exists(results_dir):
        os.makedirs(results_dir, exist_ok=True)
        return
    for item in os.listdir(results_dir):
        item_path = os.path.join(results_dir, item)
        try:
            if os.path.isfile(item_path) or os.path.islink(item_path):
                os.unlink(item_path)
            elif os.path.isdir(item_path):
                shutil.rmtree(item_path)
        except Exception as e:
            print(f"[警告] 清理旧结果文件失败 {item_path}: {e}")


def plot_evolution_summary(
    history: list,
    best_individual,
    target_band: tuple = (2.3, 2.5),
    z_target: complex = (19.666 + 7.542j),
    z_load: complex = (50.0 + 0j),
    save_path: str = "results/优化结果全景分析图.png"
):
    """
    生成 IEEE 顶刊方案 A 四合一全景分析图
    """
    res = best_individual.result
    graph = best_individual.graph
    
    # 兼容双保真度结果解包
    sp_res = res.sp_result if (hasattr(res, 'sp_result') and res.sp_result) else res
    
    fig = plt.figure(figsize=(16, 12), dpi=300)
    fig.patch.set_facecolor('#FAFAFA')

    # =========================================================================
    # (a) 世代进化收敛曲线
    # =========================================================================
    ax_a = fig.add_subplot(2, 2, 1)
    ax_a.set_facecolor('#FFFFFF')
    
    if history and len(history) > 1:
        gens = [h["gen"] for h in history]
        best_fits = [h["best_fitness"] for h in history]
        avg_fits = [h["avg_fitness"] for h in history]
        s11_means = [h["best_s11_band"] for h in history]
        max_gen = max(gens)

        # 划分三个退火阶段阴影
        stage1_end = max_gen * 0.35
        stage2_end = max_gen * 0.70
        ax_a.axvspan(0, stage1_end, color='#E3F2FD', alpha=0.5, label='阶段1: 粗调广度探索')
        ax_a.axvspan(stage1_end, stage2_end, color='#FFF9C4', alpha=0.5, label='阶段2: 拓扑成型与中调')
        ax_a.axvspan(stage2_end, max_gen, color='#E8F5E9', alpha=0.5, label='阶段3: 微米退火精修')

        # 左轴: 适应度
        l1 = ax_a.plot(gens, best_fits, color='#1565C0', linewidth=2.2, marker='o', markersize=4, label='最优适应度 (Best Fit)')
        l2 = ax_a.plot(gens, avg_fits, color='#90CAF9', linewidth=1.5, linestyle='--', label='种群均值 (Avg Fit)')
        ax_a.set_xlabel('进化代数 (Generation)', fontsize=11, fontweight='bold')
        ax_a.set_ylabel('综合适应度得分 (越小越优)', color='#1565C0', fontsize=11, fontweight='bold')
        ax_a.tick_params(axis='y', labelcolor='#1565C0')
        ax_a.grid(True, linestyle=':', alpha=0.6)

        # 右轴: 带内平均 S11
        ax_a_twin = ax_a.twinx()
        l3 = ax_a_twin.plot(gens, s11_means, color='#C62828', linewidth=2.2, marker='s', markersize=4, label='带内平均 S11 (dB)')
        ax_a_twin.set_ylabel('带内平均 S11 (dB)', color='#C62828', fontsize=11, fontweight='bold')
        ax_a_twin.tick_params(axis='y', labelcolor='#C62828')

        # 合并图例
        lines = l1 + l2 + l3
        labels = [l.get_label() for l in lines]
        ax_a.legend(lines, labels, loc='upper right', framealpha=0.9, fontsize=9)
    else:
        # 单点展示
        ax_a.text(0.5, 0.5, f"最优个体适应度: {best_individual.fitness:.4f}\n带内 S11: {res.mean_s11_band:.2f} dB",
                  ha='center', va='center', fontsize=14, color='#1565C0')
        ax_a.set_xlabel('代数')
        ax_a.set_ylabel('适应度')

    ax_a.set_title('(a) 进化算法世代收敛轨迹 (Coarse-to-Fine Scheduling)', fontsize=13, fontweight='bold', pad=12)

    # =========================================================================
    # (b) 演化电路拓扑结构与微带尺寸图
    # =========================================================================
    ax_b = fig.add_subplot(2, 2, 2)
    ax_b.set_facecolor('#FFFFFF')
    ax_b.axis('off')

    # 绘制电路微带元件信息拓扑面板
    ax_b.text(0.5, 0.95, f"最优电路微带拓扑 (共 {graph.get_component_count()} 根微带传输线)", 
              ha='center', va='top', fontsize=12, fontweight='bold', color='#263238')

    # 提取所有微带线与端口
    tl_list = []
    for c_id, c in graph.components.items():
        if c.comp_type == 'TL':
            w = c.params.get('W', 0.0)
            l = c.params.get('L', 0.0)
            nets = graph.comp_to_nets.get(c_id, [])
            is_stub = any('open' in n.lower() for n in nets) or 'stub' in c_id.lower()
            tl_list.append((c_id, w, l, nets, is_stub))

    # 绘制拓扑表格与几何微带色块展示
    y_start = 0.86
    y_step = min(0.08, 0.78 / max(1, len(tl_list)))
    
    # 绘制端口框
    p1_box = patches.FancyBboxPatch((0.03, y_start - 0.02), 0.44, 0.06, boxstyle="round,pad=0.02",
                                     fc='#FFE082', ec='#FFA000', lw=1.5)
    ax_b.add_patch(p1_box)
    ax_b.text(0.25, y_start + 0.01, f"Port 1 (GaN Drain): {z_target.real:.2f} + j{z_target.imag:.2f} Ω",
              ha='center', va='center', fontsize=9, fontweight='bold')

    p2_box = patches.FancyBboxPatch((0.53, y_start - 0.02), 0.44, 0.06, boxstyle="round,pad=0.02",
                                     fc='#C8E6C9', ec='#388E3C', lw=1.5)
    ax_b.add_patch(p2_box)
    ax_b.text(0.75, y_start + 0.01, f"Port 2 (RF Output): {z_load.real:.1f} Ω",
              ha='center', va='center', fontsize=9, fontweight='bold')

    y_pos = y_start - 0.09
    for i, (tl_id, w, l, nets, is_stub) in enumerate(tl_list):
        bg_color = '#FFF3E0' if is_stub else '#E1F5FE'
        border_color = '#FB8C00' if is_stub else '#0288D1'
        kind_str = "【并联微带电容枝节 (Stub)】" if is_stub else "【主干阻抗变换阶梯线】"

        item_box = patches.FancyBboxPatch((0.03, y_pos - y_step * 0.4), 0.94, y_step * 0.85,
                                          boxstyle="round,pad=0.01", fc=bg_color, ec=border_color, lw=1.2)
        ax_b.add_patch(item_box)

        # 文本
        nets_str = " <-> ".join(nets)
        line_text = f"{tl_id}: W = {w:.3f} mm, L = {l:.3f} mm  |  连接: [{nets_str}]"
        ax_b.text(0.06, y_pos, line_text, ha='left', va='center', fontsize=8.5, fontweight='bold')
        ax_b.text(0.95, y_pos, kind_str, ha='right', va='center', fontsize=8, color=border_color, fontweight='bold')
        y_pos -= y_step

    ax_b.set_title('(b) 自适应生成微带网络物理尺寸与连接关系', fontsize=13, fontweight='bold', pad=12)

    # =========================================================================
    # (c) 全频带 S 参数频率响应曲线
    # =========================================================================
    ax_c = fig.add_subplot(2, 2, 3)
    ax_c.set_facecolor('#FFFFFF')

    freqs = sp_res.freqs_ghz
    s11_db = sp_res.s11_db
    s21_db = sp_res.s21_db
    s31_db = getattr(sp_res, 's31_db', [])

    # 阴影标注目标频段
    ax_c.axvspan(target_band[0], target_band[1], color='#E8F5E9', alpha=0.7, label=f'目标频带 ({target_band[0]}-{target_band[1]} GHz)')
    
    # 绘制 S11 与 S21 及 S31
    ax_c.plot(freqs, s11_db, color='#1565C0', linewidth=2.5, label='反射系数 S11 (dB)')
    ax_c.plot(freqs, s21_db, color='#C62828', linewidth=2.2, linestyle='-', label='传输系数 S21 (dB)')
    if s31_db and any(abs(v) > 0.01 for v in s31_db):
        ax_c.plot(freqs, s31_db, color='#7B1FA2', linewidth=1.8, linestyle=':', label='电源隔离 S31 (dB)')

    # 参考基准线
    ax_c.axhline(-15, color='#9E9E9E', linestyle='--', linewidth=1, label='-15 dB 良好匹配线')
    ax_c.axhline(-20, color='#FF9800', linestyle=':', linewidth=1.2, label='-20 dB 极优匹配线')

    # 关键数值标注
    min_s11 = min(s11_db)
    min_idx = s11_db.index(min_s11)
    ax_c.annotate(f'极值: {min_s11:.2f} dB @ {freqs[min_idx]:.2f} GHz',
                  xy=(freqs[min_idx], min_s11), xytext=(freqs[min_idx] - 0.25, min_s11 + 6),
                  arrowprops=dict(arrowstyle="->", color='#1565C0', lw=1.5),
                  fontsize=9, fontweight='bold', color='#1565C0')

    # 性能统计卡片
    s31_str = f"\n  * 电源隔离 S31: {getattr(res, 'mean_s31_band', -99.0):.2f} dB" if hasattr(res, 'mean_s31_band') and res.mean_s31_band > -90 else ""
    hb_str = f"\n  * 大信号 PAE: {res.pae_at_33:.2f}% | Pout: {res.pout_at_33:.2f} dBm" if (hasattr(res, 'pae_at_33') and res.pae_at_33 > 0) else ""
    info_box = (
        f"带内性能指标 (2.3 - 2.5 GHz):\n"
        f"  * 平均 S11: {res.mean_s11_band:.2f} dB (反射仅 {10**(res.mean_s11_band/10)*100:.3f}%)\n"
        f"  * 最差 S11: {getattr(sp_res, 'max_s11_band', res.mean_s11_band):.2f} dB\n"
        f"  * 平均 S21: {res.mean_s21_band:.2f} dB (效率 {10**(res.mean_s21_band/10)*100:.1f}%){s31_str}{hb_str}"
    )
    ax_c.text(0.04, 0.06, info_box, transform=ax_c.transAxes,
              fontsize=9, bbox=dict(boxstyle='round,pad=0.5', fc='#FAFAFA', ec='#B0BEC5'))

    ax_c.set_xlim(min(freqs), max(freqs))
    ax_c.set_ylim(min(-45.0, min(s11_db) - 3), 2.0)
    ax_c.set_xlabel('频率 (Frequency / GHz)', fontsize=11, fontweight='bold')
    ax_c.set_ylabel('S 参数幅度 (Magnitude / dB)', fontsize=11, fontweight='bold')
    ax_c.grid(True, linestyle=':', alpha=0.7)
    ax_c.legend(loc='lower right', framealpha=0.9, fontsize=9)
    ax_c.set_title('(c) 宽带 S 参数频率响应 (2.0 - 3.0 GHz)', fontsize=13, fontweight='bold', pad=12)

    # =========================================================================
    # (d) 极坐标 / 史密斯反射系数轨迹图
    # =========================================================================
    ax_d = fig.add_subplot(2, 2, 4, polar=True)
    ax_d.set_facecolor('#FFFFFF')

    # 提取复反射系数
    s11_complex = sp_res.s11_complex
    r_vals = [abs(c) for c in s11_complex]
    theta_vals = [np.angle(c) for c in s11_complex]

    # 区分带内点与带外点
    band_mask = [(target_band[0] <= f <= target_band[1]) for f in freqs]
    
    # 绘制全频带轨迹
    ax_d.plot(theta_vals, r_vals, color='#90CAF9', linewidth=1.5, linestyle='--', label='带外轨迹 (2.0-3.0 GHz)')
    
    # 绘制带内高优轨迹
    in_theta = [theta_vals[i] for i in range(len(freqs)) if band_mask[i]]
    in_r = [r_vals[i] for i in range(len(freqs)) if band_mask[i]]
    ax_d.plot(in_theta, in_r, color='#C62828', linewidth=2.8, marker='o', markersize=5, label='带内轨迹 (2.3-2.5 GHz)')

    # 设置极坐标网格
    ax_d.set_ylim(0, 1.0)
    ax_d.set_yticks([0.1, 0.2, 0.5, 0.707, 1.0])
    ax_d.set_yticklabels(['0.1 (-20dB)', '0.2 (-14dB)', '0.5 (-6dB)', '0.707 (-3dB)', '1.0 (0dB)'], fontsize=7.5)
    ax_d.grid(True, color='#CFD8DC', linestyle=':')

    # 圆心标志 (完美匹配点 50 欧姆)
    ax_d.plot(0, 0, marker='*', markersize=12, color='#2E7D32', label='理想匹配点 (50 Ω)')

    ax_d.legend(loc='lower left', bbox_to_anchor=(-0.15, -0.12), fontsize=8.5, framealpha=0.9)
    ax_d.set_title('(d) 目标反射系数极坐标/史密斯圆图轨迹 (聚焦圆心匹配域)', fontsize=13, fontweight='bold', pad=15)

    # 保存图片
    plt.tight_layout()
    plt.savefig(save_path, dpi=300, facecolor=fig.get_facecolor(), edgecolor='none')
    plt.close()
    print(f"\n[成功] IEEE 顶刊四合一全景分析图已生成至:\n  {save_path}")
    return save_path


if __name__ == '__main__':
    print("Plotter module loaded successfully.")
