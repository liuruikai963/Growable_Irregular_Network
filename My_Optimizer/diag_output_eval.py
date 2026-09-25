# -*- coding: utf-8 -*-
"""
diag_output_eval.py —— 版本十六 低频 Pdc 根因诊断
精确重建最优输出网(best_3port_circuit.net, 5TL: 主干3节阶梯+偏置双节低Q),
对 5 黄金频点跑大信号 HB, 提取逐频 PAE/Pout/Pdc 与漏极 2f0 谐波阻抗 |Z_drain(2f0)|,
以判定 Pdc 滞留 32W 的物理病根是 "谐波泄漏" 还是 "基波低效"。
"""
import os
import sys

CORE = os.path.join(os.path.dirname(os.path.abspath(__file__)), "core")
if CORE not in sys.path:
    sys.path.insert(0, CORE)

from circuit_graph import ComponentNode, NetNode, create_3port_skeleton
from multi_fidelity_evaluator import MultiFidelityEvaluator


def build_best_graph():
    g = create_3port_skeleton()

    # ---- 权威拓扑来自 best_3port_circuit.net ----
    # MLIN:TL_main    N_P1 net_N_step_8      W=5.290 L=5.273
    # MLIN:TL_ser_5   step_8 step_7          W=3.944 L=4.397
    # MLIN:TL_ser_4   step_7 N_main_rf       W=3.613 L=6.109
    # MLIN:TL_bias    N_P1 net_N_bias_mid_6  W=1.035 L=7.327
    # MLIN:TL_bias_lowQ_3 net_bias_mid_6 N_P3 W=4.074 L=8.716
    # C_Block(N_main_rf, N_rf_out)  C_Bypass(N_vdd_in, GND)  [骨架已锁定]

    # 1) 主干三节: 断开 TL_main 与 N_main_rf, 改为 TL_main -> step_8 -> ser_5 -> step_7 -> ser_4 -> N_main_rf
    g.components["TL_main"].params.update({"W": 5.290, "L": 5.273})
    g.disconnect("TL_main", "N_main_rf")
    n_8 = NetNode("N_step_8")
    n_7 = NetNode("N_step_7")
    g.add_net(n_8)
    g.add_net(n_7)
    g.add_component(ComponentNode("TL_ser_5", "TL", params={"W": 3.944, "L": 4.397}))
    g.add_component(ComponentNode("TL_ser_4", "TL", params={"W": 3.613, "L": 6.109}))
    g.connect("TL_main", "N_step_8")
    g.connect("TL_ser_5", "N_step_8")
    g.connect("TL_ser_5", "N_step_7")
    g.connect("TL_ser_4", "N_step_7")
    g.connect("TL_ser_4", "N_main_rf")

    # 2) 偏置双节: TL_bias 高阻 + TL_bias_lowQ 加宽低阻
    g.components["TL_bias"].params.update({"W": 1.035, "L": 7.327})
    g.disconnect("TL_bias", "N_vdd_in")
    n_mid = NetNode("N_bias_mid")
    g.add_net(n_mid)
    g.add_component(ComponentNode("TL_bias_lowQ_3", "TL", params={"W": 4.074, "L": 8.716}))
    g.connect("TL_bias", "N_bias_mid")
    g.connect("TL_bias_lowQ_3", "N_bias_mid")
    g.connect("TL_bias_lowQ_3", "N_vdd_in")

    return g


def main():
    g = build_best_graph()
    print("=== 已重建最优输出网拓扑 ===")
    for c_id, comp in g.components.items():
        print(f"  {c_id:16s} {comp.comp_type} {comp.params}")
    # 连边由 connect() 建立, translator 生成 netlist 时消费
    print()

    ev = MultiFidelityEvaluator(enable_hb=True)
    r = ev.evaluate(g, run_id="v16_diag", generation=1)

    print("=" * 70)
    print("逐频大信号 HB 诊断结果")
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
            print(f"  {name}GHz: Pout={po_w:.2f}W  Pdc={pdc:.2f}W  DE_rough={(po_w/pdc*100):.1f}%  Idd={pdc/28.0:.3f}A")
        else:
            print(f"  {name}GHz: Pout={po_w:.2f}W  (pdc未导)")

    # 谐波偏离度 2f0 阻抗
    print(f"\n[结论判据] z_drain_h2_ohm 见上方 hb_result 字段; "
          f"若低频(1.8=>3.6GHz的2f0)对应的 |Z_drain(2f0)|>5Ω 则谐波泄漏主导; "
          f"若阻抗已低但 DE_rough 仍低则基波低效主导。")


if __name__ == "__main__":
    main()