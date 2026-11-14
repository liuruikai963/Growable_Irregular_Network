# -*- coding: utf-8 -*-
"""
Broadband Load-Pull 二次细化 (v19 / #74A-2)

铁律依据 (AGENTS.md《设计目标真值有效性铁律》第 3 条):
  "单频点扫描网格步进不得大于 1 Ω；若先用粗网格，必须做二次细化至 ≤1 Ω 后才能作为综合目标。"

本脚本读取 scan_broadband_loadpull.py 的粗扫 (2 Ω) 结果，围绕各频点粗扫最优阻抗
做局部 0.5 Ω 细化，输出满足铁律的最终 Z_opt(f) 目标轨迹。
"""
import os
import sys
import time
import json
import math
from datetime import datetime
from concurrent.futures import ThreadPoolExecutor, as_completed
from typing import Dict, List

CURRENT_DIR = os.path.dirname(os.path.abspath(__file__))
CORE_DIR = os.path.join(CURRENT_DIR, "core")
RESULTS_DIR = os.path.join(CURRENT_DIR, "results")
PROJECT_ROOT = os.path.dirname(CURRENT_DIR)
if CORE_DIR not in sys.path:
    sys.path.insert(0, CORE_DIR)
if PROJECT_ROOT not in sys.path:
    sys.path.insert(0, PROJECT_ROOT)

import config
from common.target_signature import build_metadata
from license_manager import ensure_license
from ads_loadpull_simulator import ADSLoadPullSimulator, LoadPullPointResult

if sys.stdout:
    try:
        sys.stdout.reconfigure(encoding='utf-8', errors='replace')
    except Exception:
        pass

REFINE_STEP_OHM = 0.5
REFINE_HALF_WINDOW_OHM = 3.0


def _frange(center: float, half: float, step: float) -> List[float]:
    """整数步进生成，规避浮点累积误差"""
    n = int(round(2.0 * half / step))
    return [round(center - half + i * step, 4) for i in range(n + 1)]


def refine_broadband_loadpull(
    coarse_json: str = None,
    half_window: float = REFINE_HALF_WINDOW_OHM,
    step: float = REFINE_STEP_OHM,
) -> List[Dict]:
    if coarse_json is None:
        coarse_json = os.path.join(RESULTS_DIR, "broadband_zopt_trajectory.json")

    with open(coarse_json, "r", encoding="utf-8") as f:
        coarse = json.load(f)

    coarse_meta = coarse.get("metadata", {})
    coarse_traj = coarse.get("trajectory", [])
    if not coarse_traj:
        raise RuntimeError(f"粗扫轨迹为空，无法细化: {coarse_json}")

    print("=" * 80)
    print("  Load_Pull_Engine -- Z_opt(f) 二次细化 (grid <= 1 Ohm, v19 #74A-2)")
    print(f"  粗扫来源: {coarse_json}")
    print(f"  细化窗口: ±{half_window} Ohm, 步进 {step} Ohm")
    print(f"  Pin={config.PIN_ANCHOR_POUT}dBm, Vds={config.VDS_VOLTAGE}V, Vgs={config.VGS_VOLTAGE}V")
    print("=" * 80)

    ensure_license()
    simulator = ADSLoadPullSimulator()
    os.makedirs(RESULTS_DIR, exist_ok=True)

    trajectory_points: List[Dict] = []
    total_start = time.time()

    for f_idx, pt in enumerate(coarse_traj):
        f_ghz = pt["freq_ghz"]
        r0, x0 = pt["r_opt"], pt["x_opt"]
        r_vals = _frange(r0, half_window, step)
        x_vals = _frange(x0, half_window, step)

        print(f"\n[{f_idx+1}/{len(coarse_traj)}] Refining f0 = {f_ghz:.2f} GHz "
              f"(coarse center {r0:.1f} + j{x0:.1f})...")
        f_start = time.time()

        grid_points = []
        idx = 0
        for r in r_vals:
            for x in x_vals:
                grid_points.append((r, x, idx))
                idx += 1

        total_pts = len(grid_points)
        results: List[LoadPullPointResult] = []
        completed = 0

        with ThreadPoolExecutor(max_workers=config.MAX_WORKERS) as executor:
            future_to_pt = {
                executor.submit(simulator.simulate_point, r, x, i, f0_ghz=f_ghz): (r, x)
                for (r, x, i) in grid_points
            }
            for future in as_completed(future_to_pt):
                p = future_to_pt[future]
                try:
                    results.append(future.result())
                except Exception as e:
                    results.append(LoadPullPointResult(r_load=p[0], x_load=p[1],
                                                       success=False, error_msg=str(e)))
                completed += 1
                if completed % 20 == 0 or completed == total_pts:
                    print(f"   -> Progress: {completed:3d}/{total_pts} "
                          f"({completed / total_pts * 100.0:5.1f}%)")

        valid_res = [r for r in results if r.success and r.pae_at_anchor_pout > 0]
        if not valid_res:
            print(f"   [Warning] No valid result for {f_ghz:.2f} GHz, keep coarse point")
            trajectory_points.append(pt)
            continue

        qualified = [r for r in valid_res if r.pout_at_anchor_pout >= 41.5]
        if not qualified:
            qualified = [r for r in valid_res if r.pout_at_anchor_pout >= 40.5]
            if not qualified:
                qualified = valid_res

        best_pt = max(qualified, key=lambda r: r.pae_at_anchor_pout)
        f_time = time.time() - f_start
        print(f"   ✓ {f_ghz:.2f} GHz: Z_opt = ({best_pt.r_load:.2f} + j{best_pt.x_load:.2f}) Ohm"
              f" | PAE = {best_pt.pae_at_anchor_pout:.2f}%"
              f" | Pout = {best_pt.pout_at_anchor_pout:.2f} dBm"
              f" | Time = {f_time:.1f}s")

        trajectory_points.append({
            "freq_ghz": f_ghz,
            "r_opt": best_pt.r_load,
            "x_opt": best_pt.x_load,
            "z_opt_str": f"{best_pt.r_load:.2f} + j{best_pt.x_load:.2f} Ohm",
            "pae_percent": round(best_pt.pae_at_anchor_pout, 2),
            "pout_dbm": round(best_pt.pout_at_anchor_pout, 2),
            "pdc_watts": round(best_pt.pdc_at_anchor_pout, 2),
            "coarse_center": {"r": r0, "x": x0},
            "refine_step_ohm": step,
        })

    total_time = time.time() - total_start
    print(f"\n[Refinement Done] Total Time: {total_time:.1f}s")

    scan_metadata = build_metadata(
        pin_dbm=config.PIN_DBM,
        vds=config.VDS_VOLTAGE,
        vgs=config.VGS_VOLTAGE,
        device_model=config.DEVICE_MODEL,
        freq_list=[p["freq_ghz"] for p in trajectory_points],
        grid_step_ohm=step,
        scan_time=datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
        generating_script="refine_loadpull.py",
        band=config.TARGET_BAND,
    )
    scan_metadata["coarse_step_ohm"] = coarse_meta.get("grid_step_ohm")
    scan_metadata["refine_half_window_ohm"] = half_window

    output_data = {"metadata": scan_metadata, "trajectory": trajectory_points}
    json_path = os.path.join(RESULTS_DIR, "broadband_zopt_trajectory.json")
    with open(json_path, "w", encoding="utf-8") as f:
        json.dump(output_data, f, indent=2, ensure_ascii=False)

    my_opt_core = os.path.join(os.path.dirname(CURRENT_DIR), "My_Optimizer", "core")
    if os.path.exists(my_opt_core):
        dest_json = os.path.join(my_opt_core, "broadband_zopt_trajectory.json")
        with open(dest_json, "w", encoding="utf-8") as f:
            json.dump(output_data, f, indent=2, ensure_ascii=False)
        print(f"✓ Injected into My_Optimizer/core: {dest_json}")

    print("\n" + "=" * 80)
    print("  CGH40010F 1.8 ~ 3.6 GHz Z_opt(f) -- refined (0.5 Ohm grid)")
    print("=" * 80)
    print(f" {'Freq (GHz)':^12} | {'R_opt (Ohm)':^14} | {'X_opt (Ohm)':^14} | "
          f"{'PAE (%)':^12} | {'Pout (dBm)':^14} | {'Pdc (W)':^12} ")
    print("-" * 80)
    for p in trajectory_points:
        print(f" {p['freq_ghz']:^12.2f} | {p['r_opt']:^14.2f} | {p['x_opt']:^14.2f} | "
              f"{p['pae_percent']:^12.2f} | {p['pout_dbm']:^14.2f} | {p['pdc_watts']:^12.2f} ")
    print("=" * 80)

    return trajectory_points


if __name__ == "__main__":
    refine_broadband_loadpull()
