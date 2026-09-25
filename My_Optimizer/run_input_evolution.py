# -*- coding: utf-8 -*-
"""
Run Input Matching Network Evolution (输入匹配网络演化主控, 版本十一 #8-B)

约束: 输出三端口网络主演化定稿后, 冻结输出, 演化真实输入二端口网络 (源–栅 + 栅偏置 λ/4 支路)。
评估: 纯 S 参数目标 (speed 快) —— 源反射 S11 / 源→栅传输 S21 / 驱动摆幅一致性 / 栅极谐波终端。

复用现有基础设施:
  - CircuitGraph + create_input_skeleton (输入骨架)
  - InputNetworkEvaluator (输入 S 参数评估器)
  - NSGA2Selector (多目标选择)
  - mutate_graph_physics_guided (物理导向生长/剪枝, 二端口通用)
  - tune_individual_lamarckian (拉马克局域精调)
  - 断点续训基础设施 (resume_state.pkl + STOP_REQUEST + --resume)

目标函数 (纯 S 参数, 真实物理):
  f1 = -max|S11|_band  (源反射抑制, minimize)
  f2 = -mean|S21|_band (源→栅传输损失, minimize)
  f3 = -min|S21|_band  (驱动摆幅一致性, minimize)
  CV: 源反射门禁 / S21 插损门禁 / 带内稳定性 + 谐波终端软约束
"""

import os
import sys
import copy
import json
import time
import random
import pickle
import argparse
from datetime import datetime
from typing import List, Optional

CURRENT_DIR = os.path.dirname(os.path.abspath(__file__))
CORE_DIR = os.path.join(CURRENT_DIR, "core")
if CORE_DIR not in sys.path:
    sys.path.insert(0, CORE_DIR)

from circuit_graph import CircuitGraph, create_input_skeleton, create_random_input_seed
from input_network_evaluator import InputNetworkEvaluator, InputNetworkResult
from physics_guided_operators import mutate_graph_physics_guided
from nsga2_selector import NSGA2Selector
from lamarckian_tuner import tune_individual_lamarckian
from ads_translator import ADSNetlistTranslator
from ads_hb_simulator import ADSHBSimulator, HBSimulationResult
from extract_gate_input_z import load_gate_z_anchor
from plotter import clean_results_directory
import config

if sys.stdout:
    try:
        sys.stdout.reconfigure(encoding='utf-8', errors='replace', line_buffering=True)
    except Exception:
        pass


class InputIndividual:
    """输入匹配网络演化个体 (S 参数多目标 + 真实双网 PAE 高保真择优)"""
    def __init__(self, graph: CircuitGraph):
        self.graph = graph
        self.result: Optional[InputNetworkResult] = None
        self.fitness: float = 999.0
        self.f1: float = 0.0
        self.f2: float = 0.0
        self.f3: float = 0.0
        self.constraint_violation: float = 0.0
        self.mismatch_profile: str = 'FLAT'
        self.pareto_rank: int = 999
        self.crowding_distance: float = 0.0
        self.domination_count: int = 0
        self.dominated_solutions: List = []
        # 真实双网三频点大信号 PAE (高保真择优依据, 仅前沿精英被评估)
        self.real_avg_pae: float = 0.0
        self.real_min_pae: float = 0.0
        self.real_pae_evaluated: bool = False

    def evaluate(self, evaluator: InputNetworkEvaluator, run_id: str, generation: int = 1, max_gen: int = 20) -> float:
        self.result = evaluator.evaluate(self.graph, run_id=run_id, generation=generation, max_gen=max_gen)
        if self.result.success:
            self.fitness = self.result.fitness
            self.f1 = self.result.f1
            self.f2 = self.result.f2
            self.f3 = self.result.f3
            self.constraint_violation = self.result.constraint_violation
            self.mismatch_profile = self.result.mismatch_profile
        else:
            self.fitness = 999.0
            self.f1 = 50.0
            self.f2 = 30.0
            self.f3 = 30.0
            self.constraint_violation = 500.0
        return self.fitness


# --- 断点续训 (版本十一 #20 复用基础设施) ---
STOP_REQUEST_FILE = "STOP_REQUEST"
RESUME_PKL = "input_resume_state.pkl"
_RUN_STATE = {}


def _load_resume_state(results_dir: str):
    pkl_path = os.path.join(results_dir, "checkpoints", RESUME_PKL)
    if not os.path.exists(pkl_path):
        return None, None, None
    try:
        with open(pkl_path, "rb") as f:
            payload = pickle.load(f)
        return payload.get("population"), payload.get("best_ind"), int(payload.get("gen", 0))
    except Exception:
        return None, None, None


def _save_resume_state(results_dir: str, population, best_ind, gen):
    try:
        ckpt = os.path.join(results_dir, "checkpoints")
        payload = {"gen": gen, "population": population, "best_ind": best_ind,
                   "seed": random.getstate(),
                   "ts": datetime.now().strftime("%Y-%m-%d %H:%M:%S")}
        tmp = os.path.join(ckpt, RESUME_PKL + ".tmp")
        final = os.path.join(ckpt, RESUME_PKL)
        with open(tmp, "wb") as f:
            pickle.dump(payload, f, protocol=pickle.HIGHEST_PROTOCOL)
        os.replace(tmp, final)
    except Exception as e:
        print(f"  [警告] 输入断点快照保存失败(演化继续): {e}", flush=True)


def _stop_requested(results_dir: str) -> bool:
    return os.path.exists(os.path.join(results_dir, "checkpoints", STOP_REQUEST_FILE))


def _tl_details(graph):
    return [{"id": c_id, "W": round(c.params.get('W', 0.0), 3),
             "L": round(c.params.get('L', 0.0), 3)}
            for c_id, c in graph.components.items()
            if getattr(c, 'comp_type', None) == 'TL']


# --- 真实双网三频点大信号 PAE 高保真择优 (版本十一 #8-B 增强, MVP 实证驱动) ---
OUTPUT_NET_FROZEN = os.path.join(CURRENT_DIR, "results", "proposed_dual_fidelity", "best_3port_circuit.net")
_REAL_HB_SIM = None


def _get_real_hb_sim() -> Optional[ADSHBSimulator]:
    """惰性构建真实双网 HB 仿真器 (仅前沿精英择优时触发, 不占演化主路径)"""
    global _REAL_HB_SIM
    if _REAL_HB_SIM is None:
        from license_manager import ensure_license
        ensure_license()
        from ads_hb_simulator import ADSHBSimulator
        _REAL_HB_SIM = ADSHBSimulator(
            rf_freq_ghz=2.7, vds=28.0, vgs=-2.7,
            pin_start=30.0, pin_stop=30.0, pin_step=1.0, hb_order=5, clean_temp=True)
    return _REAL_HB_SIM


def _graph_to_input_net(graph, path) -> str:
    """将输入 CircuitGraph 落成双网合体可读的二端口 net 探针"""
    net = ADSNetlistTranslator().generate_sparam_netlist(graph)
    with open(path, "w", encoding="utf-8") as f:
        f.write(net)
    return path


def eval_real_dual_pae(ind: InputIndividual, run_id: str) -> None:
    """对单个输入个体做真实双网 5 黄金频点大信号 HB, 写回 ind.real_avg_pae/min_pae。
    【版本十四 #32/34 升级】: 采用单网表 5 频点并发求解器 (Pin=30.0 dBm)"""
    if ind.real_pae_evaluated or not os.path.exists(OUTPUT_NET_FROZEN):
        return
    try:
        sim = _get_real_hb_sim()
        tmp = os.path.join(CURRENT_DIR, "results", "input_network", "checkpoints", f"_mvp_probe_{run_id}.net")
        _graph_to_input_net(ind.graph, tmp)
        rid = f"realhb_{run_id}".replace(".", "_")
        net = sim.build_multi_freq_dual_network_hb_netlist(tmp, OUTPUT_NET_FROZEN, run_id=rid, pin_dbm=30.0)
        res_by_freq = sim.simulate_multi_freq_netlist(net, run_id=rid, pin_dbm=30.0)
        
        pae_list = []
        for f in [1.8, 2.25, 2.7, 3.15, 3.6]:
            if f in res_by_freq and res_by_freq[f].success:
                pae_list.append(float(getattr(res_by_freq[f], 'pae_at_33', 0.0)))
        
        if len(pae_list) >= 4:
            ind.real_avg_pae = sum(pae_list) / len(pae_list)
            ind.real_min_pae = min(pae_list)
        elif pae_list:
            ind.real_avg_pae = sum(pae_list) / len(pae_list)
            ind.real_min_pae = 0.0
        else:
            ind.real_avg_pae = 0.0
            ind.real_min_pae = 0.0
        ind.real_pae_evaluated = True
    except Exception as e:
        print(f"  [真实HB择优告警] run_id={run_id}: {e}", flush=True)
        ind.real_pae_evaluated = True


def _select_best_with_real_pae(front0_list, population, k_hb) -> InputIndividual:
    """真实双网 PAE 择优 (版本十一 #迭代02): 段数分箱取代表 + 全局 top-K 联合采样, 打破精英锁死。
    使不同段数/结构多样性的个体也能被真实大信号评估, 真实 PAE 竞争力可进入最优候选池。"""
    feas = [ind for ind in front0_list if ind.constraint_violation <= NSGA2Selector.EPSILON_DEFAULT]
    if not feas:
        population.sort(key=lambda x: (x.constraint_violation, x.fitness))
        return copy.deepcopy(population[0])

    # 候选池 = 各 tl_count 分箱内 S参数最优代表 (保证结构多样性被真实评估) + 全局 S参数 top-K
    bins = {}
    for ind in feas:
        bins.setdefault(ind.graph.get_component_count(), []).append(ind)
    seen = set()
    candidates = []
    for grp in bins.values():
        grp.sort(key=lambda x: x.f1)
        cand = grp[0]
        if id(cand) not in seen:
            seen.add(id(cand)); candidates.append(cand)
    sample_n = max(k_hb, len(bins))
    for ind in sorted(feas, key=lambda x: x.f1)[:sample_n]:
        if id(ind) not in seen:
            seen.add(id(ind)); candidates.append(ind)
    candidates = candidates[:max(k_hb * 2, sample_n)]   # 防御性封顶真实 HB 总量

    for idx, ind in enumerate(candidates):
        if not ind.real_pae_evaluated:
            eval_real_dual_pae(ind, run_id=f"elite_{idx}")

    def _rank(i):
        if i.real_pae_evaluated and i.real_avg_pae > 0:
            return (-i.real_avg_pae, i.f1)
        return (1e9, i.f1)
    return copy.deepcopy(min(feas, key=_rank))


# --- 迭代02: 停滞检测 / 多样性注入 / 真实PAE冠军回灌 (打破精英锁死) ---
def _check_stall(population, best_ind) -> bool:
    """更新停滞计数; 返回 True 表示应注入多样性。
    判据: ①种群段数多样性坍缩(≤1桶且停滞≥2代) 或 ②真实PAE连续多代未改善。"""
    rs = _RUN_STATE
    rs.setdefault("best_real_pae", 0.0)
    rs.setdefault("stall_gens", 0)
    best_real = best_ind.real_avg_pae if (best_ind.real_pae_evaluated and best_ind.real_avg_pae > 0) else 0.0
    if best_real > rs["best_real_pae"] + 1e-9:
        rs["best_real_pae"] = best_real
        rs["stall_gens"] = 0
    else:
        rs["stall_gens"] += 1
    tl_counts = [ind.graph.get_component_count() for ind in population]
    n_bins = len(set(tl_counts))
    low_diversity = (n_bins <= 1 and rs["stall_gens"] >= 2)
    no_real_gain = rs["stall_gens"] >= getattr(config, 'INPUT_STALL_REAL_GENS', 6)
    return bool(low_diversity or no_real_gain)


def _inject_diversity(population, gen, n_generations, evaluator) -> int:
    """注入 3-7 段随机阶梯骨架(拉马克+评估), 替换最差 INPUT_INJECT_FRAC 比例, 强制重新探索结构空间。"""
    rs = _RUN_STATE
    last_inj = rs.get("last_inject_gen", -999)
    if gen - last_inj < getattr(config, 'INPUT_INJECT_GAP', 4):
        return 0
    rs["last_inject_gen"] = gen
    rs["stall_gens"] = 0
    min_sec = getattr(config, 'INPUT_MIN_SECTIONS', 3)
    max_sec = getattr(config, 'INPUT_MAX_SECTIONS', 7)
    frac = getattr(config, 'INPUT_INJECT_FRAC', 0.35)
    n_rep = max(1, int(len(population) * frac))
    worst_idx = sorted(range(len(population)),
                       key=lambda i: (population[i].constraint_violation, population[i].fitness))[:n_rep]
    for i in worst_idx:
        g = create_random_input_seed(tl_sections=random.randint(min_sec, max_sec))
        tune_individual_lamarckian(g, evaluator.sp_simulator, run_id=f"in_inject_{gen}_{i}", fast_mode=True)
        new_ind = InputIndividual(graph=g)
        new_ind.evaluate(evaluator, run_id=f"in_inject_{gen}_{i}")
        population[i] = new_ind
    return len(worst_idx)


def _promote_champion(population, champion) -> int:
    """真实PAE冠军 deepcopy 回注种群、挤掉最差个体 -> 让真实大信号性能直接作用于演化压力(非仅归档)。"""
    if not getattr(config, 'INPUT_CHAMPION_BACKFILL', True):
        return 0
    idx_worst = max(range(len(population)),
                    key=lambda i: (population[i].constraint_violation, population[i].fitness))
    population[idx_worst] = copy.deepcopy(champion)
    return 1


def _write_snapshot(results_dir, best_ind, gen, saved_state):
    try:
        res = best_ind.result
        snap = {
            "gen": gen,
            "ts": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
            "f1_s11_suppress": round(best_ind.f1, 4),
            "f2_s21_loss": round(best_ind.f2, 4),
            "f3_drive_min": round(best_ind.f3, 4),
            "fitness": round(best_ind.fitness, 4),
            "mismatch_profile": best_ind.mismatch_profile,
            "mean_s11_band_db": round(res.mean_s11_band, 3),
            "mean_s21_band_db": round(res.mean_s21_band, 3),
            "s21_flatness_db": round(res.s21_flatness, 3),
            "constraint_violation": round(best_ind.constraint_violation, 4),
            "real_avg_pae": round(best_ind.real_avg_pae, 3),
            "real_min_pae": round(best_ind.real_min_pae, 3),
            "tl_count": best_ind.graph.get_component_count(),
            "microstrips": _tl_details(best_ind.graph),
        }
        with open(os.path.join(results_dir, "checkpoints", f"in_gen_{gen:02d}_best.json"), "w",
                  encoding="utf-8") as f:
            json.dump(snap, f, ensure_ascii=False, indent=1)
        with open(os.path.join(results_dir, "checkpoints", "in_current_best.json"), "w",
                  encoding="utf-8") as f:
            json.dump(snap, f, ensure_ascii=False, indent=1)
        state = "DONE" if saved_state == "done" else "RUNNING"
        with open(os.path.join(results_dir, "checkpoints", "in_progress.json"), "w",
                  encoding="utf-8") as f:
            json.dump({"current_gen": gen, "state": state, "ts": snap["ts"]}, f, ensure_ascii=False)
    except Exception as e:
        print(f"  [checkpoint 告警] 输入快照落盘失败: {e}", flush=True)


def run_input_evolution(
    pop_size: int = getattr(config, 'INPUT_POP_SIZE', 12),
    n_generations: int = getattr(config, 'INPUT_N_GENERATIONS', 15),
    elite_count: int = getattr(config, 'ELITE_COUNT', 3),
    mutation_rate: float = getattr(config, 'MUTATION_RATE', 0.85),
    resume: bool = False,
):
    print("=" * 80)
    print("  输入匹配网络演化引擎 (版本十一 #8-B) —— 源–栅二端口 + 栅偏置 λ/4 支路联合演化")
    print(f"  种群规模: {pop_size} | 演化代数: {n_generations} | 续训: {resume}")
    print("  评估: 纯 S 参数目标 (源反射 S11 / 源→栅传输 S21 / 驱动摆幅一致性 / 栅极谐波终端)")
    print("=" * 80)

    results_dir = os.path.join(CURRENT_DIR, "results", "input_network")
    os.makedirs(os.path.join(results_dir, "checkpoints"), exist_ok=True)

    # 阶段二负载锚 (版本十一 #8-B 阶段二增强): 栅口参考阻抗优先取"真实输出网络+管芯偏置"
    # 下提取的 Z_gate (若有 gate_input_z.json), 否则回退 config 固有默认, 并如实标注来源。
    gate_z_anchor, gate_z_desc = load_gate_z_anchor()
    default_gate_z = getattr(config, 'INPUT_GATE_Z_OHM', 200.0)
    gate_z_used = gate_z_anchor if gate_z_anchor is not None else default_gate_z
    print(f"  [阶段二负载锚] P2 栅口参考阻抗 Z_gate = {gate_z_used} Ω | 来源: {gate_z_desc}")

    evaluator = InputNetworkEvaluator(
        s11_gate_db=getattr(config, 'INPUT_S11_GATE_DB', -10.0),
        s21_gate_db=getattr(config, 'INPUT_S21_GATE_DB', -1.5),
        gate_z_ohm=gate_z_used,
        clean_temp=True
    )

    # 断点续训
    resume_pop, resume_best, resume_gen = _load_resume_state(results_dir)
    use_resume = (resume and resume_pop is not None and resume_best is not None and resume_gen > 0)
    if use_resume:
        population = resume_pop
        best_ind = resume_best
        start_gen = resume_gen + 1
        print(f"  [续训] 从第 {resume_gen} 代恢复输入种群(规模 {len(population)})，继续至 {n_generations} 代。")
    else:
        # 全新输入演化: 先归档清理旧结果目录
        clean_results_directory(results_dir)
        os.makedirs(os.path.join(results_dir, "checkpoints"), exist_ok=True)
        population: List[InputIndividual] = []
        for i in range(pop_size):
            g = create_input_skeleton()
            if i > 0:
                n_init = random.randint(1, 3)
                for _ in range(n_init):
                    g, _ = mutate_graph_physics_guided(
                        g, generation=1, max_generations=n_generations,
                        z_in_re=50.0, z_in_im=0.0, harmonic_trap_needed=False)
            tune_individual_lamarckian(g, evaluator.sp_simulator, run_id=f"in_init_tune_{i}", fast_mode=True)
            population.append(InputIndividual(graph=g))
            population[-1].evaluate(evaluator, run_id=f"in_init_{i}", generation=0, max_gen=n_generations)

        eff_eps = NSGA2Selector.get_adaptive_epsilon(population)
        fronts = NSGA2Selector.fast_non_dominated_sort(population, epsilon=eff_eps)
        for front in fronts:
            NSGA2Selector.calculate_crowding_distance(front)
        k_hb = getattr(config, 'INPUT_HB_ELITE_K', 3)
        best_ind = _select_best_with_real_pae(fronts[0], population, k_hb)
        _tag = (f" 真实双网PAE={best_ind.real_avg_pae:.2f}% [min {best_ind.real_min_pae:.2f}%]"
                if best_ind.real_pae_evaluated and best_ind.real_avg_pae > 0 else " 真实双网PAE=未评估")
        print(f"  初始化完成! Front0={len(fronts[0])} | 最优 S11={best_ind.result.mean_s11_band:.2f}dB "
              f"S21={best_ind.result.mean_s21_band:.2f}dB | TL数={best_ind.graph.get_component_count()} | "
              f"CV={best_ind.constraint_violation:.3f}{_tag}")
        _write_snapshot(results_dir, best_ind, 0, "running")
        start_gen = 1

    start_total = time.time()
    for gen in range(start_gen, n_generations + 1):
        if _stop_requested(results_dir):
            print(f"  [Gen {gen:02d}] 检测到 STOP_REQUEST, 保存断点后优雅退出。")
            _save_resume_state(results_dir, population, best_ind, gen - 1)
            return best_ind

        gen_start = time.time()
        offspring: List[InputIndividual] = []
        while len(offspring) < pop_size:
            parent = NSGA2Selector.crowded_tournament_selection(population, k=2)
            g_child = copy.deepcopy(parent.graph)
            op_msg = "保持原样"
            if random.random() < mutation_rate:
                g_child, op_msg = mutate_graph_physics_guided(
                    g_child, generation=gen, max_generations=n_generations,
                    z_in_re=50.0, z_in_im=0.0,
                    harmonic_trap_needed=False,
                    mismatch_profile=parent.mismatch_profile)
            if op_msg != "保持原样":
                tune_individual_lamarckian(g_child, evaluator.sp_simulator, run_id=f"in_g{gen}_{len(offspring)}", fast_mode=True)
            child = InputIndividual(graph=g_child)
            child.evaluate(evaluator, run_id=f"in_g{gen}_{len(offspring)}", generation=gen, max_gen=n_generations)
            offspring.append(child)
            print(".", end="", flush=True)
        print(" ", end="", flush=True)

        combined = population + offspring
        eff_eps = NSGA2Selector.get_adaptive_epsilon(combined)
        population, fronts = NSGA2Selector.environmental_selection(
            combined, target_size=pop_size, epsilon=eff_eps)

        k_hb = getattr(config, 'INPUT_HB_ELITE_K', 3)
        cb = _select_best_with_real_pae(fronts[0], population, k_hb)
        if best_ind.constraint_violation > eff_eps or \
           (cb.constraint_violation <= eff_eps and
            (best_ind.real_pae_evaluated is False or
             (cb.real_avg_pae, cb.real_min_pae) > (best_ind.real_avg_pae, best_ind.real_min_pae))):
            best_ind = cb

        # 迭代02: 真实PAE冠军回灌 -> 让真实大信号性能反哺演化压力
        _promoted = _promote_champion(population, best_ind)
        # 迭代02: 停滞检测 + 多样性注入
        _injected = _inject_diversity(population, gen, n_generations, evaluator) \
            if _check_stall(population, best_ind) else 0

        gen_time = time.time() - gen_start
        tl_counts = [ind.graph.get_component_count() for ind in population]
        tl_span = f"{min(tl_counts)}~{max(tl_counts)}" if tl_counts else "N/A"
        rr = best_ind.result
        _rtag = (f" PAE={best_ind.real_avg_pae:.2f}%[min{best_ind.real_min_pae:.2f}]"
                 if best_ind.real_pae_evaluated and best_ind.real_avg_pae > 0 else "")
        _itag = (" | 冠军回灌" if _promoted else "") + (f" | 注入{_injected}" if _injected else "")
        print(f"  [Gen {gen:02d}/{n_generations:02d}] 耗时:{gen_time:.1f}s | "
              f"Pareto:{len(fronts[0])} | TL跨度={tl_span} | "
              f"最优 S11={rr.mean_s11_band:.2f}dB S21={rr.mean_s21_band:.2f}dB "
              f"[TL数={best_ind.graph.get_component_count()}] | CV={best_ind.constraint_violation:.3f}"
              f"{_rtag}{_itag}",
              flush=True)

        _write_snapshot(results_dir, best_ind, gen, "running")
        _save_resume_state(results_dir, population, best_ind, gen)

    _write_snapshot(results_dir, best_ind, n_generations, "done")
    total = time.time() - start_total
    _rtag = (f" 真实双网PAE={best_ind.real_avg_pae:.2f}%[min {best_ind.real_min_pae:.2f}%]"
             if best_ind.real_pae_evaluated and best_ind.real_avg_pae > 0 else "")
    print(f"\n输入演化完成! 总耗时 {total:.0f}s ({total/60:.1f} 分钟)")
    print(f"  最优: S11={best_ind.result.mean_s11_band:.2f}dB S21={best_ind.result.mean_s21_band:.2f}dB "
          f"TL数={best_ind.graph.get_component_count()} CV={best_ind.constraint_violation:.3f}{_rtag}")

    # 归档最优输入网表
    from ads_translator import ADSNetlistTranslator
    best_net = os.path.join(results_dir, "best_input_network.net")
    with open(best_net, "w", encoding="utf-8") as f:
        f.write(ADSNetlistTranslator().generate_sparam_netlist(best_ind.graph))
    print(f"  最优输入网络网表已保存至: {best_net}")

    # 自动渲染最优输入网络结构原理图与物理版图 (View a/b 出版级)
    try:
        from circuit_schematic_renderer import CircuitSchematicRenderer
        renderer = CircuitSchematicRenderer(dpi=300)
        png_path = os.path.join(results_dir, "最优输入二端口电路结构图.png")
        pae_info = f"真实双网PAE={best_ind.real_avg_pae:.2f}% (min {best_ind.real_min_pae:.2f}%)" if getattr(best_ind, 'real_pae_evaluated', False) and best_ind.real_avg_pae > 0 else "输入二端口收敛"
        renderer.render_from_file(best_net, png_path, generation_info=f"最优收敛个体 (TL数={best_ind.graph.get_component_count()}, {pae_info})")
        print(f"  * 最优输入二端口电路结构图已自动渲染至: {png_path}")
    except Exception as e:
        print(f"  [警告] 自动渲染输入电路结构图遇到轻微异常: {e}")

    return best_ind


if __name__ == '__main__':
    _ap = argparse.ArgumentParser(description="输入匹配网络演化 (版本十一 #8-B)")
    _ap.add_argument("--resume", action="store_true", help="从断点续跑")
    _ap.add_argument("--gen", type=int, default=None)
    _ap.add_argument("--pop", type=int, default=None)
    _args = _ap.parse_args()
    try:
        run_input_evolution(
            pop_size=_args.pop if _args.pop else getattr(config, 'INPUT_POP_SIZE', 12),
            n_generations=_args.gen if _args.gen else getattr(config, 'INPUT_N_GENERATIONS', 20),
            resume=_args.resume)
    except Exception as _e:
        import traceback as _tb
        print(f"[FATAL] 输入演化中途出错: {_e}\n{_tb.format_exc()}", flush=True)
        sys.exit(1)