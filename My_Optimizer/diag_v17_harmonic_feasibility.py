# -*- coding: utf-8 -*-
"""
diag_v17_harmonic_feasibility.py —— 版本十七 谐波目标可达性取证诊断

背景 (2026-09-26 两轮全流程均未达标):
  轮1 (三修复): TL=3, PAE_w=56.08%, |Z(2f0)|=18.25Ω
  轮2 (四修复): TL=3, PAE_w=56.10%, |Z(2f0)|=13.91Ω
  基线 (版本十五双网真实): PAE 58.72% / 最低 53.68%
  -> 两轮几乎零改善, 且阶段C 一次都没把 |Z(2f0)| 压下来。需先回答"靶子是否可达"。

本脚本做两件事 (纯取证, 不改算法):
  [1] 逐频分解: 把加权指标 zh2_weighted = 0.25*Z(3.6G) + 0.50*Z(5.4G) + 0.25*Z(7.2G)
      拆开, 看当前拓扑到底卡在哪一个谐波上。
      (z_h2 定义: HB @Pin=33dBm 的 |V_drain(2f0) / I_drain(2f0)|, 大信号 V/I 比)
  [2] 长度可达性扫描: 在漏极节点挂不同长度/宽度的并联开路支节, 用真实 HB 扫出
      "加权指标能达到的最小值", 与现行 HARMONIC_L_RANGE=(9.0,14.5)mm 窗口对比,
      判定窗口是否物理上够不到主权重谐波 (5.4GHz 占 50% 权重)。
"""

import os
import sys
import json
import time

CURRENT_DIR = os.path.dirname(os.path.abspath(__file__))
CORE_DIR = os.path.join(CURRENT_DIR, "core")
if CORE_DIR not in sys.path:
    sys.path.insert(0, CORE_DIR)

from circuit_graph import CircuitGraph, ComponentNode, NetNode, create_3port_skeleton
from multi_fidelity_evaluator import MultiFidelityEvaluator

if sys.stdout:
    try:
        sys.stdout.reconfigure(encoding='utf-8', errors='replace', line_buffering=True)
    except Exception:
        pass

# 三个基频 -> 对应二次谐波 (加权口径)
BASE_TO_2F0 = {1.8: 3.6, 2.7: 5.4, 3.6: 7.2}
WEIGHTS = {1.8: 0.25, 2.7: 0.50, 3.6: 0.25}
Z_TARGET_OHM = 4.0


def build_v17_best_graph() -> CircuitGraph:
    """重建版本十七落盘最优拓扑 (results/v17_phased_output/best_3port_circuit.net)"""
    g = create_3port_skeleton()

    # MLIN:TL_main        N_P1 -> net_N_main_rf    W=4.089 L=14.505
    # MLIN:TL_bias        N_P1 -> net_N_bias_mid_6 W=1.049 L=12.366
    # MLIN:TL_bias_lowQ_3 net_N_bias_mid_6 -> N_P3 W=3.024 L=6.000
    g.components["TL_main"].params.update({"W": 4.089, "L": 14.505})

    g.components["TL_bias"].params.update({"W": 1.049, "L": 12.366})
    g.disconnect("TL_bias", "N_vdd_in")
    n_mid = NetNode("N_bias_mid_6")
    g.add_net(n_mid)
    g.add_component(ComponentNode("TL_bias_lowQ_3", "TL", params={"W": 3.024, "L": 6.000}))
    g.connect("TL_bias", "N_bias_mid_6")
    g.connect("TL_bias_lowQ_3", "N_bias_mid_6")
    g.connect("TL_bias_lowQ_3", "N_vdd_in")

    return g


def add_shunt_stub(g: CircuitGraph, mount_net: str, W: float, L: float, tag: str) -> str:
    """在 mount_net 上挂一根并联开路支节"""
    sid = f"TL_probe_{tag}"
    oid = f"N_probe_open_{tag}"
    g.add_component(ComponentNode(sid, "TL", params={"W": round(W, 3), "L": round(L, 3)}))
    g.add_net(NetNode(oid))
    g.connect(sid, mount_net)
    g.connect(sid, oid)
    return sid


def measure(ev: MultiFidelityEvaluator, g: CircuitGraph, tag: str) -> dict:
    """跑 SP + 3 频点合并 HB, 返回逐频 PAE/Pout/Pdc 与逐频 |Z_drain(2f0)|"""
    out = {"tag": tag, "ok": False}
    try:
        sp_netlist = ev.translator.generate_sparam_netlist(g)
        netlist_file = os.path.join(ev.sp_simulator.work_dir, f"candidate_{tag}.net")
        with open(netlist_file, "w", encoding="utf-8") as f:
            f.write(sp_netlist)

        sp_res = ev.sp_simulator.simulate(g, run_id=f"sp_{tag}")
        out["s11"] = getattr(sp_res, "mean_s11_band", None)
        out["s21"] = getattr(sp_res, "mean_s21_band", None)
        out["s31"] = getattr(sp_res, "mean_s31_band", None)

        hb_net = ev.hb_simulator.build_multi_freq_hb_netlist_for_netlist_file(
            netlist_file, run_id=f"hbmf_{tag}", pin_dbm=ev.pin_dbm,
            freq_start_ghz=1.8, freq_stop_ghz=3.6, freq_step_ghz=0.9)
        mf = ev.hb_simulator.simulate_multi_freq_netlist(
            hb_net, run_id=f"hbmf_{tag}", pin_dbm=ev.pin_dbm)

        zh2 = {}
        pae = {}
        pout = {}
        pdc = {}
        for base, h2 in BASE_TO_2F0.items():
            r = mf.get(base)
            if r is not None and r.success:
                zh2[h2] = r.z_drain_h2_ohm
                pae[base] = r.pae_at_33
                pout[base] = r.pout_at_33
                pdc[base] = r.pdc_at_33
            else:
                zh2[h2] = None
                pae[base] = None
                pout[base] = None
                pdc[base] = None

        out["zh2"] = zh2
        out["pae"] = pae
        out["pout"] = pout
        out["pdc"] = pdc
        out["pae_w"] = (0.25 * (pae[1.8] or 0) + 0.50 * (pae[2.7] or 0) + 0.25 * (pae[3.6] or 0))
        valid_pout = [v for v in pout.values() if v is not None]
        out["pout_min"] = min(valid_pout) if valid_pout else None
        valid_pdc = [v for v in pdc.values() if v is not None]
        out["pdc_max"] = max(valid_pdc) if valid_pdc else None

        if all(zh2[h] is not None for h in (3.6, 5.4, 7.2)):
            out["zh2_weighted"] = (0.25 * zh2[3.6] + 0.50 * zh2[5.4] + 0.25 * zh2[7.2])
            out["ok"] = True
        else:
            out["zh2_weighted"] = None
    except Exception as e:
        out["error"] = str(e)
    return out


def fmt(v, nd=2):
    if v is None:
        return "  n/a "
    return f"{v:7.{nd}f}"


def main():
    t0 = time.time()
    print("=" * 100)
    print("  版本十七 谐波目标可达性取证诊断")
    print("  指标口径: z_h2 = HB@Pin33dBm 的 |V_drain(2f0)/I_drain(2f0)| (大信号 V/I 比)")
    print("  加权口径: 0.25*Z(3.6G) + 0.50*Z(5.4G) + 0.25*Z(7.2G)   目标 < 4.0Ω")
    print("=" * 100)

    ev = MultiFidelityEvaluator(enable_hb=True)

    base = build_v17_best_graph()
    tl_n = sum(1 for c in base.components.values() if c.comp_type == 'TL')
    print(f"\n[拓扑] 当前 v17 最优 (TL={tl_n}):")
    for cid, c in base.components.items():
        if c.comp_type == 'TL':
            print(f"    {cid:20s} W={c.params['W']:.3f}  L={c.params['L']:.3f}")

    print("\n" + "-" * 100)
    print("[0] 基线: 无支节")
    print("-" * 100)
    r0 = measure(ev, base, "v17_base")
    if not r0.get("ok"):
        print("  基线测量失败:", r0.get("error"), r0)
        sys.exit(1)
    print(f"  |Z(2f0)| @3.6G={fmt(r0['zh2'][3.6])}Ω  @5.4G={fmt(r0['zh2'][5.4])}Ω  "
          f"@7.2G={fmt(r0['zh2'][7.2])}Ω   => 加权={fmt(r0['zh2_weighted'])}Ω")
    print(f"  PAE(1.8/2.7/3.6)={fmt(r0['pae'][1.8],1)}/{fmt(r0['pae'][2.7],1)}/{fmt(r0['pae'][3.6],1)}%  "
          f"PAE_w={fmt(r0['pae_w'],2)}%  Pout_min={fmt(r0['pout_min'])}dBm  Pdc_max={fmt(r0['pdc_max'])}W")
    print(f"  S11={fmt(r0['s11'])}dB  S21={fmt(r0['s21'])}dB  S31={fmt(r0['s31'])}dB")

    results = [r0]

    # ---------------- 单支节长度扫描 ----------------
    print("\n" + "-" * 100)
    print("[1] 单支节长度扫描 (并联开路支节挂在漏极节点 N_drain_net)")
    print("    说明: 开路支节在 L=λg/4 处呈短路; 现行算法窗口 HARMONIC_L_RANGE=(9.0, 14.5)mm")
    print("-" * 100)
    print(f"  {'W(mm)':>7} {'L(mm)':>7} | {'Z@3.6G':>8} {'Z@5.4G':>8} {'Z@7.2G':>8} | "
          f"{'加权':>8} | {'PAE_w%':>7} {'Pout_min':>9} {'S31':>7}")
    print("  " + "-" * 96)

    sweep_rows = []
    for W in (4.0, 1.8):
        for L in (3.0, 4.0, 5.0, 6.0, 6.5, 7.0, 7.5, 8.0, 8.5, 9.0, 10.0,
                  11.0, 12.0, 13.0, 14.5, 16.0, 18.0, 20.0):
            g = build_v17_best_graph()
            add_shunt_stub(g, "N_drain_net", W, L, f"w{int(W*10)}l{int(L*10)}")
            r = measure(ev, g, f"sw_w{int(W*10)}_l{int(L*10)}")
            results.append(r)
            if not r.get("ok"):
                print(f"  {W:7.2f} {L:7.2f} |  (测量失败)")
                continue
            sweep_rows.append({"W": W, "L": L, **{k: r[k] for k in
                               ("zh2", "zh2_weighted", "pae_w", "pout_min", "s31")}})
            in_win = " *窗口内*" if 9.0 <= L <= 14.5 else ""
            print(f"  {W:7.2f} {L:7.2f} | {fmt(r['zh2'][3.6])} {fmt(r['zh2'][5.4])} "
                  f"{fmt(r['zh2'][7.2])} | {fmt(r['zh2_weighted'])} | {fmt(r['pae_w'],1)} "
                  f"{fmt(r['pout_min'])} {fmt(r['s31'])}{in_win}")

    if sweep_rows:
        best = min(sweep_rows, key=lambda x: x["zh2_weighted"])
        in_win_rows = [x for x in sweep_rows if 9.0 <= x["L"] <= 14.5]
        best_in_win = min(in_win_rows, key=lambda x: x["zh2_weighted"]) if in_win_rows else None
        print("\n  >>> 全扫描最优 : "
              f"W={best['W']:.2f} L={best['L']:.2f}mm  加权={best['zh2_weighted']:.2f}Ω  "
              f"(PAE_w={best['pae_w']:.1f}%, Pout_min={best['pout_min']:.2f}dBm)")
        if best_in_win:
            print("  >>> 现行窗口内最优: "
                  f"W={best_in_win['W']:.2f} L={best_in_win['L']:.2f}mm  "
                  f"加权={best_in_win['zh2_weighted']:.2f}Ω  "
                  f"(PAE_w={best_in_win['pae_w']:.1f}%)")
        print(f"  >>> 基线加权={r0['zh2_weighted']:.2f}Ω  ->  扫描改善幅度 "
              f"{r0['zh2_weighted'] - best['zh2_weighted']:.2f}Ω")

    # ---------------- 双支节组合 ----------------
    print("\n" + "-" * 100)
    print("[2] 双支节组合 (覆盖两个谐波: 一根压 3.6G, 一根压 5.4G)")
    print("-" * 100)
    combos = [(4.0, 11.5, 4.0, 7.8), (4.0, 12.5, 4.0, 8.3),
              (4.0, 11.5, 1.8, 7.8), (1.8, 12.5, 1.8, 8.3),
              (4.0, 10.0, 4.0, 6.0)]
    for W1, L1, W2, L2 in combos:
        g = build_v17_best_graph()
        add_shunt_stub(g, "N_drain_net", W1, L1, "a")
        add_shunt_stub(g, "N_drain_net", W2, L2, "b")
        r = measure(ev, g, f"cmb_{int(W1*10)}_{int(L1*10)}_{int(W2*10)}_{int(L2*10)}")
        results.append(r)
        if not r.get("ok"):
            print(f"  W1={W1} L1={L1} + W2={W2} L2={L2} | 测量失败")
            continue
        print(f"  W1={W1:4.1f} L1={L1:5.1f} + W2={W2:4.1f} L2={L2:5.1f} | "
              f"Z@3.6={fmt(r['zh2'][3.6])} Z@5.4={fmt(r['zh2'][5.4])} Z@7.2={fmt(r['zh2'][7.2])} | "
              f"加权={fmt(r['zh2_weighted'])} | PAE_w={fmt(r['pae_w'],1)}% Pout_min={fmt(r['pout_min'])}")

    # ---------------- 挂载平面对比 ----------------
    print("\n" + "-" * 100)
    print("[3] 挂载平面对比 (同一根支节, 挂漏极 N_drain_net vs 挂主干输出侧 N_main_rf)")
    print("-" * 100)
    for net in ("N_drain_net", "N_main_rf"):
        g = build_v17_best_graph()
        add_shunt_stub(g, net, 4.0, 11.5, "p")
        r = measure(ev, g, f"plane_{net}")
        results.append(r)
        if r.get("ok"):
            print(f"  挂 {net:14s} | Z@3.6={fmt(r['zh2'][3.6])} Z@5.4={fmt(r['zh2'][5.4])} "
                  f"Z@7.2={fmt(r['zh2'][7.2])} | 加权={fmt(r['zh2_weighted'])} | PAE_w={fmt(r['pae_w'],1)}%")

    # ---------------- 落盘 ----------------
    out_dir = os.path.join(CURRENT_DIR, "results", "v17_harmonic_diag")
    os.makedirs(out_dir, exist_ok=True)
    out_path = os.path.join(out_dir, "feasibility_sweep.json")
    with open(out_path, "w", encoding="utf-8") as f:
        json.dump({"baseline": r0, "sweep": results}, f, ensure_ascii=False, indent=2)

    print("\n" + "=" * 100)
    print(f"[结论判据]")
    print(f"  1) 若全扫描最优仍 >> 4Ω -> 目标物理不可达, 需重定谐波目标 (放宽阈值或改权重)")
    print(f"  2) 若全扫描最优 << 4Ω 但最优 L 落在 (9.0,14.5) 窗口外")
    print(f"     -> 不是算法不会长, 而是窗口把可达长度排除了, 需扩 HARMONIC_L_RANGE")
    print(f"  3) 若挂漏极显著优于挂输出侧 -> 强制支节挂漏极平面, 修 _out_net_rank 排序")
    print(f"\n[落盘] {out_path}")
    print(f"[耗时] {time.time()-t0:.1f}s")
    print("=" * 100)


if __name__ == "__main__":
    main()
