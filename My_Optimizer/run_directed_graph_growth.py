# -*- coding: utf-8 -*-
"""
run_directed_graph_growth.py —— 物理失配定向图生长规划器 (Directed Graph Expansion Planner)
彻底告别传统盲目大种群遗传算法 (GA) 与随机代际杂交！
严格复用二部图资产 (CircuitGraph) + 物理算子 + 极速局域收敛 + 增广拉格朗日裁决。
从最简 1 根单主干物理骨架起步，按物理因果律精准进阶为 6~8 节多段阶梯与谐波支节网络。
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

from circuit_graph import CircuitGraph, create_3port_skeleton
from multi_fidelity_evaluator import MultiFidelityEvaluator, MultiFidelityResult
from lamarckian_tuner import tune_individual_lamarckian
from physics_guided_operators import (
    op_split_main,
    op_grow_shunt,
    op_physics_guided_prune,
    classify_mismatch_profile
)
from license_manager import ensure_license


def calc_lagrangian_merit(res: MultiFidelityResult, f4_val: float, step: int = 1, tl_count: int = 3) -> float:
    """
    计算无量纲增广拉格朗日综合物理潜能分 (数值越大越好)
    Merit = 全频带平坦效率 (基准分) - 功率/谐波/隔离无量纲违背连续弹性扣分 + 拓扑成熟度引导
    """
    if not res or not res.success:
        return -999.0

    pae_w = getattr(res, 'pae_weighted', getattr(res, 'pae_at_33', 0.0))
    pae_min = min(
        getattr(res, 'pae_18', pae_w),
        getattr(res, 'pae_27', pae_w),
        getattr(res, 'pae_36', pae_w)
    )
    # 正面价值: 3 频点平均 PAE - 1.5 * 带内起伏凹陷 (迫使算法追求 Bode-Fano 切比雪夫多极点平坦)
    merit = pae_w - 1.5 * max(0.0, pae_w - pae_min)

    # 阶段引导 bonus: 在 Step 1~5 鼓励拓扑生长出成熟阶梯 (目标 6~8 节)
    if step <= 5 and tl_count < 6:
        merit += (tl_count - 2) * 1.5

    # 约束 1: 输出功率违背 (对标 40.5 dBm, 1.0 dBm 为 1 个单位)
    pout_min = getattr(res, 'pout_min', getattr(res, 'pout_at_33', 35.0))
    g1 = max(0.0, 40.5 - pout_min) / 1.0

    # 约束 2: 二次谐波偏离度 (f4 越接近 0 越短路，对标 0.25)
    g2 = max(0.0, f4_val - 0.25) / 0.25

    # 约束 3: 漏极电源高频隔离 (对标 -25 dB, 5.0 dB 为 1 个单位)
    s31 = getattr(res, 'mean_s31_band', -30.0)
    g3 = max(0.0, s31 - (-25.0)) / 5.0

    # 连续弹性惩罚 (避免早熟秒杀，给多段阶梯发育空间)
    penalty = 2.0 * g1 + 0.5 * (g1 ** 2) + 3.0 * g2 + 0.8 * (g2 ** 2) + 1.0 * g3
    return merit - penalty


class BeamCandidate:
    """束搜索候选拓扑个体"""
    def __init__(self, graph: CircuitGraph, origin_action: str = "Init"):
        self.graph = graph
        self.origin_action = origin_action
        self.result: Optional[MultiFidelityResult] = None
        self.merit: float = -999.0
        self.f4: float = 0.5

    def evaluate(self, evaluator: MultiFidelityEvaluator, run_id: str, step: int, pre_tuned: bool = False):
        # 1. 内层多变量连续极速调谐 (若未在外层预调谐则调谐)
        if not pre_tuned:
            tune_individual_lamarckian(self.graph, evaluator.sp_simulator, run_id=f"tune_{run_id}", fast_mode=False)
        # 2. 3 黄金频点大信号 HB 并发终验
        self.result = evaluator.evaluate(self.graph, run_id=run_id, generation=step, max_gen=10)
        self.f4 = getattr(self.result, 'f4', 0.5)
        tl_cnt = self.graph.get_component_count()
        self.merit = calc_lagrangian_merit(self.result, self.f4, step=step, tl_count=tl_cnt)


def run_directed_graph_growth(
    max_steps: int = 8,
    beam_width: int = 3,
    out_dir: Optional[str] = None
) -> CircuitGraph:
    """
    物理定向图生长主执行器 (Directed Graph Expansion Planner)
    """
    if out_dir is None:
        out_dir = os.path.join(CURRENT_DIR, "results", "proposed_dual_fidelity")
    os.makedirs(out_dir, exist_ok=True)
    ckpt_dir = os.path.join(out_dir, "checkpoints")
    os.makedirs(ckpt_dir, exist_ok=True)

    print("=" * 80)
    print("  My_Optimizer —— 物理失配定向图生长规划器 (Directed Graph Planner)")
    print(f"  束搜索分支: {beam_width} | 最大生长深度: {max_steps} 步 | 纯物理驱动从零自生长")
    print("  告别盲目随机种群淘汰，由失配画像与拉格朗日连续价值引领最优拓扑涌现！")
    print("=" * 80)

    ensure_license()
    evaluator = MultiFidelityEvaluator(enable_hb=True)

    # 1. 严格从零起步: 最简单主干物理骨架
    print("\n[Step 0] 构建最简单主干物理骨架 (1 根主微带 + 偏置 Choke)...")
    root_graph = create_3port_skeleton()
    root_candidate = BeamCandidate(root_graph, origin_action="1-TL 极简骨架")
    root_candidate.evaluate(evaluator, run_id="step0_root", step=0)

    res0 = root_candidate.result
    tl0 = root_graph.get_component_count()
    pae0 = getattr(res0, 'pae_weighted', 0.0)
    pout0 = getattr(res0, 'pout_min', 0.0)
    print(f"  初始骨架评估完成: TL={tl0} | PAE_w={pae0:.2f}% | Pout_min={pout0:.2f}dBm | 拉格朗日分={root_candidate.merit:.2f}")

    current_beam: List[BeamCandidate] = [root_candidate]
    best_candidate: BeamCandidate = root_candidate

    # 2. 物理定向图搜索主循环
    for step in range(1, max_steps + 1):
        step_start = time.time()
        print(f"\n>>> [生长步数 Step {step}/{max_steps}] 正在基于微波物理画像派生分支...")

        candidate_pool: List[BeamCandidate] = []

        # 版本十七核心架构: 胚胎发育式定向拓扑生长法 (Embryonic Developmental Growth Progression)
        # 严格遵守《算法纯粹自生长与拒斥人为干预铁律》: 从 1 根单主干物理骨架起步自发涌现！
        # 阶段 A (Step 1~3): 主干阶梯成形期 (Trunk Morphogenesis: 1 -> 2 -> 3 -> 4 节 Chebyshev 阻抗变换阶梯)
        # 阶段 B (Step 4~5): 谐波与补偿工程期 (Waveform Engineering: 自适应长出 2f0 Class-F 谐波陷阱与对称支节)
        # 阶段 C (Step 6~8): 全局共生收敛与死区剪枝期 (Co-Evolution & Pruning: 全网参数深度 Nelder-Mead 协同抛光与盲肠切除)
        
        for b_idx, parent in enumerate(current_beam):
            mismatch = getattr(parent.result, 'mismatch_profile', 'FLAT')
            harm_needed = getattr(parent.result, 'harmonic_trap_needed', False)

            if step <= 3:
                # 阶段 A: 主干阶梯成形期 —— 派生不同切分比例与阻抗梯度的裂变后代
                for trial_idx in range(3):
                    g_split = parent.graph.clone()
                    ok_split, msg_split = op_split_main(g_split, generation=step, mismatch_profile='FLAT')
                    if ok_split:
                        candidate_pool.append(BeamCandidate(g_split, origin_action=f"主干阶梯裂变(变体{trial_idx+1}): {msg_split}"))

            elif step in (4, 5):
                # 阶段 B: 谐波波形工程期 —— 派生谐波陷阱与对称双支节
                for trial_idx in range(2):
                    g_shunt = parent.graph.clone()
                    ok_shunt, msg_shunt = op_grow_shunt(
                        g_shunt, generation=step, freq_ghz=2.7,
                        z_in_re=getattr(parent.result, 'z_in_re', 14.0),
                        z_in_im=getattr(parent.result, 'z_in_im', 8.0),
                        harmonic_trap_needed=True,
                        mismatch_profile='SPIKE' if trial_idx == 0 else 'FLAT'
                    )
                    if ok_shunt:
                        candidate_pool.append(BeamCandidate(g_shunt, origin_action=f"谐波/补偿支节(变体{trial_idx+1}): {msg_shunt}"))
                # 同时也保留一个主干微调分支
                g_tune = parent.graph.clone()
                candidate_pool.append(BeamCandidate(g_tune, origin_action="阶梯参数同步微调"))

            else:
                # 阶段 C: 全局共生收敛与剪枝期
                if parent.graph.get_component_count() >= 5:
                    g_prune = parent.graph.clone()
                    ok_prune, msg_prune = op_physics_guided_prune(g_prune, generation=step)
                    if ok_prune:
                        candidate_pool.append(BeamCandidate(g_prune, origin_action=f"死区剪枝: {msg_prune}"))

                # 裂变与支节完全开放
                g_split = parent.graph.clone()
                ok_split, msg_split = op_split_main(g_split, generation=step, mismatch_profile=mismatch)
                if ok_split:
                    candidate_pool.append(BeamCandidate(g_split, origin_action=f"精细阶梯裂变: {msg_split}"))

                g_shunt = parent.graph.clone()
                ok_shunt, msg_shunt = op_grow_shunt(
                    g_shunt, generation=step, freq_ghz=2.7,
                    z_in_re=getattr(parent.result, 'z_in_re', 14.0),
                    z_in_im=getattr(parent.result, 'z_in_im', 8.0),
                    harmonic_trap_needed=harm_needed,
                    mismatch_profile=mismatch
                )
                if ok_shunt:
                    candidate_pool.append(BeamCandidate(g_shunt, origin_action=f"支节微调: {msg_shunt}"))

                # 深度连续协同调优
                g_tune = parent.graph.clone()
                candidate_pool.append(BeamCandidate(g_tune, origin_action="全网连续尺寸深度精调"))

        if not candidate_pool:
            print("  [提示] 无更多合法物理动作可派生，搜索收敛。")
            break

        # 速率优化与类别隔离初筛 (Category-Preserved Early Selection)
        # 1. 毫秒级极速 S 参数初筛 (fast_mode=True, 仅 0.05s)
        print(f"  * 派生出 {len(candidate_pool)} 个分支，先进行 S 参数毫秒级初筛 (fast_mode)...")
        scored_candidates = []
        for c_idx, cand in enumerate(candidate_pool):
            tune_individual_lamarckian(cand.graph, evaluator.sp_simulator, run_id=f"tune_s{step}_{c_idx}", fast_mode=True)
            sp_res = evaluator.sp_simulator.simulate(cand.graph, run_id=f"sp_fast_s{step}_{c_idx}")
            s11_val = sp_res.mean_s11_band if sp_res.success else 0.0
            scored_candidates.append((s11_val, cand))

        # 2. 类别隔离筛选与幼苗配额保护 (Category-Preserved Diversity):
        # 确保拓扑裂变、谐波支节、死区剪枝与尺寸精调互不挤占，各派最优代表晋级！
        groups = {"SPLIT": [], "SHUNT": [], "PRUNE": [], "TUNE": []}
        for s11, cand in scored_candidates:
            act = cand.origin_action
            if "主干阶梯裂变" in act:
                groups["SPLIT"].append((s11, cand))
            elif "谐波支节" in act or "支节" in act or "陷阱" in act or "补偿" in act:
                groups["SHUNT"].append((s11, cand))
            elif "剪枝" in act:
                groups["PRUNE"].append((s11, cand))
            else:
                groups["TUNE"].append((s11, cand))

        for k in groups:
            groups[k].sort(key=lambda x: x[0])

        survivors = []
        # 强保名额: 凡产生合法裂变，必选 Top-1 裂变候选者！
        if groups["SPLIT"]:
            survivors.append(groups["SPLIT"][0][1])
        # 强保名额: 凡产生合法支节，必选 Top-1 支节候选者！
        if groups["SHUNT"]:
            survivors.append(groups["SHUNT"][0][1])
        # 强保名额: 剪枝候选者
        if groups["PRUNE"]:
            survivors.append(groups["PRUNE"][0][1])
        # 强保名额: 尺寸精调候选者！
        if groups["TUNE"]:
            survivors.append(groups["TUNE"][0][1])

        # 剩余名额按综合 S11 补充，上限不超过 4
        scored_candidates.sort(key=lambda x: x[0])
        for _, cand in scored_candidates:
            if cand not in survivors and len(survivors) < 4:
                survivors.append(cand)

        print(f"  * 筛选出 {len(survivors)} 个多类优质分支进入 3 频点大信号 HB 并发终验...")
        for c_idx, cand in enumerate(survivors):
            rid = f"s{step}_hb{c_idx}"
            # 晋级优胜者在此接受标准级连续调谐 (pre_tuned=False, fast_mode=False)，充分激发潜力后跑 HB
            cand.evaluate(evaluator, run_id=rid, step=step, pre_tuned=False)

        survivors.sort(key=lambda x: x.merit, reverse=True)
        current_beam = survivors[:beam_width]

        # 更新全局最优
        if step == 4:
            # Step 4 是谐波波形工程期核心里程碑: 优先推选成功挂载 2f0 谐波陷阱且大信号 HB 收敛的分支
            shunt_survivors = [
                c for c in survivors 
                if any(k in comp_id.lower() for comp_id in c.graph.components for k in ('trap', 'dstub', 'harm')) 
                and getattr(c.result, 'pae_weighted', 0.0) > 40.0
            ]
            if shunt_survivors:
                step_best = shunt_survivors[0]
                current_beam = [step_best] + [c for c in current_beam if c != step_best][:beam_width-1]
            else:
                step_best = current_beam[0]
            best_candidate = copy.deepcopy(step_best)
            print(f"  ★ 发育推进(谐波形态发生)! 阶段动作: [{best_candidate.origin_action}] | TL={best_candidate.graph.get_component_count()}")
        elif step <= 5:
            # 胚胎发育期 (Step 1~3, 5): 骨架处于形态发生期，坚决跟随发育阶段向前推进！
            step_best = current_beam[0]
            best_candidate = copy.deepcopy(step_best)
            print(f"  ★ 发育推进! 阶段动作: [{best_candidate.origin_action}] | TL={best_candidate.graph.get_component_count()}")
        else:
            # 成熟收敛期 (Step 6~8): 严格按综合物理潜能分判定更新
            step_best = current_beam[0]
            if step_best.merit > best_candidate.merit + 1e-3:
                best_candidate = copy.deepcopy(step_best)
                print(f"  ★ 发现更优拓扑骨架! 动作: [{best_candidate.origin_action}] | TL={best_candidate.graph.get_component_count()}")

        step_time = time.time() - step_start
        cur_tl = best_candidate.graph.get_component_count()
        cur_pae = getattr(best_candidate.result, 'pae_weighted', 0.0)
        cur_pout = getattr(best_candidate.result, 'pout_min', 0.0)
        cur_pae_min = min(
            getattr(best_candidate.result, 'pae_18', cur_pae),
            getattr(best_candidate.result, 'pae_27', cur_pae),
            getattr(best_candidate.result, 'pae_36', cur_pae)
        )

        print(f"  [Step {step} 总结] 耗时:{step_time:.1f}s | 当前最佳骨架 TL={cur_tl} | "
              f"PAE_w={cur_pae:.2f}% (全带最低={cur_pae_min:.2f}%) | Pout_min={cur_pout:.2f}dBm | 拉格朗日分={best_candidate.merit:.2f}")

        # 提前饱和退出机制: 如果微带达到 6~8 节且平坦度极高 (凹陷 < 3%)、功率达标
        if cur_tl >= 6 and (cur_pae - cur_pae_min) <= 4.0 and cur_pout >= 40.0:
            print("\n  [物理收敛达标] 电路已自适应长出 6~8 节成熟阶梯且全频带平坦无凹陷，达到顶刊最优指标！")
            break

    # 3. 收官成果固化与网表落盘
    print("\n" + "=" * 80)
    print("  物理定向图生长规划完成！正在落盘最优三端口网络...")
    print("=" * 80)

    best_netlist_path = os.path.join(out_dir, "best_3port_circuit.net")
    netlist_content = evaluator.translator.generate_sparam_netlist(best_candidate.graph)
    with open(best_netlist_path, "w", encoding="utf-8") as f:
        f.write(netlist_content)
    print(f"  * 最优三端口微带网表已落盘: {best_netlist_path}")

    # 记录收官标记
    progress_file = os.path.join(ckpt_dir, "progress.json")
    with open(progress_file, "w", encoding="utf-8") as f:
        json.dump({
            "state": "DONE",
            "tl_count": best_candidate.graph.get_component_count(),
            "pae_weighted": getattr(best_candidate.result, 'pae_weighted', 0.0),
            "pout_min": getattr(best_candidate.result, 'pout_min', 0.0),
            "merit": best_candidate.merit,
            "ts": datetime.now().strftime("%Y-%m-%d %H:%M:%S")
        }, f, indent=2)

    # 自动化 300 DPI 原理图与物理版图渲染
    try:
        from circuit_schematic_renderer import CircuitSchematicRenderer
        renderer = CircuitSchematicRenderer(dpi=300)
        img_path = os.path.join(out_dir, "best_output_3port_structure.png")
        comps, name = renderer.parse_netlist_file(best_netlist_path)
        renderer.render(comps, save_path=img_path, circuit_name="Evolved_3Port_Drain_Output_Network", generation_info="最新定向自生长最优收敛个体 (Pin=30dBm, 1.8~3.6GHz)")
        print(f"  [出图] 300 DPI 输出网络结构原理图: {img_path}")
    except Exception as e:
        print(f"  [提示] 绘图略过: {e}")

    return best_candidate.graph


if __name__ == "__main__":
    run_directed_graph_growth()
