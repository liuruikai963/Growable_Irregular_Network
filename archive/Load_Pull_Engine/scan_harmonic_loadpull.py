# -*- coding: utf-8 -*-
"""
Harmonic Load-Pull Scanner (v19 / #74B)

目标: 为 #72B "从实测 Z_opt(2f0) 反推支节尺寸" 提供**实测靶子**, 替代教科书假设值。
铁律依据: AGENTS.md《设计目标真值有效性铁律》第 7 条
  "谐波终端目标必须来自谐波 load-pull 实测; 实测完成前一切谐波设计只能标注为
   基于教科书假设的初值, 不得据此宣称性能优势。"

流程 (每个黄金频点):
  ①  基波负载固定为 #74A 校验后的实测 Z_opt(f0);
  ②  扫描二次谐波终端 Z(2f0) = R_h + jX_h 网格, 由大信号 HB 裁决最优 (最大化 PAE);
  ③  **回代重测基波**: 固定 Z(2f0) 于 ② 的最优值, 局部重扫基波 Z(f0)
      → 得到互相自洽的 (Z_opt(f0), Z_opt(2f0)) 一对 (基波最优本身依赖谐波环境)。

说明: 基波支路自身在 2f0 也有阻抗, 故同时记录
  - second_harmonic_z_opt_tuner : 扫描支路在主管平面呈现的值 (设计支节所需的目标)
  - second_harmonic_z_opt       : 漏极平面**总** Z(2f0) (波形整形的真实物理量)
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
PROJECT_ROOT = os.path.dirname(CURRENT_DIR)
if CORE_DIR not in sys.path:
    sys.path.insert(0, CORE_DIR)
if PROJECT_ROOT not in sys.path:
    sys.path.insert(0, PROJECT_ROOT)

import config
from common.target_signature import build_metadata, load_and_validate, extract_trajectory
from license_manager import ensure_license
from ads_loadpull_simulator import ADSLoadPullSimulator, LoadPullPointResult

if sys.stdout:
    try:
        sys.stdout.reconfigure(encoding='utf-8', errors='replace')
    except Exception:
        pass

FUND_JSON = os.path.join(RESULTS_DIR, "broadband_zopt_trajectory.json")
OUT_JSON = os.path.join(RESULTS_DIR, "harmonic_zopt_trajectory.json")

# Z(2f0) 扫描网格 (v19 第四轮: R_h 下探至近无损; X_h 扩窗已被第三轮证明可覆盖最优)
#   证据链: 首轮 R_h 全部顶下界(2.0Ω) -> 次轮仍顶下界(0.5Ω) -> 三轮仍顶下界(0.25Ω), 且每轮
#   收紧下界都带来 PAE 提升 (1.8GHz: 63.14 -> 65.71)。该单调趋势是**物理渐近**: 2f0 终端若
#   有耗散电阻就会消耗谐波功率, 故理论最优即"纯电抗(零损耗)"。本轮下探到 0.05Ω 以确认
#   渐近行为, 若仍顶界即证明"最优为无损纯电抗"而非网格不足。
#   三轮 X_h 最优位于 -17/+25/+12/+2/-1, 全部落在 -25~+35 网格**内部** -> 扩窗目标已达成。
RH_VALS = [0.05, 0.1, 0.25, 0.5, 0.75, 1.0, 1.5, 2.0, 3.0, 4.0, 5.0, 6.0, 8.0, 10.0]
XH_VALS = [-25.0 + i * 1.0 for i in range(61)]   # -25 ~ +35 Ω (覆盖连续模式感性终端)

# 回代重测基波: 局部窗口 (边界自适应迭代, 见阶段③)
BACKFIT_HALF_WINDOW = 2.0
BACKFIT_STEP = 0.5
MAX_BACKFIT_ROUNDS = 4      # 最优若顶在窗边界则以它为心再扫一轮 (第三轮 4/5 频点顶界)


def _select_best(valid: List[LoadPullPointResult]) -> LoadPullPointResult:
    qualified = [r for r in valid if r.pout_at_anchor_pout >= 41.5]
    if not qualified:
        qualified = [r for r in valid if r.pout_at_anchor_pout >= 40.5]
        if not qualified:
            qualified = valid
    return max(qualified, key=lambda r: r.pae_at_anchor_pout)


def _run_grid(sim, tasks, workers=4) -> List[Tuple[Tuple, LoadPullPointResult]]:
    """
    执行一批仿真, 返回 [(任务坐标参数元组, 结果)]。

    之所以返回坐标而非仅结果: `simulate_harmonic_point` 的返回体 r_load/x_load 承载的是
    **谐波终端坐标**, 不能代表被扫描的基波坐标 —— 阶段③若直接用返回体记账会把基波列写成
    谐波列 (v19 首轮实测即出现该记账错误)。故坐标一律从任务参数原样带回。
    """
    out: List[Tuple[Tuple, LoadPullPointResult]] = []
    with ThreadPoolExecutor(max_workers=workers) as ex:
        futs = {ex.submit(fn, *args): args for (fn, args) in tasks}
        done = 0
        total = len(futs)
        for fut in as_completed(futs):
            a = futs[fut]
            try:
                out.append((a, fut.result()))
            except Exception as e:
                out.append((a, LoadPullPointResult(r_load=a[0], x_load=a[1], success=False, error_msg=str(e))))
            done += 1
            if done % 25 == 0 or done == total:
                print(f"      -> {done}/{total} ({done / total * 100.0:5.1f}%)")
    return out


def scan_harmonic_loadpull() -> List[Dict]:
    ok, reasons, payload = load_and_validate(
        FUND_JSON,
        expect_pin_dbm=config.PIN_DBM,
        expect_vds=config.VDS_VOLTAGE,
        expect_vgs=config.VGS_VOLTAGE,
        expect_device_model=config.DEVICE_MODEL,
        expect_band=config.TARGET_BAND,
        max_grid_step_ohm=1.0,
    )
    if not ok:
        raise RuntimeError(f"基波目标未通过校验, 拒绝开展谐波扫描: {reasons}")
    fund_traj = extract_trajectory(payload)

    print("=" * 80)
    print("  Load_Pull_Engine -- Harmonic Load-Pull (v19 #74B)")
    print(f"  基波目标: {FUND_JSON}  (sig={payload['metadata'].get('signature')})")
    print(f"  Pin={config.PIN_DBM}dBm, Vds={config.VDS_VOLTAGE}V, Vgs={config.VGS_VOLTAGE}V")
    print(f"  Z(2f0) 网格: R {RH_VALS[0]}~{RH_VALS[-1]} Ω ({len(RH_VALS)} 档), "
          f"X {XH_VALS[0]}~{XH_VALS[-1]} Ω ({len(XH_VALS)} 档)")
    print("=" * 80)

    ensure_license()
    sim = ADSLoadPullSimulator()
    os.makedirs(RESULTS_DIR, exist_ok=True)

    out: List[Dict] = []
    t0 = time.time()

    for fi, fpt in enumerate(fund_traj):
        f0 = fpt["freq_ghz"]
        r_f0, x_f0 = fpt["r_opt"], fpt["x_opt"]
        print(f"\n[{fi+1}/{len(fund_traj)}] f0 = {f0:.2f} GHz  (基波固定 {r_f0:.2f}+j{x_f0:.2f} Ω)")
        fs = time.time()

        # --- ② 扫描 Z(2f0) ---
        print(f"   [阶段②] 扫描 Z(2f0) 网格 {len(RH_VALS)}x{len(XH_VALS)} = {len(RH_VALS)*len(XH_VALS)} 点")
        tasks = []
        idx = 0
        for rh in RH_VALS:
            for xh in XH_VALS:
                tasks.append((sim.simulate_harmonic_point, (rh, xh, r_f0, x_f0, idx, f0)))
                idx += 1
        res = _run_grid(sim, tasks, workers=config.MAX_WORKERS)
        valid = [r for _, r in res if r.success and r.pae_at_anchor_pout > 0]
        if not valid:
            print(f"   [Warning] {f0:.2f} GHz 谐波扫描无有效点, 跳过")
            continue
        best_h = _select_best(valid)
        # 从任务坐标原样取回被扫的谐波坐标 (不依赖返回体)
        best_h_xy = next((a[0], a[1]) for a, r in res if r is best_h)
        print(f"   ✓ 阶段②最优 Z(2f0)_tuner = ({best_h_xy[0]:.2f} + j{best_h_xy[1]:.2f}) Ω | "
              f"PAE={best_h.pae_at_anchor_pout:.2f}% | Pout={best_h.pout_at_anchor_pout:.2f} dBm")
        # 边界取证 (铁律第 1 条精神, 禁止静默顶界): 明确报出最优是否压在网格边界上
        _edge_hits = []
        if best_h_xy[0] in (RH_VALS[0], RH_VALS[-1]):
            _edge_hits.append("R_h")
        if best_h_xy[1] in (XH_VALS[0], XH_VALS[-1]):
            _edge_hits.append("X_h")
        print("      [边界取证] " + (f"最优顶在网格边界: {'/'.join(_edge_hits)} "
                                   f"(需扩窗或按物理渐近解释)"
                                   if _edge_hits else "最优落在网格内部 (无端点钳位)"))

        # --- ③ 回代重测基波 (固定 Z(2f0) 于最优) ---
        # 边界自适应迭代 (v19 第四轮): 第二轮 1.8GHz、第三轮 4/5 频点均**顶在回代窗边界**上,
        # 说明"联合最优基波负载"与"基波-only 扫描最优"存在**系统性 X 偏移** —— 谐波支路在 f0
        # 处串入的电抗需由基波支路反向补偿。若把"窗不够大"误读为收敛, 会沿用带偏差的基波目标。
        # 故改为: 最优落在窗边界 -> 以它为心再扫一轮, 直到最优落在窗**内部**或达轮次上限。
        n_side = int(2 * BACKFIT_HALF_WINDOW / BACKFIT_STEP) + 1
        cr, cx = r_f0, x_f0
        best_f, best_f_xy = None, None
        for rd in range(MAX_BACKFIT_ROUNDS):
            r_back = [round(cr - BACKFIT_HALF_WINDOW + i * BACKFIT_STEP, 4) for i in range(n_side)]
            x_back = [round(cx - BACKFIT_HALF_WINDOW + i * BACKFIT_STEP, 4) for i in range(n_side)]
            print(f"   [阶段③] 回代重测基波 第{rd + 1}轮 中心({cr:.2f}{cx:+.2f}) "
                  f"{n_side}x{n_side} = {n_side * n_side} 点")
            tasks2 = []
            for r in r_back:
                for x in x_back:
                    tasks2.append((sim.simulate_harmonic_point,
                                   (best_h_xy[0], best_h_xy[1], r, x, idx, f0)))
                    idx += 1
            res2 = _run_grid(sim, tasks2, workers=config.MAX_WORKERS)
            pairs2 = [(a, r) for a, r in res2 if r.success and r.pae_at_anchor_pout > 0]
            if not pairs2:
                break
            cand = _select_best([r for _, r in pairs2])
            cand_xy = next((a[2], a[3]) for a, r in pairs2 if r is cand)
            if best_f is None or cand.pae_at_anchor_pout > best_f.pae_at_anchor_pout:
                best_f, best_f_xy = cand, cand_xy
            on_edge = (abs(cand_xy[0] - cr) >= BACKFIT_HALF_WINDOW - 1e-9 or
                       abs(cand_xy[1] - cx) >= BACKFIT_HALF_WINDOW - 1e-9)
            print(f"      第{rd + 1}轮最优 ({cand_xy[0]:.2f}{cand_xy[1]:+.2f}) Ω | "
                  f"PAE={cand.pae_at_anchor_pout:.2f}% | "
                  + ("顶窗边界 -> 继续外移" if on_edge else "落在窗内 -> 收敛"))
            if not on_edge:
                break
            cr, cx = float(cand_xy[0]), float(cand_xy[1])
        else:
            print(f"      [Warning] 达回代轮次上限 {MAX_BACKFIT_ROUNDS}, 基波最优仍在窗边界外移, "
                  f"建议加大 BACKFIT_HALF_WINDOW")

        if best_f is not None:
            r_final, x_final = float(best_f_xy[0]), float(best_f_xy[1])
            pae_final = best_f.pae_at_anchor_pout
            pout_final = best_f.pout_at_anchor_pout
            pdc_final = best_f.pdc_at_anchor_pout
            print(f"   ✓ 阶段③基波回代 = ({r_final:.2f} + j{x_final:.2f}) Ω | "
                  f"PAE={pae_final:.2f}% | Pout={pout_final:.2f} dBm")
        else:
            r_final, x_final = r_f0, x_f0
            pae_final, pout_final, pdc_final = (best_h.pae_at_anchor_pout,
                                                best_h.pout_at_anchor_pout,
                                                best_h.pdc_at_anchor_pout)
            print("   [Warning] 基波回代无有效点, 保留原基波值")

        # 漏极平面总 Z(2f0) = 基波支路@2f0 并联 谐波终端支路
        z_fund_2f0 = sim.fundamental_z_at_2f0(r_final, x_final)
        z_tuner = complex(best_h_xy[0], best_h_xy[1])
        if abs(z_tuner) < 1e-9:
            z_total = 0j
        else:
            z_total = z_fund_2f0 * z_tuner / (z_fund_2f0 + z_tuner)

        print(f"   基波支路@2f0 = {z_fund_2f0.real:.2f}{z_fund_2f0.imag:+.2f}j Ω -> "
              f"漏极平面总 Z(2f0) = {z_total.real:.2f}{z_total.imag:+.2f}j Ω | 用时 {time.time()-fs:.1f}s")

        out.append({
            "freq_ghz": f0,
            "fundamental_z_opt": {"r": round(r_final, 2), "x": round(x_final, 2)},
            "second_harmonic_z_opt_tuner": {"r": round(best_h_xy[0], 2), "x": round(best_h_xy[1], 2)},
            "second_harmonic_z_opt": {"r": round(z_total.real, 2), "x": round(z_total.imag, 2)},
            "fundamental_z_at_2f0": {"r": round(z_fund_2f0.real, 2), "x": round(z_fund_2f0.imag, 2)},
            "pae_percent": round(pae_final, 2),
            "pout_dbm": round(pout_final, 2),
            "pdc_watts": round(pdc_final, 2),
            "fundamental_shift": {"dr": round(r_final - r_f0, 2), "dx": round(x_final - x_f0, 2)},
        })

    print(f"\n[Harmonic Load-Pull Done] Total Time: {time.time()-t0:.1f}s")

    meta = build_metadata(
        pin_dbm=config.PIN_DBM,
        vds=config.VDS_VOLTAGE,
        vgs=config.VGS_VOLTAGE,
        device_model=config.DEVICE_MODEL,
        freq_list=[p["freq_ghz"] for p in out],
        grid_step_ohm=1.0,
        scan_time=datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
        generating_script="scan_harmonic_loadpull.py",
        band=config.TARGET_BAND,
    )
    meta["fundamental_target_signature"] = payload["metadata"].get("signature")
    meta["is_measured"] = True

    with open(OUT_JSON, "w", encoding="utf-8") as f:
        json.dump({"metadata": meta, "trajectory": out}, f, indent=2, ensure_ascii=False)

    my_opt_core = os.path.join(PROJECT_ROOT, "My_Optimizer", "core")
    if os.path.exists(my_opt_core):
        dest = os.path.join(my_opt_core, "harmonic_zopt_trajectory.json")
        with open(dest, "w", encoding="utf-8") as f:
            json.dump({"metadata": meta, "trajectory": out}, f, indent=2, ensure_ascii=False)
        print(f"✓ Injected into My_Optimizer/core: {dest}")

    print("\n" + "=" * 96)
    print("  CGH40010F 实测谐波目标 Z_opt(2f0)")
    print("=" * 96)
    print(f" {'f0(GHz)':^9} | {'Z(f0) 实测':^20} | {'Z(2f0)_tuner':^20} | {'漏极总 Z(2f0)':^20} | {'PAE%':^7} | {'Pout':^7}")
    print("-" * 96)
    for p in out:
        zf = f"{p['fundamental_z_opt']['r']:.2f}{p['fundamental_z_opt']['x']:+.2f}j"
        zt = f"{p['second_harmonic_z_opt_tuner']['r']:.2f}{p['second_harmonic_z_opt_tuner']['x']:+.2f}j"
        zg = f"{p['second_harmonic_z_opt']['r']:.2f}{p['second_harmonic_z_opt']['x']:+.2f}j"
        print(f" {p['freq_ghz']:^9.2f} | {zf:^20} | {zt:^20} | {zg:^20} | "
              f"{p['pae_percent']:^7.2f} | {p['pout_dbm']:^7.2f}")
    print("=" * 96)

    return out


if __name__ == "__main__":
    scan_harmonic_loadpull()
