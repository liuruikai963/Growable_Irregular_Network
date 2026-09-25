# -*- coding: utf-8 -*-
"""
run_directed_input_growth.py —— 物理失配定向输入网络生长规划器 (Directed Input Network Growth Planner)
彻底告别传统盲目大种群遗传算法 (GA) 与随机代际杂交！
严格遵守《算法纯粹自生长与拒斥人为干预铁律》:
从极简 1 根单主干物理骨架起步，以客观物理失配为驱动，
自由开放主干裂变与支路生长（无人工死锁），结合 SciPy 极速连续调谐，在几秒内自发涌现最优输入匹配网络！
"""

import os
import sys
import copy
import time
import json
from datetime import datetime
from typing import Dict, List, Optional, Tuple

CURRENT_DIR = os.path.dirname(os.path.abspath(__file__))
CORE_DIR = os.path.join(CURRENT_DIR, "core")
if CORE_DIR not in sys.path:
    sys.path.insert(0, CORE_DIR)

from circuit_graph import CircuitGraph, create_input_skeleton
from input_network_evaluator import InputNetworkEvaluator, InputNetworkResult, is_input_graph_geometrically_valid
from lamarckian_tuner import tune_individual_lamarckian
from physics_guided_operators import (
    op_split_main,
    op_grow_shunt,
    op_physics_guided_prune,
    classify_mismatch_profile
)
from ads_translator import ADSNetlistTranslator
from extract_gate_input_z import load_gate_z_anchor
import config

if sys.stdout:
    try:
        sys.stdout.reconfigure(encoding='utf-8', errors='replace', line_buffering=True)
    except Exception:
        pass


def calc_input_merit(res: InputNetworkResult, tl_count: int = 4) -> float:
    """
    计算输入网络物理潜能分 (数值越低越好，用于最小化):
    综合带内反射 S11、高频3.6GHz反射、传输损耗 S21、带内平坦度与微带规模
    """
    if not res or not res.success:
        return 999.0

    # 1. 带内平均反射与最差反射惩罚 (dB, 越负越好)
    s11_mean = res.mean_s11_band
    s11_max = getattr(res, 'max_s11_band', s11_mean)
    # 反射目标期望 S11 <= -10 dB
    refl_score = s11_mean + 1.2 * max(0.0, s11_max - (-10.0))

    # 2. 传输插损惩罚 (版本十五修改点 #46 升级: 目标 S21 >= -0.8 dB, 提高透射率至 83% 以上)
    s21_mean = res.mean_s21_band
    trans_loss = abs(s21_mean)  # 越小越好
    trans_hinge = 4.0 * max(0.0, -0.80 - s21_mean)  # 劣于 -0.80 dB 强力弹性惩罚

    # 3. 平坦度惩罚
    flatness = res.s21_flatness

    # 4. 稳定性约束违背
    cv = res.constraint_violation

    # 5. 3.6 GHz 高频端反射针对性补偿 (杜绝高频端滚降驱动不足)
    s11_36 = -10.0
    if res.sp_result and getattr(res.sp_result, 'freqs_ghz', None):
        for f, db in zip(res.sp_result.freqs_ghz, res.sp_result.s11_db):
            if abs(f - 3.6) < 0.06:
                s11_36 = db
                break
    high_edge_loss = 2.5 * max(0.0, s11_36 - (-10.0))

    # 6. 微带规模平滑约束 (鼓励精简版图，达标后抑制过度膨胀)
    size_penalty = 0.20 * max(0, tl_count - 5)

    # 综合分: 越负越优秀
    merit = refl_score + 3.0 * trans_loss + trans_hinge + 2.0 * flatness + 5.0 * cv + high_edge_loss + size_penalty
    return merit


class InputBeamCandidate:
    """输入拓扑候选个体"""
    def __init__(self, graph: CircuitGraph, origin_action: str = "Init"):
        self.graph = graph
        self.origin_action = origin_action
        self.result: Optional[InputNetworkResult] = None
        self.merit: float = 999.0

    def evaluate(self, evaluator: InputNetworkEvaluator, run_id: str, step: int, do_tune: bool = True):
        # 1. 内层连续尺寸快速精调
        if do_tune:
            tune_individual_lamarckian(self.graph, evaluator.sp_simulator, run_id=f"tune_{run_id}", fast_mode=True)
        # 2. S 参数快速精确解算
        self.result = evaluator.evaluate(self.graph, run_id=run_id, generation=step, max_gen=10)
        tl_c = self.graph.get_component_count()
        self.merit = calc_input_merit(self.result, tl_count=tl_c)


def run_directed_input_growth(
    max_steps: int = 6,
    beam_width: int = 3,
    out_dir: Optional[str] = None
) -> CircuitGraph:
    """
    物理失配定向输入网络生长主执行器 (自由生长无限制模式)
    """
    if out_dir is None:
        out_dir = os.path.join(CURRENT_DIR, "results", "input_network")
    os.makedirs(out_dir, exist_ok=True)

    print("=" * 80)
    print("  My_Optimizer —— 物理失配定向输入网络自生长规划器 (Directed Input Growth)")
    print(f"  束搜索分支: {beam_width} | 最大生长步数: {max_steps} 步 | 纯物理驱动从零自生长")
    print("  彻底告别盲目随机遗传，保持物理自由度（主干裂变/支路按需生长），极速连续收敛！")
    print("=" * 80)

    # 1. 载入栅极真实大信号复阻抗锚点
    gate_z, z_desc = load_gate_z_anchor()
    print(f"  * 芯片栅极复阻抗常驻锚点: Z_gate = {gate_z.real:.3f} + j{gate_z.imag:.3f} Ω ({z_desc})")

    evaluator = InputNetworkEvaluator(
        s11_gate_db=-12.0,
        s21_gate_db=-0.6,
        gate_z_ohm=gate_z,
        clean_temp=True
    )

    # 2. 严格从零起步: 最简单主干输入物理骨架
    print("\n[Step 0] 构建最简输入物理骨架 (1 根主微带 + 栅偏置高阻线)...")
    root_graph = create_input_skeleton()
    root_candidate = InputBeamCandidate(root_graph, origin_action="1-TL 极简输入骨架")
    root_candidate.evaluate(evaluator, run_id="inp_step0_root", step=0, do_tune=True)

    res0 = root_candidate.result
    tl0 = root_graph.get_component_count()
    s11_0 = getattr(res0, 'mean_s11_band', 0.0)
    s21_0 = getattr(res0, 'mean_s21_band', 0.0)
    print(f"  初始输入骨架评估: TL={tl0} | S11_mean={s11_0:.2f}dB | S21_mean={s21_0:.2f}dB | 潜能分={root_candidate.merit:.2f}")

    current_beam: List[InputBeamCandidate] = [root_candidate]
    best_candidate: InputBeamCandidate = root_candidate

    # 3. 物理自生长循环
    for step in range(1, max_steps + 1):
        step_start = time.time()
        print(f"\n>>> [输入自生长 Step {step}/{max_steps}] 基于带内反射画像自适应派生...")

        candidate_pool: List[InputBeamCandidate] = []

        for p_idx, parent in enumerate(current_beam):
            mismatch = getattr(parent.result, 'mismatch_profile', 'FLAT')

            # 动作 A: 主干单调阶梯裂变 (派生 2 个不同切分比例的阶梯变体)
            for trial_idx in range(2):
                g_split = parent.graph.clone()
                ok_split, msg_split = op_split_main(g_split, generation=step, mismatch_profile='FLAT')
                if ok_split:
                    valid, v_msg = is_input_graph_geometrically_valid(g_split)
                    if valid:
                        candidate_pool.append(InputBeamCandidate(g_split, origin_action=f"主干裂变: {msg_split}"))

            # 动作 B: 节点支路按需生长 (不设人为限制，完全由物理失配画像探索)
            g_shunt = parent.graph.clone()
            ok_shunt, msg_shunt = op_grow_shunt(
                g_shunt, generation=step, freq_ghz=2.7,
                z_in_re=gate_z.real, z_in_im=gate_z.imag,
                harmonic_trap_needed=False, mismatch_profile=mismatch
            )
            if ok_shunt:
                valid, v_msg = is_input_graph_geometrically_valid(g_shunt)
                if valid:
                    candidate_pool.append(InputBeamCandidate(g_shunt, origin_action=f"支路生长: {msg_shunt}"))

            # 动作 C: 冗余微弱支路剪枝 (如果微带数量偏多，尝试剪除无用枝节)
            if parent.graph.get_component_count() >= 4:
                g_prune = parent.graph.clone()
                ok_prune, msg_prune = op_physics_guided_prune(g_prune, generation=step)
                if ok_prune:
                    candidate_pool.append(InputBeamCandidate(g_prune, origin_action=f"死区剪枝: {msg_prune}"))

            # 动作 D: 保持拓扑，纯连续参数深度微调
            g_tune = parent.graph.clone()
            candidate_pool.append(InputBeamCandidate(g_tune, origin_action="参数局域精调"))

        if not candidate_pool:
            print("  [提示] 无更多合法物理动作，搜索收敛。")
            break

        # 快速并行调谐与初筛
        print(f"  * 派生出 {len(candidate_pool)} 个分支，执行 SciPy 连续微调与 S 参数解算...")
        for c_idx, cand in enumerate(candidate_pool):
            cand.evaluate(evaluator, run_id=f"inp_s{step}_{c_idx}", step=step, do_tune=True)

        # 按物理潜能分排序 (越低越好)
        candidate_pool.sort(key=lambda x: x.merit)

        # 晋级保留最优 beam_width 个
        current_beam = candidate_pool[:beam_width]

        step_best = current_beam[0]
        step_res = step_best.result
        tl_c = step_best.graph.get_component_count()
        s11_b = getattr(step_res, 'mean_s11_band', 0.0)
        s21_b = getattr(step_res, 'mean_s21_band', 0.0)
        dur = time.time() - step_start

        print(f"  ★ Step {step} 优胜: [{step_best.origin_action}] | TL={tl_c} | S11={s11_b:.2f}dB | S21={s21_b:.2f}dB | 潜能分={step_best.merit:.2f} (耗时 {dur:.2f}s)")

        if step_best.merit < best_candidate.merit:
            best_candidate = copy.deepcopy(step_best)

        # 达标早停准则: 带内平均反射优于 -9.5 dB 且高频3.6GHz反射优于 -9.0 dB 且插损优于 -0.85 dB
        s11_36_check = -10.0
        if step_res.sp_result and getattr(step_res.sp_result, 'freqs_ghz', None):
            for f, db in zip(step_res.sp_result.freqs_ghz, step_res.sp_result.s11_db):
                if abs(f - 3.6) < 0.06:
                    s11_36_check = db
                    break
        if s11_b <= -9.5 and s11_36_check <= -9.0 and s21_b >= -0.85 and step >= 3:
            print(f"  [收敛] 输入网络带内反射与高频端已达极佳指标 (S11={s11_b:.2f}dB, S11@3.6G={s11_36_check:.2f}dB)，提前收敛！")
            break

    # 4. 最优网络成果落盘
    best_graph = best_candidate.graph
    best_res = best_candidate.result
    print("\n" + "=" * 80)
    print("  ★ 输入匹配网络定向自生长收敛完毕！")
    print(f"  元件规模: {best_graph.get_component_count()} 根微带 | 带内 S11: {best_res.mean_s11_band:.2f} dB | 带内 S21: {best_res.mean_s21_band:.2f} dB")
    print("=" * 80)

    # 导出标准网表
    net_path = os.path.join(out_dir, "best_input_network.net")
    with open(net_path, "w", encoding="utf-8") as f:
        f.write(ADSNetlistTranslator().generate_sparam_netlist(best_graph))
    print(f"  [落盘] 最优网表: {net_path}")

    # 保存评估结果 JSON
    summary = {
        "timestamp": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
        "tl_count": best_graph.get_component_count(),
        "mean_s11_band": best_res.mean_s11_band,
        "mean_s21_band": best_res.mean_s21_band,
        "s21_flatness": best_res.s21_flatness,
        "constraint_violation": best_res.constraint_violation,
        "merit": best_candidate.merit,
        "action_history": best_candidate.origin_action
    }
    json_path = os.path.join(out_dir, "input_network_summary.json")
    with open(json_path, "w", encoding="utf-8") as f:
        json.dump(summary, f, indent=2, ensure_ascii=False)
    print(f"  [落盘] 指标摘要: {json_path}")

    # 自动化出图
    try:
        from circuit_schematic_renderer import CircuitSchematicRenderer
        renderer = CircuitSchematicRenderer(dpi=300)
        img_path = os.path.join(out_dir, "best_input_2port_structure.png")
        renderer.render_from_file(net_path, img_path, generation_info=f"自生长最优输入二端口 (TL={best_graph.get_component_count()}, S11={best_res.mean_s11_band:.2f}dB)")
        print(f"  [出图] 300 DPI 结构原理图: {img_path}")
    except Exception as e:
        print(f"  [提示] 绘图跳过: {e}")


    return best_graph


if __name__ == "__main__":
    run_directed_input_growth()
