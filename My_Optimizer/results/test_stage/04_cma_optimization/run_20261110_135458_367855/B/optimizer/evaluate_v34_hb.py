"""
独立评估：对版本 34 阶段一与阶段二最新产物执行 ADS 大信号谐波平衡 (HB) 联合仿真。
结果保存至独立的 results/v34_hb_evaluation/<时间戳>/ 目录，绝不污染或覆盖现有结果。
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


def evaluate_pair(sim, in_net: Path, out_net: Path, pair_name: str, dest_dir: Path):
    in_sha = digest(in_net)
    out_sha = digest(out_net)
    print("\n" + "=" * 76)
    print(f"  [评估组合: {pair_name}]")
    print(f"  输入网表: {in_net.name} ({in_sha[:16]})")
    print(f"  输出网表: {out_net.name} ({out_sha[:16]})")
    print(f"  工况基准: Pin={config.PIN_DBM} dBm, Vds={config.VDS_VOLTAGE}V, Vgs={config.VGS_VOLTAGE}V, HB_Order={config.HB_ORDER}")
    print("=" * 76)

    freqs = list(config.target_freqs())
    points = []

    for f in freqs:
        run_id = f"v34_{pair_name}_{f:.4f}".replace('.', '_')
        netlist = sim.build_dual_network_hb_netlist(
            str(in_net), str(out_net), run_id=run_id, rf_freq_ghz=f
        )
        res = sim.simulate_netlist(netlist, run_id=run_id)
        if not res.success or not res.pae_percent:
            raise RuntimeError(f"{f:.2f} GHz 双网 HB 仿真失败: {res.error_msg}")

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
        print(f"  {f:.2f} GHz: PAE={pae:6.2f}% | Pout={pout:5.2f} dBm | Gain={gain:5.2f} dB | Pdc={pdc:5.2f} W | Pin_acc={pin_acc:.3f} W")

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

    record = {
        "pair_name": pair_name,
        "input_net": str(in_net),
        "input_net_sha256": in_sha,
        "output_net": str(out_net),
        "output_net_sha256": out_sha,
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

    print("-" * 76)
    print(f"  [对标汇总] 带内平均 PAE: {pae_mean:.2f}% | PAE 范围: {pae_min:.2f}% ~ {pae_max:.2f}%")
    print(f"  [对标汇总] 最低 Pout: {pout_min:.2f} dBm | Pout 范围: {pout_min:.2f} ~ {pout_max:.2f} dBm")
    print(f"  [对标汇总] 固定驱动增益: {gain_min:.2f} ~ {gain_max:.2f} dB")
    print("-" * 76)
    return record


def main():
    in_net_best = ROOT / 'results/02_input_network/best_input_circuit.net'
    out_net_best = ROOT / 'results/01_output_network/best_3port_circuit.net'
    out_net_cand2 = ROOT / 'results/01_output_network/passive_candidate_2.net'

    if not in_net_best.is_file() or not out_net_best.is_file():
        raise FileNotFoundError(f"未找到输入或输出网表: {in_net_best}, {out_net_best}")

    timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    dest_dir = ROOT / 'results/v34_hb_evaluation' / timestamp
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

    results = []

    # 1. 主评估：Best Input + Best Output (纯阶梯主干)
    res1 = evaluate_pair(sim, in_net_best, out_net_best, "best_in_best_out", dest_dir)
    results.append(res1)

    # 2. 支路对照评估：Best Input + Output Candidate 2 (带微带阶梯支路)
    if out_net_cand2.is_file():
        res2 = evaluate_pair(sim, in_net_best, out_net_cand2, "best_in_stub_out", dest_dir)
        results.append(res2)

    summary = {
        "timestamp": timestamp,
        "operating_conditions": {
            "pin_dbm": config.PIN_DBM,
            "vds": config.VDS_VOLTAGE,
            "vgs": config.VGS_VOLTAGE,
            "hb_order": config.HB_ORDER,
            "freqs_ghz": list(config.target_freqs()),
        },
        "evaluations": results,
    }

    summary_path = dest_dir / 'summary.json'
    atomic_write_json(str(summary_path), summary)

    print(f"\n[落盘] 完整大信号 HB 仿真结果已保存至: {summary_path}\n")


if __name__ == '__main__':
    main()
