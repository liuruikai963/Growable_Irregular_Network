# -*- coding: utf-8 -*-
"""
evaluate_v35_vs_v36_hb.py —— 版本35与版本36大信号谐波平衡 (HB) 与无源指标严密联合对照脚本
工况完全锁定: CGH40010F, Pin=30.0 dBm, Vds=28.0V, Vgs=-2.7V, 频点: 2.6, 2.95, 3.3, 3.65, 4.0 GHz
"""
import hashlib
import json
import math
import os
import sys
import time
from datetime import datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / 'core'))

import config
from ads_hb_simulator import ADSHBSimulator
from network_contract import band_average
from version_manager import atomic_write_json


def digest(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def run_hb_for_pair(sim, in_net: Path, out_net: Path, label: str):
    print("\n" + "=" * 78)
    print(f"  [大信号 HB 仿真对标: {label}]")
    print(f"  输入网表: {in_net.name} ({digest(in_net)[:12]})")
    print(f"  输出网表: {out_net.name} ({digest(out_net)[:12]})")
    print(f"  工况基准: Pin={config.PIN_DBM} dBm, Vds={config.VDS_VOLTAGE}V, Vgs={config.VGS_VOLTAGE}V, HB_Order={config.HB_ORDER}")
    print("=" * 78)

    freqs = list(config.target_freqs())
    points = []

    for f in freqs:
        run_id = f"hb_{label}_{f:.4f}".replace('.', '_')
        netlist = sim.build_dual_network_hb_netlist(
            str(in_net), str(out_net), run_id=run_id, rf_freq_ghz=f
        )
        res = sim.simulate_netlist(netlist, run_id=run_id)
        if not res.success or not res.pae_percent:
            raise RuntimeError(f"{label} @ {f:.2f} GHz 双网 HB 仿真失败: {res.error_msg}")

        pae = float(res.pae_percent[0])
        pout = float(res.pout_dbm[0])
        pdc = float(res.pdc_w[0])
        gain = pout - config.PIN_DBM
        pin_acc = float(res.pin_accepted_w[0]) if res.pin_accepted_w else None
        de = 100.0 * (10 ** ((pout - 30.0) / 10.0)) / pdc if pdc > 0 else 0.0

        pt = {
            "freq_ghz": f,
            "pin_dbm": config.PIN_DBM,
            "pae": round(pae, 2),
            "pout": round(pout, 2),
            "pdc": round(pdc, 3),
            "gain": round(gain, 2),
            "de": round(de, 2),
            "pin_accepted_w": round(pin_acc, 4) if pin_acc is not None else None,
        }
        points.append(pt)
        print(f"  {f:.2f} GHz: PAE={pae:6.2f}% | Pout={pout:5.2f} dBm | Gain={gain:5.2f} dB | Pdc={pdc:5.2f} W")

    pae_list = [p['pae'] for p in points]
    pout_list = [p['pout'] for p in points]
    gain_list = [p['gain'] for p in points]
    pae_mean = round(band_average(freqs, pae_list), 2)
    pae_min = round(min(pae_list), 2)
    pae_max = round(max(pae_list), 2)
    pout_min = round(min(pout_list), 2)
    pout_max = round(max(pout_list), 2)
    gain_min = round(min(gain_list), 2)
    gain_max = round(max(gain_list), 2)

    return {
        "label": label,
        "input_net": str(in_net),
        "input_sha": digest(in_net),
        "output_net": str(out_net),
        "output_sha": digest(out_net),
        "metrics": {
            "pae_mean": pae_mean,
            "pae_min": pae_min,
            "pae_max": pae_max,
            "pout_min": pout_min,
            "pout_max": pout_max,
            "gain_min": gain_min,
            "gain_max": gain_max,
        },
        "points": points,
    }


def main():
    v35_in = ROOT / 'archive/historical_results/v35_backup/v35_input_circuit.net'
    v35_out = ROOT / 'archive/historical_results/v35_backup/v35_output_circuit.net'

    v36_in = ROOT / 'results/02_input_network/best_input_circuit.net'
    v36_out = ROOT / 'results/01_output_network/best_3port_circuit.net'

    for p in (v35_in, v35_out, v36_in, v36_out):
        if not p.is_file():
            raise FileNotFoundError(f"网表文件不存在: {p}")

    timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    dest_dir = ROOT / 'archive/historical_results/v35_vs_v36_hb_comparison' / timestamp
    dest_dir.mkdir(parents=True, exist_ok=True)
    work_dir = dest_dir / 'ads_runs'

    sim = ADSHBSimulator(
        ads_root=config.ADS_ROOT,
        cgh40_lib_path=config.CGH40_LIB_PATH,
        work_dir=str(work_dir),
        pin_start=config.PIN_DBM,
        pin_stop=config.PIN_DBM,
        pin_step=config.PIN_STEP,
        hb_order=config.HB_ORDER,
        clean_temp=False,
        retry_license=True,
    )

    print("\n>>> 开始执行版本35基准大信号 HB 评估...")
    res_v35 = run_hb_for_pair(sim, v35_in, v35_out, "Version_35")

    print("\n>>> 开始执行版本36最新大信号 HB 评估...")
    res_v36 = run_hb_for_pair(sim, v36_in, v36_out, "Version_36")

    comparison = {
        "timestamp": timestamp,
        "operating_conditions": {
            "pin_dbm": config.PIN_DBM,
            "vds": config.VDS_VOLTAGE,
            "vgs": config.VGS_VOLTAGE,
            "hb_order": config.HB_ORDER,
            "freqs_ghz": list(config.target_freqs()),
        },
        "v35_results": res_v35,
        "v36_results": res_v36,
    }

    out_json = dest_dir / 'comparison_summary.json'
    atomic_write_json(str(out_json), comparison)

    # 打印对比报表
    m35 = res_v35['metrics']
    m36 = res_v36['metrics']
    print("\n" + "#" * 80)
    print("  === [版本35 vs 版本36 大信号 HB 仿真对标成果汇报] ===")
    print("#" * 80)
    print(f"  指标名称               | 版本35 (基准)         | 版本36 (当前新版)       | 增量变化")
    print(f"  -----------------------+-----------------------+-----------------------+----------")
    print(f"  带内峰值 PAE (Peak)    | {m35['pae_max']:6.2f}%               | {m36['pae_max']:6.2f}%               | {m36['pae_max'] - m35['pae_max']:+6.2f}%")
    print(f"  带内平均 PAE (Mean)    | {m35['pae_mean']:6.2f}%               | {m36['pae_mean']:6.2f}%               | {m36['pae_mean'] - m35['pae_mean']:+6.2f}%")
    print(f"  带内最低 PAE (Min)     | {m35['pae_min']:6.2f}%               | {m36['pae_min']:6.2f}%               | {m36['pae_min'] - m35['pae_min']:+6.2f}%")
    print(f"  饱和输出功率 Psat (Max)| {m35['pout_max']:6.2f} dBm           | {m36['pout_max']:6.2f} dBm           | {m36['pout_max'] - m35['pout_max']:+6.2f} dB")
    print(f"  带内最低输出功率 Psat  | {m35['pout_min']:6.2f} dBm           | {m36['pout_min']:6.2f} dBm           | {m36['pout_min'] - m35['pout_min']:+6.2f} dB")
    print(f"  增益范围 Gain Range    | {m35['gain_min']:.2f} ~ {m35['gain_max']:.2f} dB    | {m36['gain_min']:.2f} ~ {m36['gain_max']:.2f} dB    | {m36['gain_mean_delta'] if 'gain_mean_delta' in m36 else '-'}")
    print("#" * 80)
    print(f"  完整数据文件已保存至: {out_json}")


if __name__ == '__main__':
    main()
