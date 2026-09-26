# -*- coding: utf-8 -*-
"""
diag_v17_stub_rematch.py —— 判决实验: "谐波支节 + 主干再匹配" 能否把 PAE 找回来

前序诊断 (diag_v17_harmonic_feasibility.py) 已确认三件事:
  [A] 支节挂漏极 N_drain_net (加权 9.41Ω) 远优于挂输出侧 N_main_rf (22.28Ω)
  [B] 单支节加权下限 ~6.74Ω @ W=4.0/L=18.0mm (现行窗口 9.0~14.5mm 够不到)
  [C] 但所有能压低 |Z(2f0)| 的支节都伴随 PAE 崩塌 (56.1% -> 16~32%)

关键疑问: [C] 的 PAE 崩塌是在"支节挂上后不重新匹配基波"的前提下测得的, 属于最坏情形。
         真实算法阶段D 会对主干做联合精调, 支节引入的基波容抗本应由主干电长度重新旋转回来。
         故本实验在挂上支节后放开主干 TL_main 长度自由度, 回答:
         "支节压谐波 + 主干再匹配" 能否同时拿到低 |Z(2f0)| 与高 PAE?

判决标准 (对齐版本十五真实双网基线 PAE_w=58.72% / PAE_min=53.68%):
  若存在配置满足 zh2_weighted <= 6Ω 且 PAE_w >= 58.72%
    -> 目标可达: 算法侧只需修 _out_net_rank(强制挂漏极) + 扩 HARMONIC_L_RANGE, 无需改目标口径
  若不存在
    -> 全带 4Ω 口径本身过苛 (2:1 倍频程物理上难全带短 2f0), 需重定目标权重/阈值
"""

import os
import sys
import json
import time

CURRENT_DIR = os.path.dirname(os.path.abspath(__file__))
CORE_DIR = os.path.join(CURRENT_DIR, "core")
if CORE_DIR not in sys.path:
    sys.path.insert(0, CORE_DIR)
if CURRENT_DIR not in sys.path:
    sys.path.insert(0, CURRENT_DIR)

from multi_fidelity_evaluator import MultiFidelityEvaluator
from diag_v17_harmonic_feasibility import build_v17_best_graph, add_shunt_stub, measure, fmt

if sys.stdout:
    try:
        sys.stdout.reconfigure(encoding='utf-8', errors='replace', line_buffering=True)
    except Exception:
        pass

BASE_MAIN_L = 14.505
STUB_W = 4.0
STUB_LS = (9.0, 12.0, 14.5, 16.0, 18.0)
MAIN_LS = (10.0, 12.5, 14.505, 17.0, 20.0)
BASELINE_PAE_W = 58.72
BASELINE_PAE_MIN = 53.68


def with_main_len(g, L):
    g.components["TL_main"].params["L"] = round(L, 3)
    return g


def main():
    t0 = time.time()
    print("=" * 108)
    print("  版本十七 判决实验: 谐波支节(挂漏极) + 主干 TL_main 再匹配")
    print(f"  支节: W={STUB_W}mm 挂 N_drain_net | 主干长度扫描 {MAIN_LS} mm")
    print(f"  基线参照(版本十五真实双网): PAE_w={BASELINE_PAE_W}% / PAE_min={BASELINE_PAE_MIN}%")
    print("=" * 108)

    ev = MultiFidelityEvaluator(enable_hb=True)

    rows = []

    # ---------- 参照组: 无支节, 仅扫主干 ----------
    print("\n" + "-" * 108)
    print("[0] 参照: 无支节, 仅主干 TL_main 长度扫描")
    print("-" * 108)
    print(f"  {'L_main':>8} | {'Z@3.6G':>8} {'Z@5.4G':>8} {'Z@7.2G':>8} | {'加权':>8} | "
          f"{'PAE_w%':>7} {'PAE_min':>8} {'Pout_min':>9} {'Pdc_max':>8}")
    print("  " + "-" * 104)
    for Lm in MAIN_LS:
        g = with_main_len(build_v17_best_graph(), Lm)
        r = measure(ev, g, f"base_lm{int(Lm*10)}")
        if not r.get("ok"):
            print(f"  {Lm:8.3f} |  (测量失败)")
            continue
        pae_min = min([v for v in r["pae"].values() if v is not None] or [0.0])
        rows.append({"stub_L": None, "main_L": Lm, "zh2w": r["zh2_weighted"],
                     "z36": r["zh2"][3.6], "z54": r["zh2"][5.4], "z72": r["zh2"][7.2],
                     "pae_w": r["pae_w"], "pae_min": pae_min,
                     "pout_min": r["pout_min"], "pdc_max": r["pdc_max"]})
        print(f"  {Lm:8.3f} | {fmt(r['zh2'][3.6])} {fmt(r['zh2'][5.4])} {fmt(r['zh2'][7.2])} | "
              f"{fmt(r['zh2_weighted'])} | {fmt(r['pae_w'],1)} {fmt(pae_min,1)} "
              f"{fmt(r['pout_min'])} {fmt(r['pdc_max'])}")

    # ---------- 主实验: 挂支节 + 主干再匹配 ----------
    for sL in STUB_LS:
        print("\n" + "-" * 108)
        print(f"[1] 支节 W={STUB_W} L={sL}mm @N_drain_net  +  主干 TL_main 长度扫描")
        print("-" * 108)
        print(f"  {'L_main':>8} | {'Z@3.6G':>8} {'Z@5.4G':>8} {'Z@7.2G':>8} | {'加权':>8} | "
              f"{'PAE_w%':>7} {'PAE_min':>8} {'Pout_min':>9} {'Pdc_max':>8}")
        print("  " + "-" * 104)
        for Lm in MAIN_LS:
            g = with_main_len(build_v17_best_graph(), Lm)
            add_shunt_stub(g, "N_drain_net", STUB_W, sL, "rm")
            r = measure(ev, g, f"stub{int(sL*10)}_lm{int(Lm*10)}")
            if not r.get("ok"):
                print(f"  {Lm:8.3f} |  (测量失败)")
                continue
            pae_min = min([v for v in r["pae"].values() if v is not None] or [0.0])
            rows.append({"stub_L": sL, "main_L": Lm, "zh2w": r["zh2_weighted"],
                         "z36": r["zh2"][3.6], "z54": r["zh2"][5.4], "z72": r["zh2"][7.2],
                         "pae_w": r["pae_w"], "pae_min": pae_min,
                         "pout_min": r["pout_min"], "pdc_max": r["pdc_max"]})
            print(f"  {Lm:8.3f} | {fmt(r['zh2'][3.6])} {fmt(r['zh2'][5.4])} {fmt(r['zh2'][7.2])} | "
                  f"{fmt(r['zh2_weighted'])} | {fmt(r['pae_w'],1)} {fmt(pae_min,1)} "
                  f"{fmt(r['pout_min'])} {fmt(r['pdc_max'])}")

    # ---------- 汇总判决 ----------
    print("\n" + "=" * 108)
    print("[汇总] 每组支节长度下的最优配置")
    print("=" * 108)
    print(f"  {'支节L':>7} | {'最优PAE_w配置':>28} | {'PAE_w%':>7} {'PAE_min':>8} {'加权Ω':>8} {'Z@3.6':>8} | "
          f"{'最优谐波配置':>24} | {'加权Ω':>8} {'PAE_w%':>7}")
    print("  " + "-" * 104)

    stub_groups = {None: [r for r in rows if r["stub_L"] is None]}
    for sL in STUB_LS:
        stub_groups[sL] = [r for r in rows if r["stub_L"] == sL]

    best_overall = None
    for sL, grp in stub_groups.items():
        if not grp:
            continue
        b_pae = max(grp, key=lambda x: x["pae_w"])
        b_harm = min(grp, key=lambda x: x["zh2w"])
        tag = "无支节" if sL is None else f"{sL:.1f}mm"
        print(f"  {tag:>7} | L_main={b_pae['main_L']:6.3f}            | "
              f"{b_pae['pae_w']:7.2f} {b_pae['pae_min']:8.2f} {b_pae['zh2w']:8.2f} {b_pae['z36']:8.2f} | "
              f"L_main={b_harm['main_L']:6.3f}      | {b_harm['zh2w']:8.2f} {b_harm['pae_w']:7.2f}")
        # 候选: 谐波 <=6Ω 且 PAE_w 最高
        if b_harm["zh2w"] <= 6.0:
            if best_overall is None or b_harm["pae_w"] > best_overall["pae_w"]:
                best_overall = b_harm

    print("\n" + "=" * 108)
    print("[判决]")
    print("=" * 108)
    if best_overall:
        print(f"  存在 zh2_weighted<=6Ω 的配置: 支节L={best_overall['stub_L']}mm + "
              f"L_main={best_overall['main_L']}mm")
        print(f"    -> 加权={best_overall['zh2w']:.2f}Ω  PAE_w={best_overall['pae_w']:.2f}%  "
              f"PAE_min={best_overall['pae_min']:.2f}%  Pout_min={best_overall['pout_min']:.2f}dBm  "
              f"Pdc_max={best_overall['pdc_max']:.2f}W")
        if best_overall["pae_w"] >= BASELINE_PAE_W:
            print(f"    >>> 判决: 目标可达! (PAE_w {best_overall['pae_w']:.2f}% >= 基线 {BASELINE_PAE_W}%)")
            print(f"        -> 只需修 _out_net_rank(强制挂漏极) + 扩 HARMONIC_L_RANGE, 不必改目标口径")
        else:
            gap = BASELINE_PAE_W - best_overall["pae_w"]
            print(f"    >>> 判决: 谐波可达但 PAE 仍差 {gap:.2f} 个百分点 (最坏情形下测)")
            print(f"        -> 需算法侧联合精调补偿; 若训练后仍达不到, 再考虑重定目标口径")
    else:
        print("  不存在 zh2_weighted<=6Ω 的配置 (主干再匹配也救不回来)")
        print("    -> 判决: 全带 4Ω 口径过苛, 需重定谐波目标 (放宽阈值 / 改权重 / 只锚最痛低频端)")

    out_dir = os.path.join(CURRENT_DIR, "results", "v17_harmonic_diag")
    os.makedirs(out_dir, exist_ok=True)
    out_path = os.path.join(out_dir, "stub_rematch.json")
    with open(out_path, "w", encoding="utf-8") as f:
        json.dump({"rows": rows, "best_overall": best_overall}, f, ensure_ascii=False, indent=2)

    print(f"\n[落盘] {out_path}")
    print(f"[耗时] {time.time()-t0:.1f}s")
    print("=" * 108)


if __name__ == "__main__":
    main()
