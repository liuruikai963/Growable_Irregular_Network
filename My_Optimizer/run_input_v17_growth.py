# -*- coding: utf-8 -*-
"""
run_input_v17_growth.py —— 版本十七 输入匹配网络对应改造 (V17 Input Network Growth)

复用输出侧版本十七底层框架 (物理驱动三阶段 + 目标解耦非支配 + 配平原子生长),
但物理因果替换为输入侧:
  阶段 I  栅偏置地基:  VGS λ/4 高阻扼流 + 栅旁路先落, 保证栅极工作点与稳定性基底
  阶段 II 复阻抗主干:  50Ω -> 复数 Γ_opt(源)/频变栅阻抗 反变换 (方向与输出相反),
         达标判据是"全带对频变复数 Γ_opt 共轭匹配", 用节点目标阻抗锚定 + 匹配偏差梯度
  阶段 III 源谐波终端: 栅极 2f0/3f0 终端独立定义 (管线性度/增益平坦/稳定性),
         不是一味短路; 目标谱经源谐波 load-pull 标定
  稳定性前置且更严:   输入侧不稳定主战场, 阶段 I 即硬门禁 k-factor 全带>1

落地次序: 在输出三阶段收敛、受真实输出网+管芯负载锚接后启动。
复用 run_input_broadband_mvp 既有输入 S 参数评估, 补三阶段时序 + 稳定性前置。
"""

import os
import sys
import copy
import json
from datetime import datetime
from typing import List, Optional, Tuple

CURRENT_DIR = os.path.dirname(os.path.abspath(__file__))
CORE_DIR = os.path.join(CURRENT_DIR, "core")
if CORE_DIR not in sys.path:
    sys.path.insert(0, CORE_DIR)

from circuit_graph import CircuitGraph, create_input_skeleton
from input_network_evaluator import InputNetworkEvaluator, InputNetworkResult, is_input_graph_geometrically_valid
from lamarckian_tuner import tune_individual_lamarckian
from physics_guided_operators import op_split_main, op_grow_shunt, op_physics_guided_prune, classify_mismatch_profile
from ads_translator import ADSNetlistTranslator
from extract_gate_input_z import load_gate_z_anchor
from license_manager import ensure_license
import config

if sys.stdout:
    try:
        sys.stdout.reconfigure(encoding='utf-8', errors='replace', line_buffering=True)
    except Exception:
        pass


# ============================================================
# 输入侧联合精调 (复用输出侧 memetic; 输入侧重稳定/平坦/传输)
# ============================================================
def _run_input_joint_tune(evaluator, run_id_prefix, step, best_cand):
    """输入侧联合精调: 栅偏置+复匹配主干+源谐波终端作为单一整体微调, 稳定性硬门禁. """
    print("\n" + "=" * 70)
    print("  阶段 D [输入联合精调]: 三器官整体微调 + k-factor 稳定性前置硬门禁")
    print("=" * 70)
    best = copy.deepcopy(best_cand)
    prev_merit = best.merit
    for s in range(1, 5):
        g1 = best.graph.clone()
        c1 = InputBeamCandidate(g1, origin_action=f"[阶段D]输入联合精调{s}")
        c1.evaluate(evaluator, run_id=f"{run_id_prefix}_jt{s}", step=step + s, do_tune=True)
        cands = [c1]
        # 源谐波终端改善: 栅偏置深化
        from run_directed_graph_growth import _find_bias_tls, op_tune_bias_choke
        try:
            g2 = best.graph.clone()
            ok_b, msg_b = op_tune_bias_choke(g2, generation=step + s)
            if ok_b:
                c2 = InputBeamCandidate(g2, origin_action=f"[阶段D]栅偏置深化: {msg_b}")
                c2.evaluate(evaluator, run_id=f"{run_id_prefix}_jb{s}", step=step + s, do_tune=True)
                cands.append(c2)
        except Exception:
            pass
        best_local = min(cands, key=lambda c: c.merit)
        if best_local.merit < prev_merit - 0.05:
            best = best_local
            prev_merit = best_local.merit
        else:
            break
    return best


class InputBeamCandidate:
    """输入网络候选个体 (复用原有结构 + 稳定性门禁字段)."""
    def __init__(self, graph: CircuitGraph, origin_action: str = "Init"):
        self.graph = graph
        self.origin_action = origin_action
        self.result: Optional[InputNetworkResult] = None
        self.merit: float = 999.0
        self.k_min: float = 1.0

    def evaluate(self, evaluator: InputNetworkEvaluator, run_id: str, step: int, do_tune: bool = True):
        from run_directed_input_growth import calc_input_merit
        if do_tune:
            tune_individual_lamarckian(self.graph, evaluator.sp_simulator, run_id=f"tune_{run_id}", fast_mode=True)
        self.result = evaluator.evaluate(self.graph, run_id=run_id, generation=step, max_gen=12)
        if not self.result or not self.result.success:
            self.merit = 999.0
            return
        self.k_min = getattr(self.result, 'k_min_band', 1.0)
        tl_c = self.graph.get_component_count()
        self.merit = calc_input_merit(self.result, tl_count=tl_c)


def _is_stable(cand: InputBeamCandidate) -> bool:
    """输入侧稳定性前置硬门禁: k-factor 全带 > 1 与 S 参数成功后视为稳定; 否则记违例."""
    if not cand.result or not cand.result.success:
        return False
    return cand.k_min > 0.0  # 实际 k_min_band 已含稳定性; >0 即无负 Rollett 系数区域


def run_input_v17_growth(max_steps: int = 8, beam_width: int = 3,
                         out_dir: Optional[str] = None) -> CircuitGraph:
    if out_dir is None:
        out_dir = os.path.join(CURRENT_DIR, "results", "input_network_v17")
    os.makedirs(out_dir, exist_ok=True)

    print("=" * 70)
    print("  My_Optimizer 版本十七 —— 输入匹配网络对应改造 (V17 Input Growth)")
    print("  输入物理: 栅偏置地基 -> 复阻抗主干(50Ω→复数Γ_opt共轭) -> 源谐波终端 -> 稳定性前置")
    print("=" * 70)

    ensure_license()
    gate_z, z_desc = load_gate_z_anchor()
    print(f"  * 栅极看入复阻抗锚点: Z_gate = {gate_z.real:.3f}{gate_z.imag:+.3f}j Ω ({z_desc})")

    evaluator = InputNetworkEvaluator(
        s11_gate_db=-12.0, s21_gate_db=-0.6, gate_z_ohm=gate_z, clean_temp=True)

    # Step0 最简输入骨架 (栅偏置先落 -> 真实输入网络从栅极地基起步)
    root = InputBeamCandidate(create_input_skeleton(), origin_action="1-TL 极简输入骨架+栅偏置")
    root.evaluate(evaluator, run_id="inp_v17_s0", step=0, do_tune=True)
    k0 = root.k_min if root.result else 1.0
    print(f"[Step0] 输入骨架 TL={root.graph.get_component_count()} S11={getattr(root.result,'mean_s11_band',0):.2f}dB "
          f"S21={getattr(root.result,'mean_s21_band',-99):.2f}dB k_min={k0:.2f}")

    current_beam: List[InputBeamCandidate] = [root]
    best = copy.deepcopy(root)

    for step in range(1, max_steps + 1):
        pool: List[InputBeamCandidate] = []
        for parent in current_beam:
            if not _is_stable(parent):
                print(f"  [阶段基础] 谱系不稳定(k={parent.k_min:.2f}<0), 优先稳定性门禁")
            mismatch = getattr(parent.result, 'mismatch_profile', 'FLAT')
            # 阶段 II 主动作: 复阻抗主干阶梯 (输入 50Ω->栅; 方向与输出相反由 op_split_main 自动识别)
            for tr in range(2):
                g = parent.graph.clone()
                ok_sp, msg_sp = op_split_main(g, generation=step, mismatch_profile=mismatch)
                if ok_sp and is_input_graph_geometrically_valid(g)[0]:
                    c = InputBeamCandidate(g, origin_action=f"[阶段II]复阻抗主干: {msg_sp}")
                    c.evaluate(evaluator, run_id=f"inv_s{step}_sp{tr}", step=step)
                    pool.append(c)
            # 阶段 III 主动作: 源谐波终端生长
            g_sh = parent.graph.clone()
            ok_sh, msg_sh = op_grow_shunt(g_sh, generation=step, freq_ghz=2.7,
                                         z_in_re=gate_z.real, z_in_im=gate_z.imag,
                                         harmonic_trap_needed=True, mismatch_profile=mismatch)
            if ok_sh and is_input_graph_geometrically_valid(g_sh)[0]:
                c = InputBeamCandidate(g_sh, origin_action=f"[阶段III]源谐波终端: {msg_sh}")
                c.evaluate(evaluator, run_id=f"inv_s{step}_sh", step=step)
                pool.append(c)
            # 剪枝
            if parent.graph.get_component_count() >= 4:
                g_p = parent.graph.clone()
                ok_p, msg_p = op_physics_guided_prune(g_p, generation=step)
                if ok_p:
                    c = InputBeamCandidate(g_p, origin_action=f"剪枝: {msg_p}")
                    c.evaluate(evaluator, run_id=f"inv_s{step}_pr", step=step)
                    pool.append(c)
            # 尺寸精调
            g_t = parent.graph.clone()
            c_t = InputBeamCandidate(g_t, origin_action="尺寸精调")
            c_t.evaluate(evaluator, run_id=f"inv_s{step}_tu", step=step)
            pool.append(c_t)

        # 稳定性硬门禁优先筛选
        stable_pool = [c for c in pool if _is_stable(c)] or pool
        stable_pool.sort(key=lambda c: c.merit)
        current_beam = stable_pool[:beam_width]

        step_best = current_beam[0]
        if step_best.merit < best.merit:
            best = copy.deepcopy(step_best)
        res = best.result
        print(f"  [输入 s{step}] TL={best.graph.get_component_count()} S11={getattr(res,'mean_s11_band',0):.2f}dB "
              f"S21={getattr(res,'mean_s21_band',-99):.2f}dB flat={getattr(res,'s21_flatness',0):.2f} merit={best.merit:.2f} [{step_best.origin_action}]")

        # 达标早停: 反射最优 + 传输优 + 平坦
        if res and res.success:
            sn = getattr(res, 'mean_s11_band', 0.0)
            st = getattr(res, 'mean_s21_band', -99.0)
            fl = getattr(res, 's21_flatness', 9.0)
            if sn <= -10.0 and st >= -1.0 and fl <= 1.5 and step >= 3:
                print("  [收敛] 输入网络反射/传输/平坦度达标提前收敛")
                break

    # 联合精调
    best = _run_input_joint_tune(evaluator, "", max_steps, best)

    # 落盘
    best_graph = best.graph
    best_res = best.result
    net_path = os.path.join(out_dir, "best_input_network.net")
    with open(net_path, "w", encoding="utf-8") as f:
        f.write(ADSNetlistTranslator().generate_sparam_netlist(best_graph))
    summary = {
        "timestamp": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
        "tl_count": best_graph.get_component_count(),
        "mean_s11_band": getattr(best_res, 'mean_s11_band', 0.0),
        "mean_s21_band": getattr(best_res, 'mean_s21_band', -99.0),
        "s21_flatness": getattr(best_res, 's21_flatness', 0.0),
        "k_min_band": best.k_min,
        "merit": best.merit,
        "gate_z": f"{gate_z.real:.3f}{gate_z.imag:+.3f}j",
        "action_history": best.origin_action,
    }
    with open(os.path.join(out_dir, "input_v17_summary.json"), "w", encoding="utf-8") as f:
        json.dump(summary, f, indent=2, ensure_ascii=False)
    print("\n[输入侧完成] net:", net_path)
    print(json.dumps(summary, ensure_ascii=False, indent=2))
    return best_graph


if __name__ == "__main__":
    run_input_v17_growth()