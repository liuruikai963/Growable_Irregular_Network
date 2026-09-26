# -*- coding: utf-8 -*-
"""
run_v17_joint_validate.py —— 版本十七 数据实证闭环 (外层双网 HB 验证)

读取 v17 版输出三端口 + v17 版输入二端口, 用 CGH40010F 管芯拼合真实双网
5 黄金频点大信号 HB, 与版本十五真实双网基线 (带内平均 PAE 58.72% / 最低 53.68%)
对比。未超越基线则判定假性收敛, 触发返工。

用法:  python run_v17_joint_validate.py
"""

import os
import sys
import json
from datetime import datetime

CURRENT_DIR = os.path.dirname(os.path.abspath(__file__))
if CURRENT_DIR not in sys.path:
    sys.path.insert(0, CURRENT_DIR)

from run_dual_network_joint_eval import run_dual_network_joint_eval

BASELINE_AVG_PAE = 58.72
BASELINE_MIN_PAE = 53.68

V17_OUT = os.path.join(CURRENT_DIR, "results", "v17_phased_output", "best_3port_circuit.net")
V17_IN = os.path.join(CURRENT_DIR, "results", "input_network_v17", "best_input_network.net")
# 输入侧 v17 未跑时回退既有输入网
V17_IN_FALLBACK = os.path.join(CURRENT_DIR, "results", "input_network", "best_input_network.net")


def main():
    out = os.path.join(CURRENT_DIR, "results", "v17_phased_output")
    os.makedirs(out, exist_ok=True)

    if not os.path.exists(V17_IN):
        print("[提示] 输入侧 v17 产物缺失, 回退既有输入网表:", V17_IN_FALLBACK)
        in_net = V17_IN_FALLBACK
    else:
        in_net = V17_IN

    if not os.path.exists(V17_OUT):
        print("[FATAL] 找不到 v17 输出网表:", V17_OUT, flush=True)
        return None

    summary = run_dual_network_joint_eval(
        input_net_path=in_net,
        output_net_path=V17_OUT,
        freqs_ghz=(1.8, 2.25, 2.7, 3.15, 3.6),
        rf_freq_ghz=2.7,
    )
    if summary is None:
        return None

    avg_pae = summary.get("avg_pae", 0.0)
    min_pae = summary.get("min_pae", 0.0)
    verdict = {
        "timestamp": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
        "avg_pae_v17": avg_pae,
        "min_pae_v17": min_pae,
        "baseline_avg_pae": BASELINE_AVG_PAE,
        "baseline_min_pae": BASELINE_MIN_PAE,
        "exceed_avg": avg_pae > BASELINE_AVG_PAE,
        "exceed_min": min_pae > BASELINE_MIN_PAE,
        "verdict": "超越基线(真收敛)" if (avg_pae > BASELINE_AVG_PAE and min_pae > BASELINE_MIN_PAE)
                    else ("超越均值基准" if avg_pae > BASELINE_AVG_PAE
                    else ("超越最低点基准" if min_pae > BASELINE_MIN_PAE
                    else "未超越基线(判定假性收敛, 需返工)")),
    }
    verdict_path = os.path.join(out, "v17_joint_validate_verdict.json")
    with open(verdict_path, "w", encoding="utf-8") as f:
        json.dump(verdict, f, ensure_ascii=False, indent=2)
    print("\n" + "=" * 70)
    print(json.dumps(verdict, ensure_ascii=False, indent=2))
    print("=" * 70)
    print(f"  判定报告落盘: {verdict_path}")
    return summary


if __name__ == '__main__':
    main()