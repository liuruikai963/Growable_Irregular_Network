"""
独立评估：对版本 33 阶段一与阶段二最新产物执行 ADS 大信号谐波平衡 (HB) 联合仿真。
结果保存至独立的 results/v33_hb_evaluation/<时间戳>/ 目录，绝不污染或覆盖现有结果。
"""
import hashlib
import json
import math
import os
import sys
import time
from datetime import datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(Path(__file__).resolve().parent))
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / 'core'))

import config
from ads_hb_simulator import ADSHBSimulator
from network_contract import band_average
from version_manager import atomic_write_json


def digest(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def main():
    in_net = ROOT / 'results/02_input_network/best_input_circuit.net'
    out_net = ROOT / 'results/01_output_network/best_3port_circuit.net'

    if not in_net.is_file() or not out_net.is_file():
        raise FileNotFoundError(f"未找到输入或输出网表: {in_net}, {out_net}")

    in_sha = digest(in_net)
    out_sha = digest(out_net)
    print(f"[Provenance] Input Net  : {in_net.name} ({in_sha[:16]})")
    print(f"[Provenance] Output Net : {out_net.name} ({out_sha[:16]})")

    timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    dest_dir = ROOT / 'results/v33_hb_evaluation' / timestamp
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

    freqs = config.target_freqs()
    points = []

    print("\n" + "=" * 70)
    print(f"  版本 33 双网大信号联合 HB 仿真 (Pin={config.PIN_DBM} dBm, HB_Order={config.HB_ORDER})")
    print("=" * 70)

    for f in freqs:
        run_id = f"v33_joint_{f:.6f}"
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
            "pae": pae,
            "pout": pout,
            "pdc": pdc,
            "gain": gain,
            "de": de,
            "pin_accepted_w": pin_acc,
        }
        points.append(pt)
        print(f"  {f:.2f} GHz: PAE={pae:6.2f}% | Pout={pout:5.2f} dBm | Gain={gain:5.2f} dB | Pdc={pdc:5.2f} W | Pin_acc={pin_acc:.3f} W")

    pae_list = [p['pae'] for p in points]
    pout_list = [p['pout'] for p in points]
    pae_mean = band_average(freqs, pae_list)
    pae_min = min(pae_list)
    pout_min = min(pout_list)
    pout_mean = sum(pout_list) / len(pout_list)

    summary = {
        "timestamp": timestamp,
        "input_net": str(in_net),
        "input_net_sha256": in_sha,
        "output_net": str(out_net),
        "output_net_sha256": out_sha,
        "operating_conditions": {
            "pin_dbm": config.PIN_DBM,
            "vds": config.VDS_VOLTAGE,
            "vgs": config.VGS_VOLTAGE,
            "hb_order": config.HB_ORDER,
            "freqs_ghz": freqs,
        },
        "metrics": {
            "pae_mean": pae_mean,
            "pae_min": pae_min,
            "pout_min": pout_min,
            "pout_mean": pout_mean,
        },
        "points": points,
    }

    summary_path = dest_dir / 'summary.json'
    atomic_write_json(str(summary_path), summary)

    print("-" * 70)
    print(f"  带内平均 PAE: {pae_mean:.2f}% | 最低 PAE: {pae_min:.2f}% | 最低 Pout: {pout_min:.2f} dBm")
    print(f"  完整评估结果已保存至: {summary_path}")
    print("=" * 70 + "\n")


if __name__ == '__main__':
    main()
