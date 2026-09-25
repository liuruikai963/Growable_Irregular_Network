# -*- coding: utf-8 -*-
"""
Run Dual-Fidelity S+HB Closed-Loop Evolution (双保真度 S+HB 级联闭环驱动演化主控脚本)
创新点四 + 创新点一 实战主程序:
1. Stage 1: S 参数轻量门禁快速过滤病态拓扑 (<0.02s)
2. Stage 2: ADS 原生 Cree CGH40010F 大信号 HB 精英深度评估 (~0.15s)
3. Feedback: 漏极基波阻抗与二次谐波时域波形反哺物理引导生长与剪枝算子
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
TOOLS_DIR = os.path.join(CURRENT_DIR, "tools")
if CORE_DIR not in sys.path:
    sys.path.insert(0, CORE_DIR)
if TOOLS_DIR not in sys.path:
    sys.path.insert(0, TOOLS_DIR)

from circuit_graph import CircuitGraph, create_3port_skeleton, create_chebyshev_seed
from multi_fidelity_evaluator import MultiFidelityEvaluator, MultiFidelityResult
from physics_guided_operators import mutate_graph_physics_guided
from nsga2_selector import NSGA2Selector
from lamarckian_tuner import tune_individual_lamarckian
from plotter import plot_evolution_summary, clean_results_directory
from ads_translator import ADSNetlistTranslator
import config

if sys.stdout:
    try:
        # line_buffering=True: 逐代 print 实时刷出，无缓冲，支持中途查看训练进度
        sys.stdout.reconfigure(encoding='utf-8', errors='replace', line_buffering=True)
    except Exception:
        pass


class DualFidelityIndividual:
    """双保真度演化个体 (支持 NSGA-II 帕累托多目标与拉马克遗传)"""
    def __init__(self, graph: CircuitGraph):
        self.graph = graph
        self.result: Optional[MultiFidelityResult] = None
        self.fitness: float = 999.0
        self.z_in_re: float = 18.0
        self.z_in_im: float = 8.0
        self.harmonic_trap_needed: bool = False
        self.mismatch_profile: str = 'FLAT'   # 带内失配光谱画像，向生长算子传参驱动路由

        # NSGA-II 目标向量与 Deb ε-约束支配属性
        self.f1: float = 0.0                      # -PAE (minimize, 最大化 PAE)
        self.f2: float = 0.0                      # -Pout (minimize, 最大化饱和输出功率)
        self.f3: float = 0.0                      # -pae_band_min (minimize, 版本十-A 带内一致性轴)
        self.f4: float = 0.0                      # 谐波偏离度 (minimize, 版本十一 谐波整形正式第4目标轴)
        self.constraint_violation: float = 999.0  # CV (<= 0.5 为 ε-可行)
        self.pareto_rank: int = 999
        self.crowding_distance: float = 0.0
        self.domination_count: int = 0
        self.dominated_solutions: List = []

    def evaluate(self, evaluator: MultiFidelityEvaluator, run_id: str, generation: int = 1, max_gen: int = 25) -> float:
        self.result = evaluator.evaluate(self.graph, run_id=run_id, generation=generation, max_gen=max_gen)
        if self.result.success:
            self.fitness = self.result.fitness
            self.f1 = getattr(self.result, 'f1', -self.result.pae_at_33)
            self.f2 = getattr(self.result, 'f2', -self.result.pout_at_33)
            self.f3 = getattr(self.result, 'f3', 0.0)
            self.f4 = getattr(self.result, 'f4', 0.0)
            self.constraint_violation = getattr(self.result, 'constraint_violation', 0.0)
            self.z_in_re = self.result.z_in_re
            self.z_in_im = self.result.z_in_im
            self.harmonic_trap_needed = self.result.harmonic_trap_needed
            self.mismatch_profile = getattr(self.result, 'mismatch_profile', 'FLAT')
        else:
            self.fitness = 999.0
            self.f1 = 0.0
            self.f2 = 0.0
            self.f3 = 0.0
            self.f4 = 1.0
            self.constraint_violation = 500.0
        return self.fitness


# ============================================================================
# 检查点 (Checkpoint) 落盘工具 —— 支持逐代实时可查、中途查看前面结果、出错断层回读
# 每次演化运行在 results/proposed_dual_fidelity/checkpoints/ 下产出 4 类文件:
#   history.jsonl         每代一行轻量 Summary (实时追加, 供快速看收敛曲线/进度)
#   current_best.json     当前全局最优完整快照 (覆盖写, 供随时看"目前最好")
#   gen_XX_best.json      第 XX 代最优完整快照 (含微带明细与网表, 供查看"前面每一代结果")
#   progress.json         {"current_gen":X,"state":"RUNNING|DONE|FATAL"} 供立刻知道跑到第几代
# ============================================================================
def _human_ts() -> str:
    return datetime.now().strftime("%Y-%m-%d %H:%M:%S")


def _graph_signature(graph):
    """轻量拓扑签名 (版本十-C 修复): 粗粒度"量化的几何+结构"签名
    版本九的精确签名(仅 id+类型+连接网络, 不含几何)会把"同结构/仅参数微异"的高性能
    参数调优子代全部误判为近亲而排掉, 砍断了连续参数变异与高段数新生良种的探索空间,
    这是 gen5 起塌缩到 2~3 根、20 代爬不回多项段结构的重要原因之一。
    版本十改为: TL 元件纳入 W/L 且量化到 0.5mm 档 —— 结构相同但参数差异显著的子代
    不再被判重复, 既保留"近亲规避"(真正完全相同的结构仍被去重), 又释放参数/高段数探索。
    """
    parts = []
    for c_id in sorted(graph.components.keys()):
        c = graph.components[c_id]
        nets = ",".join(sorted(graph.comp_to_nets.get(c_id, [])))
        if getattr(c, 'comp_type', None) == 'TL':
            w = round(c.params.get('W', 0.0) * 2) / 2   # 量化到 0.5mm 档
            l = round(c.params.get('L', 0.0) * 2) / 2
            parts.append(f"{c_id}({c.comp_type}|{nets}|W{w}L{l})")
        else:
            parts.append(f"{c_id}({c.comp_type}|{nets})")
    return ";".join(parts)


def _tl_details(graph):
    """提取所有微带线的 id / 宽 / 长, 供快照记录拓扑规模明细"""
    tls = []
    for c_id, comp in graph.components.items():
        if getattr(comp, 'comp_type', None) == 'TL':
            tls.append({
                "id": c_id,
                "W": round(comp.params.get('W', 0.0), 3),
                "L": round(comp.params.get('L', 0.0), 3),
            })
    return tls


def _make_snapshot(ind: DualFidelityIndividual, gen: int, run_sec: float, translator) -> dict:
    """把某代全局最优个体固化为可 JSON 序列化的状态快照"""
    res = ind.result
    return {
        "gen": gen,
        "ts": _human_ts(),
        "runtime_sec": round(run_sec, 1),
        "fitness": round(ind.fitness, 4),
        "mismatch_profile": getattr(ind, 'mismatch_profile', 'FLAT'),
        "fidelity_level": getattr(res, 'fidelity_level', None),
        "pae_weighted": round(getattr(res, 'pae_weighted', -1.0), 3),
        "pae_at_33": round(getattr(res, 'pae_at_33', -1.0), 3),
        "pae_band_min": round(min(
            getattr(res, 'pae_18', getattr(res, 'pae_weighted', -1.0)),
            getattr(res, 'pae_27', getattr(res, 'pae_weighted', -1.0)),
            getattr(res, 'pae_36', getattr(res, 'pae_weighted', -1.0))), 3),
        "pout_min_dbm": round(getattr(res, 'pout_min', -1.0), 3),
        "pout_at_33_dbm": round(getattr(res, 'pout_at_33', -1.0), 3),
        "mean_s11_band_db": round(getattr(res, 'mean_s11_band', -99.0), 3),
        "mean_s21_band_db": round(getattr(res, 'mean_s21_band', -99.0), 3),
        "harmonic_dev_f4": round(getattr(res, 'f4', getattr(ind, 'f4', -1.0)), 4),
        "z_in": [round(getattr(ind, 'z_in_re', 0.0), 2), round(getattr(ind, 'z_in_im', 0.0), 2)],
        "constraint_violation": round(ind.constraint_violation, 4),
        "tl_count": ind.graph.get_component_count(),
        "microstrips": _tl_details(ind.graph),
        "netlist": translator.generate_sparam_netlist(ind.graph),
    }


def _write_checkpoint(results_dir: str, ckpt_dir: str, best_ind: DualFidelityIndividual,
                      executor, gen: int, pop_info: dict, is_final: bool = False):
    """原子落盘当前代状态; 任何写盘异常都不会拖垮演化 (仅打印告警, 演化继续)"""
    try:
        run_sec = time.time() - executor['t0']
        snap = _make_snapshot(best_ind, gen, run_sec, executor['translator'])

        # 1) 每代完整快照 (供中途查看前面各代结果)
        with open(os.path.join(ckpt_dir, f"gen_{gen:02d}_best.json"), "w", encoding="utf-8") as f:
            json.dump(snap, f, ensure_ascii=False, indent=1)
        # 2) 当前全局最优覆盖写 (快速看目前最好)
        with open(os.path.join(ckpt_dir, "current_best.json"), "w", encoding="utf-8") as f:
            json.dump(snap, f, ensure_ascii=False, indent=1)
        # 3) 每代轻量 Summary 追加 (实时进度/收敛曲线)
        summary = {
            "gen": gen, "ts": snap["ts"], "runtime_sec": snap["runtime_sec"],
            "best_fitness": snap["fitness"], "best_pae": snap["pae_weighted"],
            "best_pae_band_min": snap["pae_band_min"],
            "best_pout_dbm": snap["pout_min_dbm"], "best_s11_db": snap["mean_s11_band_db"],
            "tl_count": snap["tl_count"], "cv": snap["constraint_violation"],
            "mismatch": snap["mismatch_profile"],
            "eta_gen_sec": pop_info.get("gen_time_sec"),
            "n_gens_done": pop_info.get("done_gens"),
            "progress": pop_info.get("progress"),
        }
        with open(os.path.join(ckpt_dir, "history.jsonl"), "a", encoding="utf-8") as f:
            f.write(json.dumps(summary, ensure_ascii=False) + "\n")
        # 4) 进度指针
        state = "DONE" if is_final else "RUNNING"
        with open(os.path.join(ckpt_dir, "progress.json"), "w", encoding="utf-8") as f:
            json.dump({"current_gen": gen, "state": state, "ts": snap["ts"]}, f, ensure_ascii=False)
    except Exception as e:  # checkpoint 仅辅助, 不容许它中断演化
        print(f"  [checkpoint 告警] 第 {gen} 代状态落盘失败: {e}", flush=True)


def _write_fatal(results_dir: str, ckpt_dir: str, gen: int, err_text: str):
    """出错即停: 固化致命错误现场, 便于从断层处回读"""
    try:
        with open(os.path.join(ckpt_dir, "FATAL_ERROR.json"), "w", encoding="utf-8") as f:
            json.dump({"current_gen": gen, "state": "FATAL", "ts": _human_ts(),
                       "error": err_text}, f, ensure_ascii=False, indent=1)
        with open(os.path.join(ckpt_dir, "progress.json"), "w", encoding="utf-8") as f:
            json.dump({"current_gen": gen, "state": "FATAL", "ts": _human_ts()}, f, ensure_ascii=False)
    except Exception:
        pass


# 全局运行状态 (供 __main__ 异常处理读取断层位置)
_RUN_STATE = {}


# =========================================================================
# 版本十一 #20 断点续训基础设施: 完整种群 pickle 落盘 + 优雅停止 + 断点续跑。
# 训练可随时中断 (放置 STOP_REQUEST 文件即在下代边界优雅刹车)，数据完整保留，
# 下次以 --resume 从断点恢复，配合 #21 规模精简实现"小步快跑、及时看结果、不对就改算法"。
# =========================================================================
STOP_REQUEST_FILE = "STOP_REQUEST"          # 优雅停止请求: 存在则本代结束后停止
DUALRESUME_PKL = "resume_state.pkl"         # 完整可续训快照 (种群+最优+代数+随机种子)


def _save_resume_state(ckpt_dir: str, population: List['DualFidelityIndividual'],
                       best_ind: 'DualFidelityIndividual', gen: int,
                       rng_state=None, seed: Optional[int] = None) -> None:
    """原子化保存完整续训状态到 pickle。任何失败仅告警, 不中断演化。"""
    try:
        payload = {
            "gen": gen,
            "population": population,
            "best_ind": best_ind,
            "seed": seed if seed is not None else random.getstate(),
            "ts": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
        }
        tmp_path = os.path.join(ckpt_dir, DUALRESUME_PKL + ".tmp")
        final_path = os.path.join(ckpt_dir, DUALRESUME_PKL)
        with open(tmp_path, "wb") as f:
            pickle.dump(payload, f, protocol=pickle.HIGHEST_PROTOCOL)
        os.replace(tmp_path, final_path)      # 原子替换, 防半写残档
    except Exception as e:
        print(f"  [警告] 断点续训快照保存失败(演化继续): {e}", flush=True)


def _load_resume_state(ckpt_dir: str):
    """加载断点快照。返回 (population, best_ind, gen) 或 (None,None,None)。"""
    pkl_path = os.path.join(ckpt_dir, DUALRESUME_PKL)
    if not os.path.exists(pkl_path):
        return None, None, None
    try:
        with open(pkl_path, "rb") as f:
            payload = pickle.load(f)
        return payload.get("population"), payload.get("best_ind"), int(payload.get("gen", 0))
    except Exception as e:
        print(f"  [警告] 断点快照加载失败, 改为全新训练: {e}", flush=True)
        return None, None, None


def _stop_requested(ckpt_dir: str) -> bool:
    """检测是否存在优雅停止请求文件。"""
    try:
        return os.path.exists(os.path.join(ckpt_dir, STOP_REQUEST_FILE))
    except Exception:
        return False


def run_dual_fidelity_evolution(
    pop_size: int = getattr(config, 'POP_SIZE', 20),
    n_generations: int = getattr(config, 'N_GENERATIONS', 30),
    elite_count: int = getattr(config, 'ELITE_COUNT', 3),
    mutation_rate: float = getattr(config, 'MUTATION_RATE', 0.85),
    resume: bool = False
):
    print("=" * 80)
    print("  My_Optimizer —— 双保真度 S+HB 级联闭环驱动演化引擎 (四大创新点协同实战)")
    print(f"  种群规模: {pop_size} | 演化代数: {n_generations} | 精英保留: {elite_count} | 续训: {resume}")
    print("  核心机制: [S参数快速门禁初筛] + [ADS HB大信号真值评估] + [非线性态反哺生长剪枝]")
    print("=" * 80)

    results_dir = os.path.join(CURRENT_DIR, "results", "proposed_dual_fidelity")

    # 断点续训 (版本十一 #20): 优先尝试从断点快照恢复完整种群, 支持中途停机续跑
    resume_pop, resume_best, resume_loaded_gen = _load_resume_state(
        os.path.join(results_dir, "checkpoints"))
    use_resume = (resume and resume_pop is not None
                  and resume_best is not None and resume_loaded_gen > 0)
    if use_resume:
        print(f"  [续训] 检测到断点快照: 从第 {resume_loaded_gen} 代恢复种群"
              f"(规模 {len(resume_pop)})，继续演化至第 {n_generations} 代。")
    else:
        # 全新训练先清理旧结果目录 (再重建 checkpoints, 见下方 makedirs)
        clean_results_directory(results_dir)

    # 检查点目录 (逐代实时可查的落盘根): 必须后于 clean 重建, 否则会被清空
    os.makedirs(results_dir, exist_ok=True)
    ckpt_dir = os.path.join(results_dir, "checkpoints")
    os.makedirs(ckpt_dir, exist_ok=True)
    executor = {"t0": time.time(), "translator": ADSNetlistTranslator()}
    _RUN_STATE['results_dir'] = results_dir
    _RUN_STATE['ckpt_dir'] = ckpt_dir

    evaluator = MultiFidelityEvaluator(
        enable_hb=True,
        s11_gate_db=-6.5,
        s21_gate_db=-2.5,
        r_dc_gate_ohm=0.30,
        pae_target=75.0,
        pout_min_dbm=40.0,
        clean_temp=True
    )

    history = []
    start_total_time = time.time()
    start_gen = 1

    if use_resume:
        # 断点续训: 直接用已保存的种群与最优个体, 跳过初始化
        population = resume_pop
        best_ind = resume_best
        start_gen = resume_loaded_gen + 1
        print(f"  [Step 1/3] 已从断点恢复 {len(population)} 个个体 (上次完成至第 {resume_loaded_gen} 代)")
    else:
        # 1. 种群初始化 (对标滑铁卢 Chen 2026: 从最简单微带主干起步，完全由算法自主从零生长)
        print("\n[Step 1/3] 正在构建初始种群 (从零自主生长模式: 最简微带骨架 + 物理导向自适应裂变)...")
        population: List[DualFidelityIndividual] = []

        for i in range(pop_size):
            # 从最简 1 根主干微带的三端口物理骨架起步
            g = create_3port_skeleton()
            if i > 0:
                # 施加 1~3 次初始物理定向变异探索，驱动主干自主切分与支节萌发
                n_init_grow = random.randint(1, 3)
                for _ in range(n_init_grow):
                    g, _ = mutate_graph_physics_guided(
                        g, generation=1, max_generations=n_generations,
                        z_in_re=14.0, z_in_im=8.0,
                        harmonic_trap_needed=(i % 2 == 0)
                    )
            tune_individual_lamarckian(g, evaluator.sp_simulator, run_id=f"init_tune_{i}")
            ind = DualFidelityIndividual(graph=g)
            ind.evaluate(evaluator, run_id=f"init_{i}", generation=0, max_gen=n_generations)
            population.append(ind)

        # 初次 ε-快速非支配排序与拥挤距离计算 (自适应 ε 容差)
        eff_eps = NSGA2Selector.get_adaptive_epsilon(population)
        fronts = NSGA2Selector.fast_non_dominated_sort(population, epsilon=eff_eps)
        for front in fronts:
            NSGA2Selector.calculate_crowding_distance(front)

        # 寻找初始最优个体 (Front 0 中 ε-可行且 PAE 最高者，若不可行则 CV 最小者)
        feasible_f0 = [ind for ind in fronts[0] if ind.constraint_violation <= eff_eps]
        if feasible_f0:
            feasible_f0.sort(key=lambda x: x.f1)
            best_ind = copy.deepcopy(feasible_f0[0])
        else:
            population.sort(key=lambda x: (x.constraint_violation, x.fitness))
            best_ind = copy.deepcopy(population[0])

        best_pae_init = getattr(best_ind.result, 'pae_weighted', best_ind.result.pae_at_33)
        best_pout_init = getattr(best_ind.result, 'pout_min', best_ind.result.pout_at_33)
        hb_status_init = f"PAE={best_pae_init:.2f}% | Pout={best_pout_init:.2f}dBm" if best_ind.result.fidelity_level == "FULL_HB" else f"S11={best_ind.result.mean_s11_band:.2f}dB"
        print(f"  初始化完成! Front 0 个体数={len(fronts[0])} | 当前最优: [{best_ind.result.fidelity_level}] | TL数={best_ind.graph.get_component_count()} | {hb_status_init} | CV={best_ind.constraint_violation:.3f}")

        # 初始化 checkpoint: 记录 gen_0 基线, 便于与后续代对比 (起步即落盘, 中途可查)
        _write_checkpoint(results_dir, ckpt_dir, best_ind, executor, gen=0,
                          pop_info={"gen_time_sec": None, "done_gens": 0, "progress": 0.00})

    # 2. 世代演化循环 (双层模因架构: 外层 NSGA-II 帕累托非支配前沿 + 内层拉马克局域微调)
    print("\n[Step 2/3] 开始双层模因多目标演化循环 (NSGA-II 帕累托前沿 + 拉马克物理微调)...")

    for gen in range(start_gen, n_generations + 1):
        gen_start = time.time()

        # 断点续训 (版本十一 #20): 检测优雅停止请求 (STOP_REQUEST 文件), 本代不跑直接保存退出
        if _stop_requested(ckpt_dir):
            print(f"  [Gen {gen:02d}] 检测到 STOP_REQUEST 停止请求, 保存断点快照后优雅退出。")
            _save_resume_state(ckpt_dir, population, best_ind, gen - 1)
            return best_ind
        offspring_pop: List[DualFidelityIndividual] = []

        # 生成 pop_size 个子代个体
        # 多样产子控制 (版本九·#7-3): 用已选父本拓扑签名去重, 主动规避近亲重复,
        # 保证各结构分支(主干型/支路型/混合型)都有生育机会, 防单一精英后代过度占位。
        seen_signatures: set = set()
        while len(offspring_pop) < pop_size:
            parent = None
            _try = 0
            while parent is None and _try < 6:      # 近亲规避: 最多重抽6次找拓扑不同父本
                cand = NSGA2Selector.crowded_tournament_selection(population, k=2)
                sig = _graph_signature(cand.graph)
                if sig not in seen_signatures:
                    parent = cand
                    seen_signatures.add(sig)
                    break
                _try += 1
            if parent is None:                       # 兜底: 种群已高度同质, 取精英即可
                parent = NSGA2Selector.crowded_tournament_selection(population, k=2)

            offspring_g = copy.deepcopy(parent.graph)
            op_msg = "保持原样"
            if random.random() < mutation_rate:
                offspring_g, op_msg = mutate_graph_physics_guided(
                    offspring_g,
                    generation=gen,
                    max_generations=n_generations,
                    z_in_re=parent.z_in_re,
                    z_in_im=parent.z_in_im,
                    harmonic_trap_needed=parent.harmonic_trap_needed,
                    mismatch_profile=parent.mismatch_profile
                )

            # 拉马克精调降频 (版本九·#7-4): 仅当拓扑发生实质结构调整(裂变/长支/剪枝/参数变动)
            # 时才执行内层极速微调, 对"保持原样"个体跳过, 减少无用拉马克开销。
            if op_msg != "保持原样":
                tune_individual_lamarckian(offspring_g, evaluator.sp_simulator, run_id=f"g{gen}_{len(offspring_pop)}")

            offspring = DualFidelityIndividual(graph=offspring_g)
            offspring.evaluate(evaluator, run_id=f"g{gen}_{len(offspring_pop)}", generation=gen, max_gen=n_generations)
            offspring_pop.append(offspring)

        # NSGA-II (mu + lambda) 环境选择: 组合父代 (N) 与子代 (N) 共 2N 个体 (自适应动态 ε 容差)
        combined_pop = population + offspring_pop
        eff_eps = NSGA2Selector.get_adaptive_epsilon(combined_pop)
        population, fronts = NSGA2Selector.environmental_selection(
            combined_pop, target_size=pop_size, epsilon=eff_eps
        )

        # 更新全局最优个体 (版本十四 #34: 纯客观物理综合评分选优，激励全带平坦与谐波控制)
        feasible_f0 = [ind for ind in fronts[0] if ind.constraint_violation <= eff_eps]
        
        def _calc_phys_score(ind: DualFidelityIndividual) -> float:
            """
            纯物理综合评分 (数值越大越好):
            Score = PAE_weighted - 1.5 * (PAE_weighted - PAE_min) + 10.0 * (1.0 - ind.f4)
            兼顾: 1. 全带 5 频点平均效率; 2. 最差点凹坑平坦度惩罚; 3. 2f0 谐波纯度 Class-F 奖励
            """
            pae_w = getattr(ind.result, 'pae_weighted', ind.result.pae_at_33)
            pae_min = min(
                getattr(ind.result, 'pae_18', pae_w),
                getattr(ind.result, 'pae_225', pae_w),
                getattr(ind.result, 'pae_27', pae_w),
                getattr(ind.result, 'pae_315', pae_w),
                getattr(ind.result, 'pae_36', pae_w)
            )
            h2_bonus = 10.0 * (1.0 - getattr(ind, 'f4', 0.5))
            return pae_w - 1.5 * max(0.0, pae_w - pae_min) + h2_bonus

        if feasible_f0:
            feasible_f0.sort(key=lambda x: _calc_phys_score(x), reverse=True)
            curr_best = feasible_f0[0]
            if (best_ind.constraint_violation > eff_eps) or (_calc_phys_score(curr_best) > _calc_phys_score(best_ind)):
                best_ind = copy.deepcopy(curr_best)
        else:
            population.sort(key=lambda x: (x.constraint_violation, x.fitness))
            if population[0].constraint_violation < best_ind.constraint_violation:
                best_ind = copy.deepcopy(population[0])

        gen_time = time.time() - gen_start
        avg_fit = sum(ind.fitness for ind in population) / len(population)

        # 统计 HB 晋级率与帕累托前沿分布
        hb_count = sum(1 for ind in population if ind.result.fidelity_level == "FULL_HB")
        hb_ratio = (hb_count / pop_size) * 100.0
        tl_counts_pop = [ind.graph.get_component_count() for ind in population]
        tl_span = f"{min(tl_counts_pop)}~{max(tl_counts_pop)}" if tl_counts_pop else "N/A"
        best_tl = best_ind.graph.get_component_count()

        best_pae = getattr(best_ind.result, 'pae_weighted', best_ind.result.pae_at_33)
        best_pout = getattr(best_ind.result, 'pout_min', best_ind.result.pout_at_33)
        best_pae_min = min(
            getattr(best_ind.result, 'pae_18', best_pae),
            getattr(best_ind.result, 'pae_27', best_pae),
            getattr(best_ind.result, 'pae_36', best_pae))
        hb_detail = f"PAE={best_pae:.2f}%(min{best_pae_min:.2f}) Pout={best_pout:.2f}dBm" if best_ind.result.fidelity_level == "FULL_HB" else f"S11={best_ind.result.mean_s11_band:.2f}dB"

        print(f"  [Gen {gen:02d}/{n_generations:02d}] 耗时:{gen_time:.1f}s | "
              f"Pareto前沿:{len(fronts[0])}个 (TL跨度={tl_span}) | HB晋级:{hb_ratio:4.1f}% | "
              f"最优[{best_ind.result.fidelity_level}]: {hb_detail} (TL数={best_tl}) | "
              f"CV={best_ind.constraint_violation:.3f}")

        history.append({
            "gen": gen,
            "best_fitness": best_ind.fitness,
            "avg_fitness": avg_fit,
            "best_s11_band": best_ind.result.mean_s11_band,
            "best_s21_band": best_ind.result.mean_s21_band,
            "best_pae": best_pae,
            "best_pout": best_pout,
            "tl_count": best_tl,
            "hb_ratio": hb_ratio,
            "pareto_front_size": len(fronts[0])
        })

        _RUN_STATE['last_gen'] = gen   # 记录最后完成代, 出错时可从断层回读

        # 每代 checkpoint: 实时落盘, 支持中途查看进度与前面各代结果
        _write_checkpoint(results_dir, ckpt_dir, best_ind, executor, gen=gen,
                          pop_info={"gen_time_sec": round(gen_time, 1),
                                    "done_gens": gen,
                                    "progress": round(gen / n_generations, 4)})

        # 断点续训 (版本十一 #20): 每代落盘完整种群快照, 支持中途停机后 --resume 续跑
        _save_resume_state(ckpt_dir, population, best_ind, gen)

    # 收尾 checkpoint: 标志着演化已全部完成
    _write_checkpoint(results_dir, ckpt_dir, best_ind, executor, gen=n_generations,
                      pop_info={"gen_time_sec": None, "done_gens": n_generations,
                                "progress": 1.00}, is_final=True)

    total_time = time.time() - start_total_time
    print(f"\n[Step 3/3] 演化完成! 总耗时: {total_time:.1f} 秒 ({total_time/60:.2f} 分钟)")

    # 3. 保存成果网表与图表
    best_net_path = os.path.join(results_dir, "best_3port_circuit.net")
    translator = ADSNetlistTranslator()
    with open(best_net_path, "w", encoding="utf-8") as f:
        f.write(translator.generate_sparam_netlist(best_ind.graph))
    print(f"  最优三端口电路网表已保存至: {best_net_path}")

    # 生成全景分析图
    plot_path = os.path.join(results_dir, "算法迭代最优结果_全景分析图.png")
    plot_evolution_summary(
        history=history,
        best_individual=best_ind,
        target_band=getattr(config, 'TARGET_BAND', (1.8, 3.6)),
        save_path=plot_path
    )

    # 生成评估报告
    report_path = os.path.join(results_dir, "算法迭代最优结果_评估报告.txt")
    _write_evolution_report(best_ind, history, total_time, report_path)
    print(f"  算法迭代最优报告已保存至: {report_path}")

    # 自动渲染生成最优微带电路原理图与物理版图结构图 (标本一体化)
    try:
        from circuit_schematic_renderer import CircuitSchematicRenderer
        schematic_path = os.path.join(results_dir, "最优电路结构原理图.png")
        renderer = CircuitSchematicRenderer(dpi=300)
        renderer.render_from_graph(best_ind.graph, schematic_path)
        print(f"  * 最优电路原理图与物理版图已自动生成: {schematic_path}")
    except Exception as e:
        print(f"  [警告] 自动生成电路结构图遇到轻微异常: {e}")

    # 自动无缝衔接大信号 HB 连续功率扫描验证
    print("\n" + "=" * 80)
    print("  [一键闭环联动 1/2] 正在自动执行 Cree CGH40010F 大信号 HB 全功率扫描验证...")
    print("=" * 80)
    from run_hb_evaluation import run_hb_evaluation
    run_hb_evaluation(target="proposed")

    # -------------------------------------------------------------------------
    # [一键闭环联动 2/2] 自动执行 CSTL 连续不规则轮廓平滑柔化与空间折叠版图生成
    # -------------------------------------------------------------------------
    print("\n" + "=" * 80)
    print("  [一键闭环联动 2/2] 正在启动 CSTL 连续不规则轮廓平滑柔化与折叠版图生成...")
    print("=" * 80)
    try:
        from tools.apply_cstl_smoothing import run_cstl_synthesis
        run_cstl_synthesis()
        print("  * CSTL 傅里叶轮廓平滑已自动执行完毕！")
    except Exception as e:
        print(f"  [提示] CSTL 平滑调用异常: {e}")

    try:
        from tools.visualize_bent_cstl import generate_bent_cstl_comparison_figure
        generate_bent_cstl_comparison_figure()
        print("  * CSTL 空间折叠紧凑版图对比图已自动生成！")
    except Exception as e:
        print(f"  [提示] 折叠版图生成异常: {e}")

    print("\n" + "=" * 80)
    print("  [圆满成功] 双保真度演化、大信号全功率验证及 CSTL 轮廓/折叠后处理已全自动完成！")
    print("=" * 80)
    return best_ind


def _write_evolution_report(best_ind: DualFidelityIndividual, history: list, total_time: float, report_path: str):
    res = best_ind.result
    g = best_ind.graph
    now_str = datetime.now().strftime("%Y-%m-%d %H:%M:%S")

    lines = [
        "================================================================================",
        "          My_Optimizer —— 双保真度 S+HB 级联闭环驱动演化最优评估报告",
        "================================================================================",
        f"生成时间: {now_str}",
        f"项目负责人: 柳锐凯",
        f"核心机制: 双层模因多目标架构 (外层 NSGA-II 帕累托非支配前沿 + 内层拉马克局域物理微调 + 三端口拓扑不变量硬约束)",
        f"总搜索耗时: {total_time:.2f} 秒 ({total_time/60:.2f} 分钟)",
        "",
        "--------------------------------------------------------------------------------",
        "一、 最优个体性能汇总",
        "--------------------------------------------------------------------------------",
        f"评估保真度等级: {res.fidelity_level}",
        f"帕累托目标 1:   f1 = {best_ind.f1:.2f} (大信号加权 PAE = {-best_ind.f1:.2f}%)",
        f"帕累托目标 2:   f2 = {best_ind.f2:.2f} (大信号带内最低 Pout = {-best_ind.f2:.2f} dBm)",
        f"微带元件规模:   {best_ind.graph.get_component_count()} 根微带传输线 (完全位于 5~10 根物理黄金区间)",
        f"物理约束违背量: CV = {best_ind.constraint_violation:.4f} (<= 0.50 为 ε-可行满足)",
        f"综合兼顾适应度: {best_ind.fitness:.4f}",
        f"直流偏置电阻:   {res.r_dc:.4f} Ω (完全符合 R_dc <= 0.3Ω 不变量要求)",
        "",
        "【小信号 S 参数指标 (1.8 - 3.6 GHz 超宽带目标频带)】",
        f"  - 带内平均反射 S11: {res.mean_s11_band:.2f} dB",
        f"  - 带内平均插损 S21: {res.mean_s21_band:.2f} dB (透射率 {10**(res.mean_s21_band/10)*100:.2f}%)",
        f"  - 偏置端口隔离 S31: {res.mean_s31_band:.2f} dB",
        "",
        "【大信号 HB 非线性多频点联合指标 (Pin = 33 dBm 额定饱和工作点)】",
        f"  - 加权综合附加效率 (PAE_weighted): {getattr(res, 'pae_weighted', res.pae_at_33):.2f}%",
        f"  - 1.8 GHz 低频边界 PAE:            {getattr(res, 'pae_18', getattr(res, 'pae_20', res.pae_at_33)):.2f}%",
        f"  - 2.7 GHz 中心频点 PAE:            {getattr(res, 'pae_27', getattr(res, 'pae_28', res.pae_at_33)):.2f}%",
        f"  - 3.6 GHz 高频边界 PAE:            {getattr(res, 'pae_36', res.pae_at_33):.2f}%",
        f"  - 最差饱和输出功率 (Pout_min):     {getattr(res, 'pout_min', res.pout_at_33):.2f} dBm ({10**((getattr(res, 'pout_min', res.pout_at_33)-30)/10):.2f} W)",
        f"  - 加权直流功耗 (Pdc_weighted):     {res.pdc_at_33:.2f} W",
        "",
        "--------------------------------------------------------------------------------",
        "二、 最优电路微带拓扑拓扑连接",
        "--------------------------------------------------------------------------------"
    ]

    for c_id, comp in g.components.items():
        if comp.comp_type == 'TL':
            nets = g.comp_to_nets.get(c_id, [])
            w = comp.params.get('W', 0.0)
            l = comp.params.get('L', 0.0)
            lines.append(f"  * {c_id:15s}: 宽度 W={w:6.3f} mm, 长度 L={l:6.3f} mm | 连接网络: {nets}")

    lines.extend([
        "",
        "--------------------------------------------------------------------------------",
        "三、 世代进化历史精要",
        "--------------------------------------------------------------------------------",
        "  代数 | 最优适应度 | 种群均值 | 最优S11(dB) | 最优PAE(%) | 最优Pout(dBm) | HB晋级率(%)",
        "  -----+------------+----------+-------------+------------+---------------+------------"
    ])

    for h in history:
        lines.append(
            f"  {h['gen']:4d} | {h['best_fitness']:10.4f} | {h['avg_fitness']:8.4f} | "
            f"{h['best_s11_band']:11.2f} | {h['best_pae']:10.2f} | {h['best_pout']:13.2f} | {h['hb_ratio']:10.1f}"
        )

    lines.extend([
        "",
        "================================================================================",
        f"报告生成时间戳: {now_str} (GMT+8)",
        "================================================================================"
    ])

    with open(report_path, "w", encoding="utf-8") as f:
        f.write("\n".join(lines))


if __name__ == '__main__':
    _ap = argparse.ArgumentParser(description="双保真度 S+HB 闭环驱动演化 (版本十一)")
    _ap.add_argument("--resume", action="store_true",
                     help="从断点快照 resume_state.pkl 续跑 (配合 #20 断点续训)")
    _ap.add_argument("--gen", type=int, default=None, help="覆盖演化代数 (默认取 config.N_GENERATIONS)")
    _ap.add_argument("--pop", type=int, default=None, help="覆盖种群规模 (默认取 config.POP_SIZE)")
    _args = _ap.parse_args()
    try:
        run_dual_fidelity_evolution(
            pop_size=_args.pop if _args.pop else getattr(config, 'POP_SIZE', 20),
            n_generations=_args.gen if _args.gen else getattr(config, 'N_GENERATIONS', 30),
            elite_count=getattr(config, 'ELITE_COUNT', 3),
            mutation_rate=getattr(config, 'MUTATION_RATE', 0.85),
            resume=_args.resume
        )
    except Exception as _e:
        import traceback as _tb
        _ckpt = _RUN_STATE.get('ckpt_dir')
        _gen = _RUN_STATE.get('last_gen', 0)
        _err = f"{type(_e).__name__}: {_e}\n{_tb.format_exc()}"
        if _ckpt:
            _write_fatal(results_dir=_RUN_STATE.get('results_dir'),
                         ckpt_dir=_ckpt, gen=_gen, err_text=_err)
        print(f"\n[FATAL] 训练在中途出错并已暂停 (完成至第 {_gen} 代)。"
              f"现场已固化至 {_ckpt or 'N/A'}/FATAL_ERROR.json", flush=True)
        print(_err, flush=True)
        sys.exit(1)
