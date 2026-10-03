# -*- coding: utf-8 -*-
"""
run_input_evolution.py —— 物理失配定向输入网络自生长规划器 (Input Network Evolution)
遵循《算法纯粹自生长与拒斥人为干预铁律》与《工作留痕与文件系统纯洁性准则》:
1. 极简起点: 从最简 1 根单主干物理骨架起步，以带内失配画像驱动自发裂变与支路生长；
2. 自动覆盖不累积: 默认输出路径固定为 results/input_network/，绝不在磁盘产生冗余版本子目录；
3. 版本号与时间戳完整留痕: 自动自增版本号与精确时间戳，完整内嵌于网表、JSON 与结构图中。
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
TOOLS_DIR = os.path.join(CURRENT_DIR, "tools")
EM_DIR = os.path.join(CURRENT_DIR, "em_fullwave")
for _p in (CORE_DIR, TOOLS_DIR, EM_DIR):
    if _p not in sys.path:
        sys.path.insert(0, _p)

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
from version_manager import resolve_version_and_timestamp, inject_netlist_header, atomic_write_json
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
    refl_score = s11_mean + 1.2 * max(0.0, s11_max - (-10.0))

    # 2. 传输插损惩罚 (目标 S21 >= -0.8 dB)
    s21_mean = res.mean_s21_band
    trans_loss = abs(s21_mean)
    trans_hinge = 4.0 * max(0.0, -0.80 - s21_mean)

    # 3. 平坦度与稳定性约束
    flatness = res.s21_flatness
    cv = res.constraint_violation

    # 4. 3.6 GHz 高频端反射针对性补偿
    s11_36 = -10.0
    if res.sp_result and getattr(res.sp_result, 'freqs_ghz', None):
        for f, db in zip(res.sp_result.freqs_ghz, res.sp_result.s11_db):
            if abs(f - 3.6) < 0.06:
                s11_36 = db
                break
    high_edge_loss = 2.5 * max(0.0, s11_36 - (-10.0))

    # 5. 微带规模平滑约束
    size_penalty = 0.20 * max(0, tl_count - 5)

    merit = refl_score + 3.0 * trans_loss + trans_hinge + 2.0 * flatness + 5.0 * cv + high_edge_loss + size_penalty
    return merit


class InputCandidate:
    """输入拓扑候选个体"""
    def __init__(self, graph: CircuitGraph, origin_action: str = "Init"):
        self.graph = graph
        self.origin_action = origin_action
        self.result: Optional[InputNetworkResult] = None
        self.merit: float = 999.0

    def evaluate(self, evaluator: InputNetworkEvaluator, run_id: str, step: int, do_tune: bool = True):
        if do_tune:
            tune_individual_lamarckian(self.graph, evaluator.sp_simulator, run_id=f"tune_{run_id}", fast_mode=True)
        self.result = evaluator.evaluate(self.graph, run_id=run_id, generation=step, max_gen=10)
        tl_c = self.graph.get_component_count()
        self.merit = calc_input_merit(self.result, tl_count=tl_c)


def run_input_evolution(
    max_steps: int = 6,
    beam_width: int = 3,
    out_dir: Optional[str] = None,
    version: Optional[str] = None
) -> CircuitGraph:
    """
    物理失配定向输入网络生长主执行器 (自由生长模式)
    默认输出路径锁定为 results/input_network/，自动自增版本号与时间戳并原子化就地覆盖。
    """
    if out_dir is None:
        out_dir = os.path.join(CURRENT_DIR, "results", "02_input_network")
    os.makedirs(out_dir, exist_ok=True)
    chk_dir = os.path.join(out_dir, "checkpoints")
    os.makedirs(chk_dir, exist_ok=True)

    summary_file = os.path.join(out_dir, "input_summary.json")
    v_str, v_lbl, timestamp = resolve_version_and_timestamp(summary_file, explicit_version=version, default_start_version="v1")

    print("=" * 80)
    print("  My_Optimizer —— 物理失配定向输入网络自生长规划器 (Input Network Evolution)")
    print(f"  版本代号: {v_str} ({v_lbl})  |  执行时间: {timestamp}")
    print(f"  束搜索分支: {beam_width} | 最大生长步数: {max_steps} 步 | 纯物理驱动从零自生长")
    print("  设计模式: 极简单主干起步 + 束搜索物理规划 + Lamarckian 连续调谐 + 自动原子覆盖")
    print("=" * 80)

    gate_z, z_desc = load_gate_z_anchor()
    print(f"  * 芯片栅极复阻抗常驻锚点: Z_gate = {gate_z.real:.3f} + j{gate_z.imag:.3f} Ω ({z_desc})")

    evaluator = InputNetworkEvaluator(
        s11_gate_db=-12.0,
        s21_gate_db=-0.6,
        gate_z_ohm=gate_z,
        clean_temp=True
    )

    print("\n[Step 0] 构建最简输入物理骨架 (1 根主微带 + 栅偏置高阻线)...")
    root_graph = create_input_skeleton()
    root_candidate = InputCandidate(root_graph, origin_action="1-TL 极简输入骨架")
    root_candidate.evaluate(evaluator, run_id=f"inp_{v_str}_step0_root", step=0, do_tune=True)

    res0 = root_candidate.result
    tl0 = root_graph.get_component_count()
    s11_0 = getattr(res0, 'mean_s11_band', 0.0)
    s21_0 = getattr(res0, 'mean_s21_band', 0.0)
    print(f"  初始骨架基础性能: TL={tl0} | S11={s11_0:.2f} dB | S21={s21_0:.2f} dB | 潜能分={root_candidate.merit:.2f}")

    current_beam: List[InputCandidate] = [root_candidate]
    best_candidate: InputCandidate = copy.deepcopy(root_candidate)

    for step in range(1, max_steps + 1):
        step_start = time.time()
        print(f"\n>>> [Step {step}/{max_steps}] 束搜索拓扑派生 (父代束宽: {len(current_beam)})")
        candidate_pool: List[InputCandidate] = []

        for p_idx, parent in enumerate(current_beam):
            parent_graph = parent.graph
            p_res = parent.result

            profile, target_tl, worst_f = classify_mismatch_profile(
                p_res.sp_result,
                f_min=config.TARGET_BAND[0],
                f_max=config.TARGET_BAND[1],
                target_s11_db=-10.0,
                s21_drop_thresh_db=-0.80
            )

            # 动作 1: 主干微带裂变
            split_targets = [target_tl] if (target_tl and target_tl in parent_graph.components) else [
                cid for cid in parent_graph.components if cid.startswith("TL_Main")
            ]
            for target_cid in split_targets:
                if target_cid not in parent_graph.components:
                    continue
                for split_ratio in (0.35, 0.50, 0.65):
                    g_child = parent_graph.clone()
                    if op_split_main(g_child, target_cid, split_ratio=split_ratio):
                        if is_input_graph_geometrically_valid(g_child):
                            act_name = f"主干裂变[{target_cid}@{int(split_ratio*100)}%]"
                            candidate_pool.append(InputCandidate(g_child, origin_action=act_name))

            # 动作 2: 支路并联微带生长
            stub_target_nodes = [nid for nid in parent_graph.nodes if nid.startswith("N_Main") or nid == "N_Gate_Feed"]
            for s_node in stub_target_nodes:
                for stub_t in ("open", "shorted"):
                    for l_frac in (0.125, 0.25):
                        g_child = parent_graph.clone()
                        if op_grow_shunt(g_child, s_node, stub_type=stub_t, target_electrical_len=l_frac):
                            if is_input_graph_geometrically_valid(g_child):
                                act_name = f"支路生长[{stub_t}@{s_node},len={l_frac}]"
                                candidate_pool.append(InputCandidate(g_child, origin_action=act_name))

            # 动作 3: 冗余微带物理修剪
            g_child = parent_graph.clone()
            if op_physics_guided_prune(g_child):
                if is_input_graph_geometrically_valid(g_child):
                    candidate_pool.append(InputCandidate(g_child, origin_action="物理剪枝"))

        # 拓扑去重
        dedup_pool: List[InputCandidate] = []
        seen_sigs = set()
        for cand in candidate_pool:
            sig = cand.graph.get_topology_signature()
            if sig not in seen_sigs:
                seen_sigs.add(sig)
                dedup_pool.append(cand)
        candidate_pool = dedup_pool

        print(f"  * 派生 {len(candidate_pool)} 个有效新拓扑，并行快速评估中...")

        for c_idx, cand in enumerate(candidate_pool):
            cand.evaluate(evaluator, run_id=f"inp_{v_str}_s{step}_c{c_idx}", step=step, do_tune=True)

        candidate_pool = [c for c in candidate_pool if c.result and c.result.success]
        if not candidate_pool:
            print("  [提示] 本步无成功解算候选，保持前序最优。")
            break

        candidate_pool.sort(key=lambda c: c.merit)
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

        # 检查点覆盖落盘
        chk_payload = {
            "version": v_str,
            "step": step,
            "ts": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
            "best_merit": step_best.merit,
            "best_action": step_best.origin_action,
            "tl_count": tl_c,
            "mean_s11_band": s11_b,
            "mean_s21_band": s21_b
        }
        atomic_write_json(os.path.join(chk_dir, "input_progress.json"), chk_payload)

        # 达标早停准则
        s11_36_check = -10.0
        if step_res.sp_result and getattr(step_res.sp_result, 'freqs_ghz', None):
            for f, db in zip(step_res.sp_result.freqs_ghz, step_res.sp_result.s11_db):
                if abs(f - 3.6) < 0.06:
                    s11_36_check = db
                    break
        if s11_b <= -9.5 and s11_36_check <= -9.0 and s21_b >= -0.85 and step >= 3:
            print(f"  [收敛] 输入网络带内反射与高频端已达极佳指标 (S11={s11_b:.2f}dB, S11@3.6G={s11_36_check:.2f}dB)，提前收敛！")
            break

    # 成果落盘 (就地覆盖，内嵌版本号与时间戳)
    best_graph = best_candidate.graph
    best_res = best_candidate.result
    print("\n" + "=" * 80)
    print("  ★ 输入匹配网络定向自生长收敛完毕！")
    print(f"  元件规模: {best_graph.get_component_count()} 根微带 | 带内 S11: {best_res.mean_s11_band:.2f} dB | 带内 S21: {best_res.mean_s21_band:.2f} dB")
    print("=" * 80)

    raw_netlist = ADSNetlistTranslator().generate_sparam_netlist(best_graph)
    full_netlist = inject_netlist_header(
        raw_netlist,
        circuit_title="Optimal 2-Port Input Matching Network",
        version=v_str,
        version_lbl=v_lbl,
        timestamp=timestamp,
        extra_meta={
            "Mean S11 (dB)": f"{best_res.mean_s11_band:.2f}",
            "Mean S21 (dB)": f"{best_res.mean_s21_band:.2f}",
            "Gate Z Anchor": f"{gate_z.real:.2f}+j{gate_z.imag:.2f} Ohm"
        }
    )
    net_path = os.path.join(out_dir, "best_input_network.net")
    with open(net_path, "w", encoding="utf-8") as f:
        f.write(full_netlist)
    print(f"  [落盘] 最优网表 (就地覆盖): {net_path}")

    summary = {
        "timestamp": timestamp,
        "version": v_str,
        "version_label": v_lbl,
        "engine": "input_network_evolution",
        "tl_count": best_graph.get_component_count(),
        "mean_s11_band": round(best_res.mean_s11_band, 3),
        "mean_s21_band": round(best_res.mean_s21_band, 3),
        "s21_flatness": round(best_res.s21_flatness, 3),
        "constraint_violation": round(best_res.constraint_violation, 3),
        "merit": round(best_candidate.merit, 3),
        "action_history": best_candidate.origin_action
    }
    atomic_write_json(summary_file, summary)
    print(f"  [落盘] 指标摘要 (就地覆盖): {summary_file}")

    try:
        from circuit_schematic_renderer import CircuitSchematicRenderer
        renderer = CircuitSchematicRenderer(dpi=300)
        img_path = os.path.join(out_dir, "best_input_2port_structure.png")
        renderer.render_from_file(
            net_path,
            img_path,
            generation_info=f"{v_lbl} ({v_str}) 输入二端口最优个体 (TL={best_graph.get_component_count()}, S11={best_res.mean_s11_band:.2f}dB)"
        )
        print(f"  [出图] 300 DPI 结构原理图 (就地覆盖): {img_path}")
    except Exception as e:
        print(f"  [提示] 绘图跳过: {e}")

    return best_graph


if __name__ == "__main__":
    import argparse
    parser = argparse.ArgumentParser(description="物理失配定向输入网络自生长规划器")
    parser.add_argument("--version", default=None, help="显式指定版本号 (如 v2)，缺省自增")
    parser.add_argument("--out-dir", default=None, help="输出目录，缺省锁定为 results/input_network")
    parser.add_argument("--max-steps", type=int, default=6, help="最大生长步数")
    parser.add_argument("--beam-width", type=int, default=3, help="束搜索宽度")
    args = parser.parse_args()

    run_input_evolution(
        max_steps=args.max_steps,
        beam_width=args.beam_width,
        out_dir=args.out_dir,
        version=args.version
    )
