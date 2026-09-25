# -*- coding: utf-8 -*-
"""
run_dual_network_joint_eval.py —— 阶段三: 双网合体真实大信号 HB 联合评估

读取阶段一产物(真实输出三端口网表 best_3port_circuit.net) 与 阶段二产物
(真实输入二端口网表 best_input_network.net), 经 CGH40010F 管芯拼合成完整
"真实输入 + 真实输出同时在场"的大信号 HB 平台, 在 1.8 / 2.7 / 3.6 GHz 三频点
联合评估, 得到最终真实口径的 PAE / Pout / 增益。

物理意义: 消除"阶段一用理想自适应 LC 输入"带来的 PAE 虚高, 量化输入真实化
导致的性能回归 / 协同增益, 印证"先输出后输入、最后双网合体"这一环扣一环的
综合流程在真实物理下的最终表现。

产出:
  - results/dual_network_joint/joint_eval_report.txt   三频点联合评估报告
  - results/dual_network_joint/joint_eval_summary.json 机器可读汇总
"""

import os
import sys
import json
from datetime import datetime
from typing import Optional, Tuple

CURRENT_DIR = os.path.dirname(os.path.abspath(__file__))
CORE_DIR = os.path.join(CURRENT_DIR, "core")
if CORE_DIR not in sys.path:
    sys.path.insert(0, CORE_DIR)

from ads_hb_simulator import ADSHBSimulator, HBSimulationResult, get_adaptive_gate_match
from license_manager import ensure_license

if sys.stdout:
    try:
        sys.stdout.reconfigure(encoding='utf-8', errors='replace', line_buffering=True)
    except Exception:
        pass


def _pick_net_path(default: str, alt_name: str) -> str:
    """优先用显式给定, 否则回退到结果目录的既有产物"""
    if os.path.exists(default):
        return default
    alt = os.path.join(CURRENT_DIR, "results", alt_name)
    return alt if os.path.exists(alt) else default


def run_dual_network_joint_eval(
    input_net_path: Optional[str] = None,
    output_net_path: Optional[str] = None,
    freqs_ghz: Tuple[float, ...] = (1.8, 2.25, 2.7, 3.15, 3.6),
    rf_freq_ghz: float = 2.7,
):
    """执行双网合体 5 黄金频点联合 HB 评估 (Pin=30.0 dBm)"""
    results_dir = os.path.join(CURRENT_DIR, "results", "dual_network_joint")
    os.makedirs(results_dir, exist_ok=True)

    # 1. 定位两条真实网络网表 (优先用户给定, 否则取结果目录既有产物)
    input_net = _pick_net_path(
        input_net_path or os.path.join(CURRENT_DIR, "results", "input_network", "best_input_network.net"),
        os.path.join("input_network", "best_input_network.net"),
    )
    output_net = _pick_net_path(
        output_net_path or os.path.join(CURRENT_DIR, "results", "proposed_dual_fidelity", "best_3port_circuit.net"),
        os.path.join("proposed_dual_fidelity", "best_3port_circuit.net"),
    )

    print("=" * 80)
    print("  阶段三: 双网合体真实大信号 HB 联合评估")
    print(f"  真实输入网表 : {input_net}")
    print(f"  真实输出网表 : {output_net}")
    print(f"  5 黄金频点联合: {freqs_ghz} GHz | 额定 Pin = 30 dBm")
    print("=" * 80)

    if not os.path.exists(input_net):
        print(f"[FATAL] 找不到输入网表: {input_net}", flush=True)
        return None
    if not os.path.exists(output_net):
        print(f"[FATAL] 找不到输出网表: {output_net}", flush=True)
        return None

    # 2. 初始化 HB 仿真器 (中心频点 2.7 GHz, Pin=30 dBm 额定饱和点)
    ensure_license()
    hb = ADSHBSimulator(
        rf_freq_ghz=rf_freq_ghz,
        vds=28.0,
        vgs=-2.7,
        pin_start=30.0,
        pin_stop=30.0,
        pin_step=1.0,
        hb_order=5,
        clean_temp=True,
    )

    report_lines = []
    now_str = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    summary = {"ts": now_str, "input_netlist": input_net, "output_netlist": output_net,
               "freqs_ghz": list(freqs_ghz), "results": []}

    report_lines.append("=" * 80)
    report_lines.append("  My_Optimizer — 双网合体真实大信号 HB 联合评估报告 (阶段三)")
    report_lines.append("=" * 80)
    report_lines.append(f"生成时间: {now_str} (GMT+8)")
    report_lines.append(f"项目负责人: 柳锐凯")
    report_lines.append(f"真实输入网表: {input_net}")
    report_lines.append(f"真实输出网表: {output_net}")
    report_lines.append(f"管芯模型    : Cree CGH40010F (栅偏置 VGS=-2.7V, 漏极供电 VDS=28V)")
    report_lines.append(f"评估口径    : 5 黄金频点 {freqs_ghz} GHz, 额定饱和工作点 Pin = 30 dBm")
    report_lines.append("")
    report_lines.append("  频点(GHz) |   PAE(%)   |  Pout(dBm) |  Pdc(W)  | 增益(dB)  | 收敛")
    report_lines.append("  -----------+------------+------------+----------+-----------+------")

    all_pae = []
    all_pout = []

    # 【版本十四 #34 升级】: 单网表 5 频点并发大信号 HB 求解 (Pin=30.0 dBm)
    run_id = "joint_mfreq"
    try:
        net = hb.build_multi_freq_dual_network_hb_netlist(input_net, output_net, run_id=run_id, pin_dbm=30.0)
        res_by_freq = hb.simulate_multi_freq_netlist(net, run_id=run_id, pin_dbm=30.0)
    except Exception as e:
        res_by_freq = {}

    for f in freqs_ghz:
        res = res_by_freq.get(f)
        if res is None or not res.success:
            # 兜底单频点独立求解
            rid_f = f"joint_f{f:g}".replace(".", "_")
            try:
                net_f = hb.build_dual_network_hb_netlist(input_net, output_net, run_id=rid_f, rf_freq_ghz=f, pin_dbm=30.0)
                res = hb.simulate_netlist(net_f, run_id=rid_f)
            except Exception as e:
                res = HBSimulationResult(success=False, error_msg=str(e))

        if res.success:
            pae = getattr(res, 'pae_at_33', 0.0)
            pout = getattr(res, 'pout_at_33', 0.0)
            pdc = getattr(res, 'pdc_at_33', 0.0)
            gain = getattr(res, 'gain_at_33', pout - 30.0)
            ok = "OK"
            all_pae.append(pae)
            all_pout.append(pout)
        else:
            pae = pout = pdc = gain = 0.0
            ok = f"失败:{res.error_msg[:40]}"
        report_lines.append(f"     {f:6.2f}    |   {pae:6.2f}    |   {pout:6.2f}   | {pdc:6.2f} |  {gain:6.2f}  | {ok}")
        summary["results"].append({
            "freq_ghz": f, "success": res.success, "pae": round(pae, 3),
            "pout_dbm": round(pout, 3), "pdc_w": round(pdc, 3),
            "gain_db": round(gain, 3),
            "error": None if res.success else res.error_msg,
        })

    report_lines.append("")
    if all_pae:
        report_lines.append(f"  [汇总] 带内最低 PAE = {min(all_pae):.2f}% | 平均 PAE = {sum(all_pae)/len(all_pae):.2f}%")
        report_lines.append(f"  [汇总] 带内最低 Pout = {min(all_pout):.2f} dBm | 平均 Pout = {sum(all_pout)/len(all_pout):.2f} dBm")
        summary["min_pae"] = round(min(all_pae), 3)
        summary["avg_pae"] = round(sum(all_pae)/len(all_pae), 3)
        summary["min_pout_dbm"] = round(min(all_pout), 3)
        summary["avg_pout_dbm"] = round(sum(all_pout)/len(all_pout), 3)
    report_lines.append("")
    report_lines.append("=" * 80)
    report_lines.append(f"报告生成时间戳: {now_str} (GMT+8)")
    report_lines.append("=" * 80)

    report_path = os.path.join(results_dir, "joint_eval_report.txt")
    with open(report_path, "w", encoding="utf-8") as f:
        f.write("\n".join(report_lines))
    summary_path = os.path.join(results_dir, "joint_eval_summary.json")
    with open(summary_path, "w", encoding="utf-8") as f:
        json.dump(summary, f, ensure_ascii=False, indent=1)

    print("\n".join(report_lines))
    print(f"\n联合评估报告已保存至: {report_path}")
    print(f"机器可读汇总已保存至: {summary_path}")
    return summary


if __name__ == '__main__':
    import argparse
    _ap = argparse.ArgumentParser(description="阶段三: 双网合体真实大信号联合评估")
    _ap.add_argument("--input-net", default=None, help="真实输入二端口网表路径(默认取results/input_network)")
    _ap.add_argument("--output-net", default=None, help="真实输出三端口网表路径(默认取results/proposed_dual_fidelity)")
    _args = _ap.parse_args()
    run_dual_network_joint_eval(
        input_net_path=_args.input_net,
        output_net_path=_args.output_net,
    )