# -*- coding: utf-8 -*-
"""
Broadband Load-Pull Scanner & Trajectory Interpolator (2.0 - 3.6 GHz)
为宽带匹配网络自适应生长提供真实的大信号连续黄金阻抗目标轨迹 Z_opt(f)
"""
import os
import sys
import time
import json
import math
from datetime import datetime
from concurrent.futures import ThreadPoolExecutor, as_completed
from typing import Dict, List, Tuple

CURRENT_DIR = os.path.dirname(os.path.abspath(__file__))
CORE_DIR = os.path.join(CURRENT_DIR, "core")
RESULTS_DIR = os.path.join(CURRENT_DIR, "results")
if CORE_DIR not in sys.path:
    sys.path.insert(0, CORE_DIR)

import config
from license_manager import ensure_license
from ads_loadpull_simulator import ADSLoadPullSimulator, LoadPullPointResult

if sys.stdout:
    try:
        sys.stdout.reconfigure(encoding='utf-8', errors='replace')
    except Exception:
        pass


def scan_broadband_loadpull(freq_points: List[float] = None) -> List[Dict]:
    if freq_points is None:
        freq_points = [2.0, 2.4, 2.8, 3.2, 3.6]

    print("=" * 80)
    print("  Load_Pull_Engine -- 2.0 ~ 3.6 GHz Broadband Load-Pull Scan")
    print(f"  Vds={config.VDS_VOLTAGE}V, Vgs={config.VGS_VOLTAGE}V, Pin=33dBm (CGH40010F)")
    print(f"  Frequencies: {freq_points} GHz ({len(freq_points)} points)")
    print("=" * 80)

    ensure_license()
    simulator = ADSLoadPullSimulator()
    os.makedirs(RESULTS_DIR, exist_ok=True)

    # 网格定义: R: 10 ~ 30 Ohm (步进 4), X: -4 ~ 20 Ohm (步进 4)
    # 单频点 42 个聚焦阻抗点，多线程并发仅需约 8~10 秒/频点
    r_vals = [10.0, 14.0, 18.0, 22.0, 26.0, 30.0]
    x_vals = [-4.0, 0.0, 4.0, 8.0, 12.0, 16.0, 20.0]

    trajectory_points = []
    total_start = time.time()

    for f_idx, f_ghz in enumerate(freq_points):
        print(f"\n[{f_idx+1}/{len(freq_points)}] Scanning f0 = {f_ghz:.2f} GHz...")
        f_start = time.time()

        grid_points = []
        idx = 0
        for r in r_vals:
            for x in x_vals:
                grid_points.append((r, x, idx))
                idx += 1

        total_pts = len(grid_points)
        results = []
        completed = 0

        with ThreadPoolExecutor(max_workers=config.MAX_WORKERS) as executor:
            future_to_pt = {
                executor.submit(simulator.simulate_point, r, x, i, f0_ghz=f_ghz): (r, x)
                for (r, x, i) in grid_points
            }
            for future in as_completed(future_to_pt):
                pt = future_to_pt[future]
                try:
                    res = future.result()
                    results.append(res)
                except Exception as e:
                    results.append(LoadPullPointResult(r_load=pt[0], x_load=pt[1], success=False, error_msg=str(e)))
                completed += 1
                if completed % 15 == 0 or completed == total_pts:
                    pct = completed / total_pts * 100.0
                    print(f"   -> Progress: {completed:2d}/{total_pts} ({pct:5.1f}%)")

        valid_res = [r for r in results if r.success and r.pae_at_anchor_pout > 0]
        if not valid_res:
            print(f"   [Warning] No valid result for {f_ghz:.2f} GHz")
            continue

        # 折中准则: 优先保证 Pout >= 41.5 dBm, 最大化 PAE
        qualified = [r for r in valid_res if r.pout_at_anchor_pout >= 41.5]
        if not qualified:
            qualified = [r for r in valid_res if r.pout_at_anchor_pout >= 40.5]
            if not qualified:
                qualified = valid_res

        best_pt = max(qualified, key=lambda r: r.pae_at_anchor_pout)
        f_time = time.time() - f_start
        print(f"   ✓ {f_ghz:.2f} GHz: Z_opt = ({best_pt.r_load:.2f} + j{best_pt.x_load:.2f}) Ohm | PAE = {best_pt.pae_at_anchor_pout:.2f}% | Pout = {best_pt.pout_at_anchor_pout:.2f} dBm | Time = {f_time:.1f}s")

        trajectory_points.append({
            "freq_ghz": f_ghz,
            "r_opt": best_pt.r_load,
            "x_opt": best_pt.x_load,
            "z_opt_str": f"{best_pt.r_load:.2f} + j{best_pt.x_load:.2f} Ohm",
            "pae_percent": round(best_pt.pae_at_anchor_pout, 2),
            "pout_dbm": round(best_pt.pout_at_anchor_pout, 2),
            "pdc_watts": round(best_pt.pdc_at_anchor_pout, 2)
        })

    total_time = time.time() - total_start
    print(f"\n[All Frequencies Done] Total Time: {total_time:.1f}s")

    json_path = os.path.join(RESULTS_DIR, "broadband_zopt_trajectory.json")
    with open(json_path, "w", encoding="utf-8") as f:
        json.dump(trajectory_points, f, indent=2, ensure_ascii=False)

    my_opt_core = os.path.join(os.path.dirname(CURRENT_DIR), "My_Optimizer", "core")
    if os.path.exists(my_opt_core):
        dest_json = os.path.join(my_opt_core, "broadband_zopt_trajectory.json")
        with open(dest_json, "w", encoding="utf-8") as f:
            json.dump(trajectory_points, f, indent=2, ensure_ascii=False)
        print(f"✓ Injected into My_Optimizer/core: {dest_json}")

    print("\n" + "=" * 80)
    print("  CGH40010F 2.0 ~ 3.6 GHz Optimal Load Impedance Trajectory Z_opt(f)")
    print("=" * 80)
    print(f" {'Freq (GHz)':^12} | {'R_opt (Ohm)':^14} | {'X_opt (Ohm)':^14} | {'PAE (%)':^12} | {'Pout (dBm)':^14} | {'Pdc (W)':^12} ")
    print("-" * 80)
    for p in trajectory_points:
        print(f" {p['freq_ghz']:^12.2f} | {p['r_opt']:^14.2f} | {p['x_opt']:^14.2f} | {p['pae_percent']:^12.2f} | {p['pout_dbm']:^14.2f} | {p['pdc_watts']:^12.2f} ")
    print("=" * 80)

    return trajectory_points


if __name__ == "__main__":
    scan_broadband_loadpull()
