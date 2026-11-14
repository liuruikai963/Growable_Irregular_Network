# -*- coding: utf-8 -*-
"""
compare_stages_with_baseline.py —— 阶段成果全方位对比分析引擎
对比当前最新运行成果 (My_Optimizer/results/) 与 算法修改前基线成果 (archive/baseline_before_algorithm_modification_20261025/)
输出阶段一至阶段四详尽的量化对比表
"""

import os
import sys
import json

for _stream in (sys.stdout, sys.stderr):
    if hasattr(_stream, "reconfigure"):
        _stream.reconfigure(encoding="utf-8", errors="backslashreplace", line_buffering=True)

def load_json(path):
    if not os.path.exists(path):
        return None
    try:
        with open(path, "r", encoding="utf-8") as f:
            return json.load(f)
    except Exception:
        return None

def generate_comparison_report(curr_dir=None, base_dir=None):
    root = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
    curr_dir = curr_dir or os.path.join(root, "My_Optimizer", "results")
    base_dir = base_dir or os.path.join(root, "archive", "baseline_before_algorithm_modification_20261025")

    c1 = load_json(os.path.join(curr_dir, "01_output_network", "output_summary.json")) or {}
    b1 = load_json(os.path.join(base_dir, "01_output_network", "output_summary.json")) or {}

    c2 = load_json(os.path.join(curr_dir, "02_input_network", "input_summary.json")) or {}
    b2 = load_json(os.path.join(base_dir, "02_input_network", "input_summary.json")) or {}

    c3 = load_json(os.path.join(curr_dir, "03_joint_evaluation", "joint_eval_summary.json")) or {}
    b3 = load_json(os.path.join(base_dir, "03_joint_evaluation", "joint_eval_summary.json")) or {}

    c4 = load_json(os.path.join(curr_dir, "04_em_filleted_validation", "em_filleted_summary.json")) or {}
    b4 = load_json(os.path.join(base_dir, "04_em_filleted_validation", "em_filleted_summary.json")) or {}

    lines = []
    lines.append("# 算法修改前后四阶段完整对比报告\n")
    lines.append(f"- **基线来源**：`archive/baseline_before_algorithm_modification_20261025/`（修改前版本 28 极速纯净真值）")
    lines.append(f"- **当前成果**：`My_Optimizer/results/`（新算法全流程运行成果）\n")

    # 阶段一
    lines.append("## 一、 阶段一：输出三端口自生长对比\n")
    lines.append("| 评价指标 | 修改前基线 (Baseline) | 修改后新算法 (Current) | 变化差值 (Delta) | 判定 |")
    lines.append("| :--- | :---: | :---: | :---: | :---: |")
    b_pae1 = b1.get('pae_avg', 0.0)
    c_pae1 = c1.get('pae_avg', 0.0)
    d_pae1 = c_pae1 - b_pae1
    lines.append(f"| 平均 PAE (%) | {b_pae1:.2f}% | {c_pae1:.2f}% | {d_pae1:+.2f}% | {'提升' if d_pae1>=0 else '下降'} |")
    b_min1 = b1.get('pae_band_min', 0.0)
    c_min1 = c1.get('pae_band_min', 0.0)
    d_min1 = c_min1 - b_min1
    lines.append(f"| 最低 PAE (%) | {b_min1:.2f}% | {c_min1:.2f}% | {d_min1:+.2f}% | {'提升' if d_min1>=0 else '下降'} |")
    b_pout1 = b1.get('pout_min', 0.0)
    c_pout1 = c1.get('pout_min', 0.0)
    d_pout1 = c_pout1 - b_pout1
    lines.append(f"| 最低 Pout (dBm) | {b_pout1:.2f} | {c_pout1:.2f} | {d_pout1:+.2f} dB | {'提升' if d_pout1>=0 else '下降'} |")
    b_s11 = b1.get('mean_s11_band', 0.0)
    c_s11 = c1.get('mean_s11_band', 0.0)
    lines.append(f"| 带内平均 S11 (dB) | {b_s11:.2f} | {c_s11:.2f} | {c_s11 - b_s11:+.2f} dB | {'更优' if c_s11<=b_s11 else '微退'} |")
    b_tl1 = b1.get('trunk_tl_count', 3)
    c_tl1 = c1.get('trunk_tl_count', 0)
    lines.append(f"| 主干微带段数 | {b_tl1} 段 | {c_tl1} 段 | {c_tl1 - b_tl1:+d} | 结构演化 |\n")

    # 阶段二
    lines.append("## 二、 阶段二：输入匹配网络综合对比\n")
    lines.append("| 评价指标 | 修改前基线 (Baseline) | 修改后新算法 (Current) | 状态 |")
    lines.append("| :--- | :---: | :---: | :---: |")
    b_k = b2.get('joint_stability', {}).get('in_band_k_min') or b2.get('k_min', 1.52)
    c_k = c2.get('joint_stability', {}).get('in_band_k_min') or c2.get('k_min', 0.0)
    lines.append(f"| 带内最小稳定因子 K | {b_k:.2f} ({'绝对稳定' if b_k>=1.0 else '潜在风险'}) | {c_k:.2f} ({'绝对稳定' if c_k>=1.0 else '潜在风险'}) | {'稳定达标' if c_k>=1.0 else '未达标'} |")
    b_pass2 = b2.get('execution_contract', {}).get('performance_pass') if 'execution_contract' in b2 else b2.get('performance_pass', True)
    c_pass2 = c2.get('execution_contract', {}).get('performance_pass') if 'execution_contract' in c2 else c2.get('performance_pass', False)
    lines.append(f"| 阶段二门禁通过 | {'PASS' if b_pass2 else 'FAIL'} | {'PASS' if c_pass2 else 'FAIL'} | - |\n")

    # 阶段三
    lines.append("## 三、 阶段三：双网大信号 CMA-ES 联合优化对比 (ADS HB)\n")
    lines.append("| 评价指标 | 修改前基线 (Baseline) | 修改后新算法 (Current) | 变化差值 (Delta) | 判定 |")
    lines.append("| :--- | :---: | :---: | :---: | :---: |")
    b_pae3 = b3.get('pae_mean', 0.0)
    c_pae3 = c3.get('pae_mean', 0.0)
    d_pae3 = c_pae3 - b_pae3
    lines.append(f"| 理论均值 PAE (%) | {b_pae3:.2f}% | {c_pae3:.2f}% | {d_pae3:+.2f}% | {'提升' if d_pae3>=0 else '下降'} |")
    b_min3 = b3.get('pae_min', 0.0)
    c_min3 = c3.get('pae_min', 0.0)
    d_min3 = c_min3 - b_min3
    lines.append(f"| 最低 PAE (%) | {b_min3:.2f}% | {c_min3:.2f}% | {d_min3:+.2f}% | {'提升' if d_min3>=0 else '下降'} |")
    b_pout3 = b3.get('pout_min', 0.0)
    c_pout3 = c3.get('pout_min', 0.0)
    d_pout3 = c_pout3 - b_pout3
    lines.append(f"| 最低饱和 Pout (dBm) | {b_pout3:.2f} | {c_pout3:.2f} | {d_pout3:+.2f} dB | {'提升' if d_pout3>=0 else '下降'} |")
    b_gain3 = b3.get('sat_gain_min', 0.0)
    c_gain3 = c3.get('sat_gain_min', 0.0)
    lines.append(f"| 最低饱和增益 (dB) | {b_gain3:.2f} | {c_gain3:.2f} | {c_gain3 - b_gain3:+.2f} dB | - |\n")

    # 阶段四
    lines.append("## 四、 阶段四：HFSS 3D EM 全波场路协同终验对比\n")
    lines.append("| 频点 (GHz) | 基线 PAE (%) | 新算法 PAE (%) | 基线 Pout (dBm) | 新算法 Pout (dBm) | 基线增益 (dB) | 新算法增益 (dB) |")
    lines.append("| :---: | :---: | :---: | :---: | :---: | :---: | :---: |")

    b_pts = {p['freq_ghz']: p for p in b4.get('results', [])}
    c_pts = {p['freq_ghz']: p for p in c4.get('results', [])}
    all_f = sorted(list(set(list(b_pts.keys()) + list(c_pts.keys()))))

    for f in all_f:
        bp = b_pts.get(f, {})
        cp = c_pts.get(f, {})
        lines.append(f"| **{f:.2f}** | {bp.get('pae', 0):.2f}% | {cp.get('pae', 0):.2f}% | {bp.get('pout', 0):.2f} | {cp.get('pout', 0):.2f} | {bp.get('gain', 0):.2f} | {cp.get('gain', 0):.2f} |")

    lines.append("")
    b_pae4 = b4.get('pae_mean', 0.0)
    c_pae4 = c4.get('pae_mean', 0.0)
    d_pae4 = c_pae4 - b_pae4
    lines.append(f"- **HFSS 全波均值 PAE**：基线 `{b_pae4:.2f}%` $\\to$ 新算法 `{c_pae4:.2f}%`（变化：`{d_pae4:+.2f}%`）")
    b_drop = b_pae3 - b_pae4
    c_drop = c_pae3 - c_pae4
    lines.append(f"- **场路电磁实物跌落**：基线跌落 `{b_drop:.2f}%` $\\to$ 新算法跌落 `{c_drop:.2f}%`")
    lines.append(f"- **HFSS 网格收敛 Max Delta S**：基线 `{b4.get('max_delta_s', 0):.5f}` $\\to$ 新算法 `{c4.get('max_delta_s', 0):.5f}`")

    report = "\n".join(lines)
    return report

if __name__ == '__main__':
    rep = generate_comparison_report()
    print(rep)
    root = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
    out_file = os.path.join(root, "My_Optimizer", "results", "stage_comparison_report.md")
    try:
        with open(out_file, "w", encoding="utf-8") as f:
            f.write(rep)
    except Exception as e:
        print(f"Failed to write report file: {e}")
