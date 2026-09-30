# -*- coding: utf-8 -*-
"""
run_joint_eval.py —— 双网合体真实大信号 HB 联合评估引擎 (Joint Dual-Network Evaluation)
遵循《设计目标真值有效性铁律》与《论文对照与对标大表输出铁律》:
1. 读取阶段一产物 (results/output_network/best_3port_circuit.net) 与阶段二产物 (results/input_network/best_input_network.net)；
2. 经 CGH40010F 管芯拼合成完整"真实输入 + 真实输出同时在场"的大信号 HB 平台；
3. 在 1.8 / 2.25 / 2.7 / 3.15 / 3.6 GHz 五黄金频点联合评估，额定 Pin=30 dBm；
4. 就地覆盖写入 results/joint_evaluation/ 目录，自动内嵌版本元数据并刷新 IEEE 对标大表。
"""

import os
import sys
import json
from datetime import datetime
from typing import Optional, Tuple, Dict, Any

CURRENT_DIR = os.path.dirname(os.path.abspath(__file__))
CORE_DIR = os.path.join(CURRENT_DIR, "core")
TOOLS_DIR = os.path.join(CURRENT_DIR, "tools")
if CORE_DIR not in sys.path:
    sys.path.insert(0, CORE_DIR)
if TOOLS_DIR not in sys.path:
    sys.path.insert(0, TOOLS_DIR)

from ads_hb_simulator import ADSHBSimulator, HBSimulationResult
from license_manager import ensure_license
from version_manager import atomic_write_json
import config

if sys.stdout:
    try:
        sys.stdout.reconfigure(encoding='utf-8', errors='replace', line_buffering=True)
    except Exception:
        pass


def _pick_net_path(explicit_path: Optional[str], default_rel: str) -> str:
    if explicit_path and os.path.exists(explicit_path):
        return explicit_path
    def_path = os.path.join(CURRENT_DIR, "results", default_rel)
    return def_path


def run_joint_eval(
    input_net_path: Optional[str] = None,
    output_net_path: Optional[str] = None,
    out_dir: Optional[str] = None,
    freqs_ghz: Tuple[float, ...] = (1.8, 2.25, 2.7, 3.15, 3.6),
    rf_freq_ghz: float = 2.7,
) -> Optional[Dict[str, Any]]:
    """执行双网合体 5 黄金频点联合 HB 评估 (Pin=30.0 dBm)"""
    if out_dir is None:
        out_dir = os.path.join(CURRENT_DIR, "results", "03_joint_evaluation")
    os.makedirs(out_dir, exist_ok=True)

    input_net = _pick_net_path(input_net_path, os.path.join("02_input_network", "best_input_network.net"))
    if not os.path.exists(input_net):
        input_net = _pick_net_path(input_net_path, os.path.join("input_network", "best_input_network.net"))

    output_net = _pick_net_path(output_net_path, os.path.join("01_output_network", "best_3port_circuit.net"))
    if not os.path.exists(output_net):
        output_net = _pick_net_path(output_net_path, os.path.join("output_network", "best_3port_circuit.net"))

    pin_dbm = getattr(config, "PIN_DBM", 30.0)
    vds = getattr(config, "VDS_VOLTAGE", 28.0)
    vgs = getattr(config, "VGS_VOLTAGE", -2.7)

    print("=" * 80)
    print("  My_Optimizer —— 阶段三: 双网合体真实大信号 HB 联合评估 (Joint Evaluation)")
    print(f"  真实输入网表 : {input_net}")
    print(f"  真实输出网表 : {output_net}")
    print(f"  5 黄金频点联合: {freqs_ghz} GHz | 额定 Pin = {pin_dbm:.1f} dBm")
    print(f"  输出目录: {out_dir}")
    print("=" * 80)

    if not os.path.exists(input_net):
        print(f"[FATAL] 找不到输入网表: {input_net}", flush=True)
        return None
    if not os.path.exists(output_net):
        print(f"[FATAL] 找不到输出网表: {output_net}", flush=True)
        return None

    # 读取输入与输出网络的版本号
    in_version = "未知"
    in_sum_path = os.path.join(CURRENT_DIR, "results", "02_input_network", "input_summary.json")
    if not os.path.exists(in_sum_path):
        in_sum_path = os.path.join(CURRENT_DIR, "results", "input_network", "input_summary.json")
    if os.path.exists(in_sum_path):
        try:
            with open(in_sum_path, "r", encoding="utf-8") as f:
                in_version = json.load(f).get("version", "未知")
        except Exception:
            pass

    out_version = "未知"
    out_sum_path = os.path.join(CURRENT_DIR, "results", "01_output_network", "output_summary.json")
    if not os.path.exists(out_sum_path):
        out_sum_path = os.path.join(CURRENT_DIR, "results", "output_network", "output_summary.json")
    if os.path.exists(out_sum_path):
        try:
            with open(out_sum_path, "r", encoding="utf-8") as f:
                out_version = json.load(f).get("version", "未知")
        except Exception:
            pass

    ensure_license()
    hb = ADSHBSimulator(
        rf_freq_ghz=rf_freq_ghz,
        vds=vds,
        vgs=vgs,
        pin_start=pin_dbm,
        pin_stop=pin_dbm,
        pin_step=1.0,
        hb_order=5,
        clean_temp=True,
    )

    report_lines = []
    now_str = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    summary = {
        "timestamp": now_str,
        "input_version": in_version,
        "output_version": out_version,
        "input_netlist": input_net,
        "output_netlist": output_net,
        "freqs_ghz": list(freqs_ghz),
        "results": []
    }

    report_lines.append("=" * 80)
    report_lines.append("  My_Optimizer — 双网合体真实大信号 HB 联合评估报告")
    report_lines.append("=" * 80)
    report_lines.append(f"生成时间: {now_str} (GMT+8)")
    report_lines.append(f"项目负责人: 柳锐凯")
    report_lines.append(f"输入网络版本: {in_version} | 网表: {input_net}")
    report_lines.append(f"输出网络版本: {out_version} | 网表: {output_net}")
    report_lines.append(f"管芯模型    : Cree CGH40010F (栅偏置 VGS={vgs:.1f}V, 漏极供电 VDS={vds:.1f}V)")
    report_lines.append(f"评估工况    : 5 黄金频点 {freqs_ghz} GHz, 额定饱和工作点 Pin = {pin_dbm:.1f} dBm")
    report_lines.append("")
    report_lines.append(f"  {'频点(GHz)':<10} | {'PAE(%)':<8} | {'Pout(dBm)':<10} | {'Pdc(W)':<8} | {'增益(dB)':<8} | 收敛")
    report_lines.append("  -----------+----------+------------+----------+----------+------")

    all_pae = []
    all_pout = []
    all_gain = []

    # 单网表 5 频点并发大信号 HB 求解 (Pin=30.0 dBm)
    run_id = "joint_mfreq"
    try:
        net = hb.build_multi_freq_dual_network_hb_netlist(input_net, output_net, run_id=run_id, pin_dbm=pin_dbm)
        res_by_freq = hb.simulate_multi_freq_netlist(net, run_id=run_id, pin_dbm=pin_dbm)
    except Exception:
        res_by_freq = {}

    for f in freqs_ghz:
        res = res_by_freq.get(f)
        if res is None or not res.success:
            # 兜底单频点独立求解
            rid_f = f"joint_f{f:g}".replace(".", "_")
            try:
                net_f = hb.build_dual_network_hb_netlist(input_net, output_net, run_id=rid_f, rf_freq_ghz=f, pin_dbm=pin_dbm)
                res = hb.simulate_netlist(net_f, run_id=rid_f)
            except Exception as e:
                res = HBSimulationResult(success=False, error_msg=str(e))

        if res and res.success:
            pae = getattr(res, 'pae_at_33', getattr(res, 'max_pae', 0.0))
            pout = getattr(res, 'pout_at_33', getattr(res, 'max_pout', 0.0))
            pdc = getattr(res, 'pdc_at_33', 0.0)
            gain = getattr(res, 'gain_at_33', pout - pin_dbm)
            ok = "OK"
            all_pae.append(pae)
            all_pout.append(pout)
            all_gain.append(gain)
            summary["results"].append({
                "freq_ghz": f, "success": True, "pae": round(pae, 3),
                "pout_dbm": round(pout, 3), "pdc_w": round(pdc, 3),
                "gain_db": round(gain, 3)
            })
        else:
            pae = pout = pdc = gain = 0.0
            err_msg = res.error_msg if res else "Unknown error"
            ok = f"失败:{err_msg[:30]}"
            summary["results"].append({
                "freq_ghz": f, "success": False, "error": err_msg
            })

        line = f"     {f:6.2f}    |   {pae:6.2f} |   {pout:6.2f}   | {pdc:6.2f}   |  {gain:6.2f}  | {ok}"
        report_lines.append(line)
        print("  " + line, flush=True)

    report_lines.append("")
    if all_pae:
        summary["pae_mean"] = round(sum(all_pae) / len(all_pae), 3)
        summary["pae_min"] = round(min(all_pae), 3)
        summary["pae_max"] = round(max(all_pae), 3)
        summary["pout_min"] = round(min(all_pout), 3)
        summary["pout_max"] = round(max(all_pout), 3)
        summary["gain_min"] = round(min(all_gain), 3)
        summary["gain_max"] = round(max(all_gain), 3)

        report_lines.append(f"  [汇总] 带内最低 PAE = {summary['pae_min']:.2f}% | 平均 PAE = {summary['pae_mean']:.2f}% | 峰值 = {summary['pae_max']:.2f}%")
        report_lines.append(f"  [汇总] 带内最低 Pout = {summary['pout_min']:.2f} dBm | 最高 Pout = {summary['pout_max']:.2f} dBm")
        report_lines.append(f"  [汇总] 带内最低 Gain = {summary['gain_min']:.2f} dB  | 最高 Gain = {summary['gain_max']:.2f} dB")
        print("\n" + "=" * 80)
        print(f"  ★ 带内加权平均 PAE: {summary['pae_mean']:.2f}% (最低 {summary['pae_min']:.2f}%, 峰值 {summary['pae_max']:.2f}%)")
        print(f"  ★ 饱和输出功率 Pout : {summary['pout_min']:.2f} ~ {summary['pout_max']:.2f} dBm")
        print(f"  ★ 大信号功率增益 Gain: {summary['gain_min']:.2f} ~ {summary['gain_max']:.2f} dB")
        print("=" * 80)

    report_lines.append("=" * 80)

    # 就地原子覆盖落盘
    rep_path = os.path.join(out_dir, "joint_eval_report.txt")
    with open(rep_path, "w", encoding="utf-8") as f:
        f.write("\n".join(report_lines) + "\n")
    print(f"\n  [落盘] 联合评估报告 (就地覆盖): {rep_path}")

    sum_path = os.path.join(out_dir, "joint_eval_summary.json")
    atomic_write_json(sum_path, summary)
    print(f"  [落盘] 联合评估摘要 (就地覆盖): {sum_path}")

    # 自动刷新 IEEE 三线对标大表与学术六维雷达图
    try:
        from generate_benchmark_table_image import generate_all_benchmark_figures
        generate_all_benchmark_figures()
    except Exception as e:
        print(f"  [提示] 自动刷新对标图表略过: {e}")

    return summary


if __name__ == "__main__":
    import argparse
    parser = argparse.ArgumentParser(description="双网合体真实大信号 HB 联合评估")
    parser.add_argument("--input-net", default=None, help="输入网表路径，缺省取 results/input_network/best_input_network.net")
    parser.add_argument("--output-net", default=None, help="输出网表路径，缺省取 results/output_network/best_3port_circuit.net")
    parser.add_argument("--out-dir", default=None, help="输出目录，缺省取 results/joint_evaluation")
    args = parser.parse_args()

    run_joint_eval(input_net_path=args.input_net, output_net_path=args.output_net, out_dir=args.out_dir)
