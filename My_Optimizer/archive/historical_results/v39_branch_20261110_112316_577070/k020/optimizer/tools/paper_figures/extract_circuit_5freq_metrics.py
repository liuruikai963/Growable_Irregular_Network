# -*- coding: utf-8 -*-
"""
Extract 5-Frequency Large-Signal HB Performance Metrics (5 黄金频点大信号性能精准提取工具)
项目负责人: 柳锐凯 (Ruikai Liu)
功能定位:
  读取指定三端口或二端口电路网表 (.net)，调用底层的 ADSHBSimulator 大信号仿真器，
  在统一标准工况 (Pin=30.0 dBm, Vds=28.0 V, Vgs=-2.7 V) 下解算 5 个黄金频点 (1.80, 2.25, 2.70, 3.15, 3.60 GHz)，
  精确输出并打印逐频点的 PAE (%)、饱和输出功率 Pout (dBm)、功率增益 Gain (dB) 与直流功耗 Pdc (W)。
"""

import os
import sys
import argparse

_CURRENT_DIR = os.path.dirname(os.path.abspath(__file__))
_d = _CURRENT_DIR
while _d and not os.path.exists(os.path.join(_d, "pipeline_launch.py")):
    _p = os.path.dirname(_d)
    if _p == _d:
        break
    _d = _p
OPT_ROOT = _d if _d else os.path.abspath(os.path.join(_CURRENT_DIR, "..", ".."))
CORE_DIR = os.path.join(OPT_ROOT, "core")
TOOLS_DIR = os.path.join(OPT_ROOT, "tools")
for p in [OPT_ROOT, CORE_DIR, TOOLS_DIR]:
    if os.path.exists(p) and p not in sys.path:
        sys.path.insert(0, p)

from ads_hb_simulator import ADSHBSimulator


def extract_metrics(netlist_path: str, pin_dbm: float = 30.0):
    if not os.path.exists(netlist_path):
        print(f"[错误] 网表文件不存在: {netlist_path}")
        return

    print("=" * 80)
    print(f"  [5 黄金频点大信号实测提取] 正在仿真评估网表: {netlist_path}")
    print(f"  * 驱动功率: Pin = {pin_dbm:.1f} dBm (1.0 W 顶刊标准)")
    print(f"  * 评测频点: [1.80, 2.25, 2.70, 3.15, 3.60] GHz")
    print("=" * 80)

    hb_sim = ADSHBSimulator(
        pin_start=pin_dbm,
        pin_stop=pin_dbm,
        pin_step=1.0,
        hb_order=5,
        clean_temp=True
    )

    hb_net = hb_sim.build_multi_freq_hb_netlist_for_netlist_file(
        netlist_path,
        run_id="extract_5freq",
        pin_dbm=pin_dbm,
        freq_start_ghz=1.8,
        freq_stop_ghz=3.6,
        freq_step_ghz=0.45
    )
    mf_res = hb_sim.simulate_multi_freq_netlist(hb_net, run_id="extract_5freq", pin_dbm=pin_dbm)

    freqs = [1.80, 2.25, 2.70, 3.15, 3.60]
    weights = [0.15, 0.20, 0.30, 0.20, 0.15]

    print("\n" + "=" * 80)
    print(f"{'Freq (GHz)':<12} | {'PAE (%)':<10} | {'Pout (dBm)':<12} | {'Gain (dB)':<10} | {'Pdc (W)':<10} | {'权重':<6}")
    print("-" * 80)

    pae_list, pout_list, gain_list, pdc_list = [], [], [], []

    for f, w in zip(freqs, weights):
        r = mf_res.get(f)
        if r and r.success:
            pae = r.pae_at_33
            pout = r.pout_at_33
            gain = pout - pin_dbm
            pdc = r.pdc_at_33
            pae_list.append(pae)
            pout_list.append(pout)
            gain_list.append(gain)
            pdc_list.append(pdc)
            print(f"{f:<12.2f} | {pae:<10.2f} | {pout:<12.2f} | {gain:<10.2f} | {pdc:<10.2f} | {w:<6.2f}")
        else:
            print(f"{f:<12.2f} | {'FAILED':<10} | {'-':<12} | {'-':<10} | {'-':<10} | {w:<6.2f}")

    print("=" * 80)

    if len(pae_list) == len(freqs):
        pae_w = sum(p * w for p, w in zip(pae_list, weights))
        pout_min = min(pout_list)
        pout_avg = sum(pout_list) / len(pout_list)
        gain_avg = sum(gain_list) / len(gain_list)
        pdc_avg = sum(pdc_list) / len(pdc_list)
        print(f"【综合统计汇总】")
        print(f"  * 带内加权平均 PAE: {pae_w:.2f}% (历史基线: 58.72%)")
        print(f"  * 带内最低 PAE:     {min(pae_list):.2f}% (历史基线: 53.68%)")
        print(f"  * 带内最高 PAE:     {max(pae_list):.2f}%")
        print(f"  * 饱和输出功率 Pout:最低 {pout_min:.2f} dBm / 平均 {pout_avg:.2f} dBm / 最高 {max(pout_list):.2f} dBm")
        print(f"  * 平均功率增益 Gain:{gain_avg:.2f} dB")
        print(f"  * 平均直流功耗 Pdc: {pdc_avg:.2f} W")
        print("=" * 80)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="提取微带网表 5 频点大信号 HB 指标")
    default_net = os.path.join(OPT_ROOT, "results", "01_output_network", "best_3port_circuit.net")
    parser.add_argument("--netlist", type=str, default=default_net, help="网表文件绝对或相对路径")
    parser.add_argument("--pin", type=float, default=30.0, help="驱动功率 (dBm)")
    args = parser.parse_args()

    extract_metrics(args.netlist, args.pin)
