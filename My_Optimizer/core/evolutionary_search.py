# -*- coding: utf-8 -*-
"""
Evolutionary Search Engine for 3-Port Drain-RF-VDD Circuit-Graph Evolution
创新点二核心：三端口图进化与图拓扑不变量硬约束协同进化引擎
实现三端口种群初始化、不变量约束变异、ADS 后台快速评估、精英保留与退火调度
"""

import copy
import os
import random
import sys
import time
from datetime import datetime
from dataclasses import dataclass
from typing import List, Optional, Tuple

from ads_simulator import ADSSimulator, SimulationResult
from circuit_graph import CircuitGraph, create_3port_skeleton
from graph_operators import mutate_graph, calculate_complexity_penalty
from plotter import plot_evolution_summary, clean_results_directory

if sys.stdout:
    try:
        sys.stdout.reconfigure(encoding='utf-8', errors='replace')
    except Exception:
        pass


@dataclass
class Individual:
    """种群中的三端口个体"""
    graph: CircuitGraph
    result: Optional[SimulationResult] = None
    fitness: float = 999.0

    def evaluate(self, simulator: ADSSimulator, run_id: str) -> float:
        self.result = simulator.simulate(self.graph, run_id=run_id)
        if self.result.success:
            self.fitness = self.result.fitness
        else:
            self.fitness = 999.0
        return self.fitness


class CircuitGraphEvolution:
    """
    三端口电路图遗传算法核心控制器 (集成图拓扑不变量硬约束)
    """
    def __init__(
        self,
        pop_size: int = 16,
        n_generations: int = 30,
        elite_count: int = 3,
        mutation_rate: float = 0.85,
        n0_complexity: int = 12,
        simulator: Optional[ADSSimulator] = None,
        save_dir: Optional[str] = None
    ):
        self.pop_size = pop_size
        self.n_generations = n_generations
        self.elite_count = elite_count
        self.mutation_rate = mutation_rate
        self.n0_complexity = n0_complexity
        
        self.simulator = simulator if simulator else ADSSimulator(clean_temp=True)
        parent_dir = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
        self.save_dir = save_dir if save_dir else os.path.join(parent_dir, "results")
        os.makedirs(self.save_dir, exist_ok=True)
        
        self.history: List[dict] = []
        self.best_individual: Optional[Individual] = None

    def initialize_population(self) -> List[Individual]:
        """
        以三端口 Drain–RF–VDD 初始骨架为基础，施加随机生长与微调变异
        """
        population: List[Individual] = []
        base_skeleton = create_3port_skeleton()
        
        # 个体 0: 保持基准骨架
        ind0 = Individual(graph=copy.deepcopy(base_skeleton))
        ind0.evaluate(self.simulator, run_id="init_0")
        population.append(ind0)

        for i in range(1, self.pop_size):
            g = copy.deepcopy(base_skeleton)
            n_mutations = random.randint(1, 3)
            for _ in range(n_mutations):
                g, _ = mutate_graph(g, generation=1, max_generations=self.n_generations)
            ind = Individual(graph=g)
            ind.evaluate(self.simulator, run_id=f"init_{i}")
            population.append(ind)

        population.sort(key=lambda x: x.fitness)
        return population

    def tournament_selection(self, population: List[Individual], k: int = 3) -> Individual:
        selected = random.sample(population, k)
        selected.sort(key=lambda x: x.fitness)
        return selected[0]

    def evolve(self) -> Individual:
        print("=" * 75)
        print("  开始执行 Drain–RF–VDD 三端口一体化图进化算法 (My_Optimizer 核心)")
        print(f"  种群规模: {self.pop_size} | 进化代数: {self.n_generations} | 精英保留: {self.elite_count}")
        print("=" * 75)

        start_time = time.time()
        
        print("\n[Step 1/3] 正在初始化三端口种群并施加图拓扑不变量校验...")
        population = self.initialize_population()
        self.best_individual = copy.deepcopy(population[0])
        
        print(f"  初始化完成! 当前最优个体 TL数={self.best_individual.graph.get_component_count()} | "
              f"带内平均S11={self.best_individual.result.mean_s11_band:.2f} dB | 适应度={self.best_individual.fitness:.4f}")

        print("\n[Step 2/3] 开始世代进化循环 (物理不变量实时拦截无效个体)...")
        for gen in range(1, self.n_generations + 1):
            gen_start = time.time()
            next_generation: List[Individual] = []

            # 精英保留
            population.sort(key=lambda x: x.fitness)
            for elite_idx in range(self.elite_count):
                next_generation.append(copy.deepcopy(population[elite_idx]))

            # 繁殖与突变
            while len(next_generation) < self.pop_size:
                parent = self.tournament_selection(population, k=3)
                offspring_graph = copy.deepcopy(parent.graph)
                
                if random.random() < self.mutation_rate:
                    offspring_graph, _ = mutate_graph(offspring_graph, generation=gen, max_generations=self.n_generations)

                offspring = Individual(graph=offspring_graph)
                offspring.evaluate(self.simulator, run_id=f"g{gen}_{len(next_generation)}")
                next_generation.append(offspring)

            population = next_generation
            population.sort(key=lambda x: x.fitness)
            current_best = population[0]

            if current_best.fitness < self.best_individual.fitness:
                self.best_individual = copy.deepcopy(current_best)

            gen_time = time.time() - gen_start
            avg_fit = sum(ind.fitness for ind in population) / len(population)
            
            stat = {
                "gen": gen,
                "best_fitness": current_best.fitness,
                "avg_fitness": avg_fit,
                "best_s11_band": current_best.result.mean_s11_band,
                "best_tl_count": current_best.graph.get_component_count(),
                "time_sec": gen_time
            }
            self.history.append(stat)

            print(f"Gen {gen:02d}/{self.n_generations:02d} [{gen_time:4.1f}s] | "
                  f"Best Fit: {current_best.fitness:7.3f} | "
                  f"S11: {current_best.result.mean_s11_band:5.1f} dB | "
                  f"S21: {current_best.result.mean_s21_band:5.2f} dB | "
                  f"S31: {getattr(current_best.result, 'mean_s31_band', -99):5.1f} dB | "
                  f"TLs: {current_best.graph.get_component_count():2d}")


        total_time = time.time() - start_time
        print("\n" + "=" * 75)
        print(f"[Step 3/3] 3-Port 进化完成! 总耗时: {total_time:.1f} 秒")
        print(f"  全局最优三端口个体: 适应度={self.best_individual.fitness:.4f}")
        print(f"  微带线数量: {self.best_individual.graph.get_component_count()} 根")
        print(f"  带内平均 S11: {self.best_individual.result.mean_s11_band:.2f} dB")
        print(f"  带内最大 S11: {self.best_individual.result.max_s11_band:.2f} dB")
        print(f"  带内平均 S21: {self.best_individual.result.mean_s21_band:.2f} dB")
        print("=" * 75)
        
        # 1. 导出最佳三端口电路网表
        best_netlist_path = os.path.join(self.save_dir, "best_3port_circuit.net")
        netlist_text = self.simulator.translator.generate_sparam_netlist(self.best_individual.graph)
        with open(best_netlist_path, "w", encoding="utf-8") as f:
            f.write(netlist_text)
        print(f"\n最佳三端口电路 ADS 网表已保存至:\n  {best_netlist_path}")

        # 2. 导出人类可读优化报告
        report_path = os.path.join(self.save_dir, "算法迭代最优结果_评估报告.txt")
        inv_valid, inv_msg, metrics = self.best_individual.graph.check_topological_invariants()
        
        tl_details = []
        for c_id, c in self.best_individual.graph.components.items():
            if c.comp_type == 'TL':
                w = c.params.get('W', 0.0)
                l = c.params.get('L', 0.0)
                nets = self.best_individual.graph.comp_to_nets.get(c_id, [])
                tl_details.append(f"  * 微带线 {c_id}: W = {w:.3f} mm, L = {l:.3f} mm (连线: {nets})")
            elif c.comp_type == 'C':
                c_val = c.params.get('C', 0.0)
                nets = self.best_individual.graph.comp_to_nets.get(c_id, [])
                tl_details.append(f"  * 集中电容 {c_id}: C = {c_val:.1f} pF (连线: {nets})")

        report_time_str = datetime.now().strftime('%Y-%m-%d %H:%M:%S (GMT+8)')
        report_content = f"""======================================================================
  My_Optimizer —— Drain–RF–VDD 三端口一体化微带网络优化报告
======================================================================
1. 拓扑形态: Drain–RF–VDD 联合匹配供电三端口无向二部图
2. 目标阻抗: 2.4 GHz 芯片漏极最佳负载阻抗 (19.666 + j7.542 Ω)
3. 偏置架构: 纯微带物理供电 (淘汰理想 Choke，集成 C_Block 隔直与 C_Bypass 旁路)
4. 图拓扑不变量状态:
   - 状态: {"✅ 完全守恒 (Pass)" if inv_valid else "❌ 违背 (Fail)"} ({inv_msg})
   - 直流供电通路电阻: {metrics.get('R_dc_Ohm', 0.0):.4f} Ω (安全裕量: 允许上限 0.30 Ω)

【最优电路物理结构与元器件】
  * 元件总数: {len(self.best_individual.graph.components)} (微带线 {self.best_individual.graph.get_component_count()} 根, 集中电容 2 颗)
{chr(10).join(tl_details)}

【关键电性能 (2.3 - 2.5 GHz 目标频带)】
  * 带内平均反射系数 (Mean S11): {self.best_individual.result.mean_s11_band:.2f} dB
  * 带内最差频点反射 (Max S11):  {self.best_individual.result.max_s11_band:.2f} dB
  * 带内平均传输损耗 (Mean S21): {self.best_individual.result.mean_s21_band:.2f} dB
  * 带内直流端口隔离 (Mean S31): {self.best_individual.result.mean_s31_band:.2f} dB
  * 综合适应度得分:           {self.best_individual.fitness:.4f}

对应 ADS 标准网表保存在: best_3port_circuit.net
下一步可直接执行 python run_hb_evaluation.py 进行大信号非线性闭环评估！
======================================================================
【结果生成时间】: {report_time_str}
======================================================================
"""
        with open(report_path, "w", encoding="utf-8") as f:
            f.write(report_content)
        print(f"人类可读优化报告已保存至:\n  {report_path}")

        # 3. 绘制全景分析图
        summary_img_path = os.path.join(self.save_dir, "算法迭代最优结果_全景分析图.png")
        try:
            plot_evolution_summary(
                history=self.history,
                best_individual=self.best_individual,
                target_band=self.simulator.target_band,
                z_target=complex(self.simulator.z_port1.real, -self.simulator.z_port1.imag),
                z_load=self.simulator.z_port2,
                save_path=summary_img_path
            )
        except Exception as e:
            print(f"[警告] 自动生成全景分析图跳过: {e}")

        return self.best_individual
