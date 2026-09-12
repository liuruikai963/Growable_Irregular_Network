# -*- coding: utf-8 -*-
"""
Generate Benchmark Table Image (IEEE Transactions 论文三线表高清图片自动渲染器)
落实《论文对照与对标大表输出铁律》:
自动生成符合 IEEE T-MTT 顶刊标准的 11 列横轴 x 4 行纵轴 (学长 + 滑铁卢 + 上一版 + 最新版) 高清对比图表。
"""

import os
import sys
import shutil
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt

CURRENT_DIR = os.path.dirname(os.path.abspath(__file__))
RESULTS_DIR = os.path.join(CURRENT_DIR, "results")
os.makedirs(RESULTS_DIR, exist_ok=True)

# 设置清晰字体
plt.rcParams['font.sans-serif'] = ['SimHei', 'Microsoft YaHei', 'DejaVu Sans', 'Arial']
plt.rcParams['axes.unicode_minus'] = False


def generate_benchmark_table_image(save_path: str = None, artifact_dir: str = None) -> str:
    target_name = "论文横向对标大表_最新版.png"
    if save_path is None:
        save_path = os.path.join(RESULTS_DIR, target_name)

    # 每次生成前，彻底删除旧图片与历史副本，确保只保留最新的唯一中文文件
    for old_name in ["论文横向对标大表_最新版.png", "benchmark_table_latest.png"]:
        old_path = os.path.join(RESULTS_DIR, old_name)
        if os.path.exists(old_path):
            try:
                os.remove(old_path)
            except Exception:
                pass

    columns = [
        "参考文献与组别",
        "发表年份",
        "工作频段\n(GHz)",
        "饱和功率\nP_out",
        "附加效率 PAE\n(额定 / 峰值)",
        "功率增益\nGain (dB)",
        "带内匹配\nS11 (dB)",
        "主通路传输\nS21 (dB)",
        "电源隔离\nS31 (dB)",
        "直流功耗\nP_dc (W)",
        "元件规模"
    ]

    table_data = [
        [
            "He 等\n(杭电学长, 2026)",
            "2026",
            "1.0–3.5\n(2.5G / 111%)",
            "40.0 ~ 41.8 dBm\n(15.1 W)",
            "63.0% ~ 75.1%*\n(DE 漏极效率)",
            "10.0 ~ 11.5",
            "-10 ~ -14",
            "-0.25 ~ -0.40",
            "仅含偏置支节\n(无S31报道)",
            "~25.5",
            "6 段级联微带\n(纯串联固定拓扑)"
        ],
        [
            "Chen 等\n(滑铁卢大学, 2026)",
            "2026",
            "1.3–2.7\n(1.4G / 70%)",
            "39.8 ~ 41.9 dBm\n(15.5 W)",
            "50.2% ~ 68.4%",
            "9.8 ~ 11.9",
            "~ -12",
            "-0.30 ~ -0.50",
            "纯二端口无供电\n(无S31通道)",
            "24.5 ~ 29.0",
            "8 ~ 12 根微带\n(外挂理想Bias)"
        ],
        [
            "This Work: 上一版本\n(版本四: 10微带阶梯+CSTL)",
            "2026",
            "2.0–3.6\n(1.6G / 57.1%)",
            "40.76 ~ 42.36 dBm\n(17.2 W 饱和)",
            "60.80% / 65.45%\n(全频带平坦分布)",
            "9.36",
            "-19.04 (ADS)\n-27.80 (HFSS)",
            "-0.09 (ADS)\n-0.10 (HFSS)",
            "-26.28 (ADS)\n-24.50 (HFSS)",
            "24.34 (加权)\n24.72 (额定)",
            "10 根微带\n(消除8处阶梯突变+CSTL)"
        ],
        [
            "This Work: 最新版本\n(版本4.2: NSGA-II+拉马克)",
            "2026",
            "2.0–3.6\n(1.6G / 57.1%)",
            "41.41 ~ 42.19 dBm\n(16.56 W 饱和)",
            "57.81% / 62.22%\n(纯客观帕累托解)",
            "9.19",
            "-16.24 (ADS)\n-28.12 (S31)",
            "-0.15\n(透射率 96.57%)",
            "-28.12\n(高供电隔离)",
            "25.92 (加权)\n26.55 (额定)",
            "2 根微带\n(纯客观帕累托极简解)"
        ]
    ]

    # 创建宽屏画布 (16:7 黄金比例，确保 11 列文字呼吸感与紧凑感兼顾)
    fig, ax = plt.subplots(figsize=(19.0, 6.2), dpi=300)
    ax.axis('off')

    # 添加大表标题与出版注记
    title_text = "Table I: State-of-the-Art Benchmark Comparison of Broadband GaN PA Output Networks"
    subtitle_text = "—— IEEE T-MTT 论文 Section IV 横向对标大表 (双标杆 + 自身历史版本增量演进)"
    plt.text(0.5, 0.94, title_text, ha='center', va='center', fontsize=15, fontweight='bold', color='#0F172A', transform=ax.transAxes)
    plt.text(0.5, 0.88, subtitle_text, ha='center', va='center', fontsize=11.5, color='#475569', transform=ax.transAxes)

    # 绘制表格
    table = ax.table(
        cellText=table_data,
        colLabels=columns,
        loc='center',
        cellLoc='center',
        bbox=[0.01, 0.08, 0.98, 0.74]
    )

    table.auto_set_font_size(False)
    table.set_fontsize(9.5)

    # 样式精修 (IEEE 期刊标准配色体系)
    header_color = '#1E3A8A'       # 经典 Navy 藏青蓝表头
    row_bg_light = '#F8FAFC'       # 极淡灰色背景
    prior_ver_bg = '#EFF6FF'       # 浅蓝背景 (上一版本)
    latest_ver_bg = '#F0FDF4'      # 浅绿背景 (最新版本高亮)
    border_color = '#CBD5E1'

    # 设置表头单元格格式
    for col_idx in range(len(columns)):
        cell = table[0, col_idx]
        cell.set_facecolor(header_color)
        cell.set_text_props(color='white', fontweight='bold', fontsize=10.0)
        cell.set_edgecolor('#0F172A')
        cell.set_linewidth(1.5)

    # 设置数据单元格格式
    for row_idx, row_content in enumerate(table_data):
        r = row_idx + 1
        if row_idx == 0:
            bg = '#FFFFFF'
        elif row_idx == 1:
            bg = row_bg_light
        elif row_idx == 2:
            bg = prior_ver_bg
        else: # row_idx == 3 (最新版本)
            bg = latest_ver_bg

        for c_idx in range(len(columns)):
            cell = table[r, c_idx]
            cell.set_facecolor(bg)
            cell.set_edgecolor(border_color)
            cell.set_linewidth(1.0)
            
            # 第一列文献组别加粗
            if c_idx == 0:
                cell.set_text_props(fontweight='bold', color='#0F172A')
            
            # 最新版本加粗高亮
            if row_idx == 3:
                if c_idx in [3, 4, 5, 6, 7, 8, 10]:
                    cell.set_text_props(fontweight='bold', color='#15803D')
                else:
                    cell.set_text_props(fontweight='bold', color='#0F172A')
                cell.set_edgecolor('#86EFAC')
                cell.set_linewidth(1.4)

    # 底部说明
    footer_text = "* DE: 漏极效率 (Drain Efficiency); PAE: 功率附加效率 (Power-Added Efficiency); CGH40010F 额定饱和驱动 Pin = 33 dBm, VDS = 28 V."
    plt.text(0.01, 0.02, footer_text, ha='left', va='center', fontsize=9.0, color='#64748B', style='italic', transform=ax.transAxes)

    plt.tight_layout()
    plt.savefig(save_path, dpi=300, bbox_inches='tight', facecolor='white')
    plt.close()

    print(f"[成功] 论文横向对标大表高清图片已生成: {save_path}")

    # 若指定了 artifact 目录，同步拷贝一份供直接嵌入显示 (并清除旧英文副本)
    if artifact_dir and os.path.exists(artifact_dir):
        for old_art_name in ["benchmark_table_latest.png", "论文横向对标大表_最新版.png"]:
            old_art_path = os.path.join(artifact_dir, old_art_name)
            if os.path.exists(old_art_path):
                try:
                    os.remove(old_art_path)
                except Exception:
                    pass
        art_path = os.path.join(artifact_dir, "论文横向对标大表_最新版.png")
        shutil.copyfile(save_path, art_path)
        print(f"[成功] 同步拷贝至 Artifact 目录: {art_path}")
        return art_path

    return save_path


if __name__ == '__main__':
    art_dir = r"C:\Users\27277\.gemini\antigravity\brain\c6bc8204-3887-421e-97a2-51196bce258d"
    generate_benchmark_table_image(artifact_dir=art_dir)
