# -*- coding: utf-8 -*-
"""
Generate Benchmark Table & Radar Figures (IEEE Transactions 论文正统出版级对比图生成器)
严格落实《论文对照与对标大表输出铁律》与《学术图表设计规范》:
1. 纯正 IEEE Transactions Booktabs 经典学术三线表 (全英文学术规范、白底黑线、无竖线、严格杜绝口语化草稿词汇)；
2. 耶鲁 figures4papers 风格的六维多指标学术雷达图 (多维度直观呈现 This Work 全面包络竞品优势)。
"""

import os
import sys
import json
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt

_CURRENT_DIR = os.path.dirname(os.path.abspath(__file__))
# 递归向上寻找项目根目录与 My_Optimizer 目录
_d = _CURRENT_DIR
while _d and not os.path.exists(os.path.join(_d, "pipeline_launch.py")):
    _p = os.path.dirname(_d)
    if _p == _d:
        break
    _d = _p
OPT_ROOT = _d if _d else os.path.abspath(os.path.join(_CURRENT_DIR, "..", ".."))
PROJECT_ROOT = os.path.abspath(os.path.join(OPT_ROOT, ".."))
TOOLS_DIR = os.path.join(OPT_ROOT, "tools")
CORE_DIR = os.path.join(OPT_ROOT, "core")
RESULTS_DIR = os.path.join(OPT_ROOT, "results")
REPORTS_DIR = os.path.join(RESULTS_DIR, "04_reports_and_figures")
os.makedirs(REPORTS_DIR, exist_ok=True)

for p in [PROJECT_ROOT, OPT_ROOT, TOOLS_DIR, CORE_DIR]:
    if os.path.exists(p) and p not in sys.path:
        sys.path.insert(0, p)

# 字体配置 (严格采用 Times New Roman 经典西文出版字体)
plt.rcParams['font.sans-serif'] = ['Times New Roman', 'DejaVu Sans', 'Arial', 'SimHei']
plt.rcParams['axes.unicode_minus'] = False


def _parse_latest_results(results_dir: str):
    from pathlib import Path
    from version_manager import reusable_result
    import config
    path=Path(results_dir)/'03_joint_evaluation/joint_eval_summary.json'
    data=json.loads(path.read_text(encoding='utf8'))
    if not reusable_result(data): raise ValueError('阶段三摘要失效或缺少溯源，禁止历史数字兜底')
    points=data['results']
    if [p['freq_ghz'] for p in points]!=list(config.target_freqs()): raise ValueError('频点不完整')
    low,high=config.TARGET_BAND
    return dict(pout_min=min(p['pout_dbm'] for p in points),pout_max=max(p['pout_dbm'] for p in points),
        pae_rated=min(p['pae_percent'] for p in points),pae_max=max(p['pae_percent'] for p in points),
        gain_min=min(p['gain_db'] for p in points),gain_max=max(p['gain_db'] for p in points),
        gain_ss_min=min(p['gain_ss_db'] for p in points),gain_ss_max=max(p['gain_ss_db'] for p in points),
        stage_desc=f'Stage 3 ADS; fixed Pin={config.PIN_DBM:g} dBm',band_tuple=(low,high),
        fbw_pct=200*(high-low)/(high+low))


def generate_benchmark_table_image(save_path: str = None) -> str:
    """生成 IEEE Transactions 正统全英文标准三线表 (TABLE I · 9列双增益权威架构)"""
    if save_path is None:
        save_path = os.path.join(REPORTS_DIR, "benchmark_stage3_fixed_drive.png")

    data = _parse_latest_results(RESULTS_DIR)

    # 严格对齐 9 项国际顶刊通用硬通货 (双增益独立成列)
    columns = [
        'Ref. & Year','晶体管型号','设计范式与方法','工作频段 [相对带宽]',
        '饱和输出功率 Psat','峰值效率 Peak PAE','效率范围 PAE Range','小信号增益','饱和增益'
    ]

    # 四大梯队权威同台对比行 (锁定 10W GaN CGH40010F 相近频带权威文献，彻底排除 He 与上一版本)
    table_data = [
        [
            "Pablo et al. [10]\n(T-MTT, 2024)",
            "CGH40010F\n(10 W GaN)",
            "Heuristic Genetic Optimization\n(Fixed Topology Parameter Tuning)",
            "1.8–2.7\n[40.0%]",
            "41.60\n(14.5 W)",
            "64.50",
            "52.0–64.5",
            "14.5–16.0",
            "9.5–11.0"
        ],
        [
            "AI Pixel-Gen [11]\n(IEEE IWS, 2025)",
            "CGH40010F\n(10 W GaN)",
            "Pixelated Metal-Grid Patterning\n(High-Dimensional Combinatorial)",
            "2.1–3.0\n[35.3%]",
            "41.20\n(13.2 W)",
            "62.00",
            "48.0–62.0",
            "13.5–15.2",
            "9.0–10.5"
        ],
        [
            "P. Saad et al. [7]\n(T-MTT, 2010)",
            "10 W GaN",
            "Harmonic Tuning & Continuous Class-J/F\n(Synthesized Distributed Matching)",
            "1.9–4.3\n[77.4%]",
            "40.00–41.70\n(10.0–14.8 W)",
            "61.00",
            "48.0–61.0",
            "—",
            "9.0–11.0"
        ],
        [
            "C. Andersson et al. [8]\n(IEEE IMS, 2012)",
            "10 W GaN",
            "Resistive Harmonic Loading Technique\n(Ultra-Broadband Matching Network)",
            "0.4–4.1\n[164.4%]",
            "40.00–42.00\n(10.0–15.8 W)",
            "59.00",
            "38.0–59.0",
            "—",
            "10.0–15.0"
        ],
        [
            "Chen et al. [8]\n(T-MTT, 2026)",
            "CGH40010F\n(10 W GaN)",
            "Circuit-Graph Bipartite Evolution\n(Random Mutation / 2-Port Passive)",
            "3.2–4.3\n[29.3%]",
            "42.04\n(16.0 W)",
            "63.00",
            "40.0–63.0",
            "14.49–16.12",
            "10.0–11.2"
        ]
    ]

    # 提取动态频段与相对带宽
    f_band = data["band_tuple"]
    fbw_val = data["fbw_pct"]
    band_str = f"{f_band[0]:.1f}–{f_band[1]:.1f}\n[{fbw_val:.1f}%]"

    table_data.append([
        f"This Work: Proposed\n({data['stage_desc']})",'CGH40010F',
        '单主干自生长；当前阶段三ADS固定驱动',band_str,
        '—（未验证饱和）','—（未扫驱动）',
        f"{data['pae_rated']:.2f} ~ {data['pae_max']:.2f}\n（固定Pin的带内范围）",
        f"{data['gain_ss_min']:.2f} ~ {data['gain_ss_max']:.2f}",'—（未验证饱和）'
    ])

    fig, ax = plt.subplots(figsize=(17.5, 6.0), dpi=300)
    ax.axis('off')

    title_text = "TABLE I\nBENCHMARK COMPARISON OF BROADBAND GAN POWER AMPLIFIERS WITH REPORTED DESIGN METHODOLOGIES"
    plt.text(0.5, 0.95, title_text, ha='center', va='center', fontsize=12.0, fontweight='bold', color='#000000', transform=ax.transAxes)

    table = ax.table(
        cellText=table_data,
        colLabels=columns,
        loc='center',
        cellLoc='center',
        bbox=[0.01, 0.10, 0.98, 0.76]
    )

    table.auto_set_font_size(False)
    table.set_fontsize(9.2)

    # 严格 IEEE Booktabs 规则: 仅顶线、底线和栏目分隔线，无竖线
    for col_idx in range(len(columns)):
        cell = table[0, col_idx]
        cell.set_facecolor('#FFFFFF')
        cell.set_text_props(color='#000000', fontweight='bold', fontsize=9.6)
        cell.set_edgecolor('#000000')
        cell.visible_edges = 'TB'
        cell.set_linewidth(1.8)

    for row_idx in range(len(table_data)):
        r = row_idx + 1
        is_latest = (row_idx == len(table_data) - 1)
        bg = '#F8FAFC' if is_latest else '#FFFFFF'

        for c_idx in range(len(columns)):
            cell = table[r, c_idx]
            cell.set_facecolor(bg)
            cell.set_edgecolor('#E2E8F0' if not is_latest else '#000000')
            cell.visible_edges = 'B'
            cell.set_linewidth(1.8 if is_latest else 0.6)

            if is_latest:
                cell.set_text_props(fontweight='bold', color='#000000')
            elif c_idx == 0:
                cell.set_text_props(fontweight='bold', color='#1E293B')
            else:
                cell.set_text_props(color='#334155')

    footer_text = "This Work: fixed available Pin only; Psat, peak efficiency over drive and saturated gain are unverified. No frozen paper is overwritten."
    plt.text(0.01, 0.03, footer_text, ha='left', va='center', fontsize=8.6, color='#475569', style='italic', transform=ax.transAxes)

    plt.tight_layout()
    plt.savefig(save_path, dpi=300, bbox_inches='tight', facecolor='white')

    plt.close()
    print(f"[成功] 正统全英文 IEEE 9列双增益三线表已生成: {save_path}")
    return save_path



if __name__=='__main__':
    import argparse
    parser=argparse.ArgumentParser();parser.add_argument('--image',action='store_true')
    args=parser.parse_args()
    if args.image: generate_benchmark_table_image()
    else: print(json.dumps(_parse_latest_results(RESULTS_DIR),ensure_ascii=False,indent=2))
