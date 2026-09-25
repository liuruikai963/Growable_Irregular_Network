# -*- coding: utf-8 -*-
"""
diag_output_eval.py —— 版本十六三期 低频 Pdc 根因诊断 (v3)
精确重建三期最优输出网 (TL=4: 主干2节阶梯 + 偏置双节低Q),
对 5 黄金频点跑大信号 HB, 提取逐频 PAE/Pout/Pdc 与漏极 2f0 谐波阻抗 |Z_drain(2f0)|,
以判定 Pdc 滞留 30W 的物理病根是 "谐波泄漏" 还是 "基波低效"。

三期最新网表 best_3port_circuit.net (2026-09-25 21:37):
  TL_main          N_P1 → N_step_7         W=4.660  L=7.091
  TL_ser_4         N_step_7 → N_main_rf    W=3.750  L=8.077
  TL_bias          N_P1 → N_bias_mid_6     W=0.905  L=9.429   近管芯高阻扼流
  TL_bias_lowQ_3   N_bias_mid_6 → N_P3     W=3.710  L=7.480   近去耦加宽低阻
"""
import os
import sys

CORE = os.path.join(os.path.dirname(os.path.abspath(__file__)), "core")
if CORE not in sys.path:
    sys.path.insert(0, CORE)

from circuit_graph import ComponentNode, NetNode, create_3port_skeleton
from multi_fidelity_evaluator import MultiFidelityEvaluator


def build_best_graph_v3():
    """重建三期 v3 最优 TL=4 偏置双节拓扑"""
    g = create_3port_skeleton()

    # 1) 主干两节: TL_main -> N_step_7 -> TL_ser_4 -> N_main_rf
    g.components["TL_main"].params.update({"W": 4.660, "L": 7.091})
    g.disconnect("TL_main", "N_main_rf")
    n7 = NetNode("N_step_7")
    g.add_net(n7)
    g.add_component(ComponentNode("TL_ser_4", "TL", params={"W": 3.750, "L": 8.077}))
    g.connect("TL_main", "N_step_7")
    g.connect("TL_ser_4", "N_step_7")
    g.connect("TL_ser_4", "N_main_rf")

    # 2) 偏置双节: TL_bias 高阻扼流 + TL_bias_lowQ_3 加宽低阻
    g.components["TL_bias"].params.update({"W": 0.905, "L": 9.429})
    g.disconnect("TL_bias", "N_vdd_in")
    n_mid = NetNode("N_bias_mid_6")
    g.add_net(n_mid)
    g.add_component(ComponentNode("TL_bias_lowQ_3", "TL", params={"W": 3.710, "L": 7.480}))
    g.connect("TL_bias", "N_bias_mid_6")
    g.connect("TL_bias_lowQ_3", "N_bias_mid_6")
    g.connect("TL_bias_lowQ_3", "N_vdd_in")

    return g


def main():
    g = build_best_graph_v3()
    tl_count = sum(1 for c in g.components.values() if c.comp_type == 'TL')
    print(f"=== 已重建三期 v3 最优输出网 (TL={tl_count}) ===")
    for c_id, comp in g.components.items():
        print(f"  {c_id:18s} {comp.comp_type} {comp.params}")
    print()

    ev = MultiFidelityEvaluator(enable_hb=True)
    r = ev.evaluate(g, run_id="v16_v3_diag", generation=1)

    print("=" * 70)
    print("逐频大信号 HB 诊断结果 (三期 v3 TL=4 偏置双节)")
    print("=" * 70)
    if not r.success:
        print("评估失败:", r.error_msg, r.fitness)
        sys.exit(1)
    print(f"fidelity={r.fidelity_level}  success={r.success}  fitness={r.fitness:.4f}")
    print(f"pae_w={r.pae_weighted:.2f}  pae_18={r.pae_18:.2f}  pae_225={r.pae_225:.2f}  "
          f"pae_27={r.pae_27:.2f}  pae_315={r.pae_315:.2f}  pae_36={r.pae_36:.2f}")
    print(f"pout_min={r.pout_min:.2f}  pout_18={r.pout_18:.2f} pout_225={r.pout_225:.2f} "
          f"pout_27={r.pout_27:.2f}  pout_315={r.pout_315:.2f}  pout_36={r.pout_36:.2f}")
    pdc_pts = {
        "pdc_18": r.pdc_18, "pdc_27": r.pdc_27, "pdc_36": r.pdc_36,
        "pdc_at_33": r.pdc_at_33, "pdc_max": r.pdc_max,
    }
    print("Pdc:", {k: round(v, 2) for k, v in pdc_pts.items()})
    print(f"S11={r.mean_s11_band:.2f} S21={r.mean_s21_band:.2f} S31={r.mean_s31_band:.2f} "
          f"R_dc={r.r_dc:.3f}ohm  harmonic_trap_needed={r.harmonic_trap_needed}  profile={r.mismatch_profile}")

    # 谐波阻抗明细
    if r.hb_result is not None:
        print("\n--- hb_result 全部导出字段 ---")
        for k, v in vars(r.hb_result).items():
            if isinstance(v, float):
                print(f"  {k} = {v:.4f}")
            elif isinstance(v, (int, str, bool)) or v is None:
                print(f"  {k} = {v}")
            elif isinstance(v, (list, tuple)):
                print(f"  {k} = {[round(x, 4) if isinstance(x, float) else x for x in v]}")
            else:
                print(f"  {k} = {type(v)}")

    # 基波效率解剖: PAE ~ (Pout-Pin)/Pdc, 反推漏极基波效率
    pin = 1.0  # 30 dBm
    print("\n--- 基波效率解剖 (Pin=30dBm=1W) ---")
    for name, po, pdc in [
        ("1.80", r.pout_18, r.pdc_18), ("2.25", r.pout_225, None),
        ("2.70", r.pout_27, r.pdc_27), ("3.15", r.pout_315, None),
        ("3.60", r.pout_36, r.pdc_36),
    ]:
        po_w = 10 ** (po / 10.0) / 1000.0
        if pdc and pdc > 0:
            eta = (po_w - pin) / pdc * 100.0
            de = po_w / pdc * 100.0
            print(f"  {name}GHz: Pout={po_w:.2f}W  Pdc={pdc:.2f}W  PAE={eta:.1f}%  DE_rough={de:.1f}%  Idd={pdc/28.0:.3f}A")
        else:
            print(f"  {name}GHz: Pout={po_w:.2f}W  (pdc未导)")

    # 谐波偏离度 2f0 阻抗
    print(f"\n[结论判据] 若低频 2f0 对应的 |Z_drain(2f0)|>5Ω 则谐波泄漏主导; "
          f"若阻抗已低但 DE_rough 仍低则基波低效主导。")


if __name__ == "__main__":
    main()
