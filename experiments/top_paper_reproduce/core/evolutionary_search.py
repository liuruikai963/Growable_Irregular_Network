# -*- coding: utf-8 -*-
"""
Evolutionary Search Engine for Circuit-Graph Evolution (图进化遗传算法主循环)
严格复刻 IEEE T-MTT 2026 顶级论文:
'Automated Broadband Power Amplifier Design via Circuit-Graph Evolution and Layout-Aware Synthesis'
Section II-C: Topology & Parameter Evolution Algorithm
实现种群初始化、生长/剪枝变异、ADS 后台快速评估、精英保留选择与复杂度惩罚
"""

import copy
import os
import random
import sys
import time
from dataclasses import dataclass
from typing import List, Optional, Tuple

from ads_simulator import ADSSimulator, SimulationResult
from circuit_graph import CircuitGraph, create_initial_skeleton
from graph_operators import mutate_graph, calculate_complexity_penalty
from plotter import plot_evolution_summary, clean_results_directory

if sys.stdout:
    try:
        sys.stdout.reconfigure(encoding='utf-8', errors='replace')
    except Exception:
        pass


@dataclass
class Individual:
    """种群中的个体"""
    graph: CircuitGraph
    result: Optional[SimulationResult] = None
    fitness: float = 999.0

    def evaluate(self, simulator: ADSSimulator, run_id: str) -> float:
        self.result = simulator.simulate(self.graph, run_id=run_id)
        if self.result.success:
            self.fitness = self.result.fitness
        else:
            self.fitness = 999.0  # 仿真失败给予最大惩罚
        return self.fitness


class CircuitGraphEvolution:
    """
    电路图遗传算法核心控制器
    """
    def __init__(
        self,
        pop_size: int = 16,
        n_generations: int = 20,
        elite_count: int = 3,
        mutation_rate: float = 0.85,
        n0_complexity: int = 10,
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
        初始化种群:
        以初始直通微带骨架为基础，施加 1~3 次随机生长与微调变异，保证初始多样性
        """
        population: List[Individual] = []
        base_skeleton = create_initial_skeleton()
        
        # 个体 0 保持纯骨架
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
        """锦标赛选择: 随机选取 k 个个体，返回适应度最高者"""
        selected = random.sample(population, k)
        selected.sort(key=lambda x: x.fitness)
        return selected[0]

    def evolve(self) -> Individual:
        """
        执行完整进化主循环
        """
        print("=" * 70)
        print("  开始执行电路图进化与自适应生长剪枝算法 (IEEE T-MTT 2026 复刻)")
        print(f"  种群规模: {self.pop_size} | 进化代数: {self.n_generations} | 精英保留: {self.elite_count}")
        print("=" * 70)

        start_time = time.time()
        
        # 1. 初始化种群
        print("\n[Step 1/3] 正在初始化种群并执行基线评估...")
        population = self.initialize_population()
        self.best_individual = copy.deepcopy(population[0])
        
        print(f"  初始化完成! 当前最优个体 TL数={self.best_individual.graph.get_component_count()} | "
              f"带内平均S11={self.best_individual.result.mean_s11_band:.2f} dB | 适应度={self.best_individual.fitness:.4f}")

        # 2. 世代迭代循环
        print("\n[Step 2/3] 开始世代进化循环...")
        for gen in range(1, self.n_generations + 1):
            gen_start = time.time()
            next_generation: List[Individual] = []

            # 精英保留 (Elitism)
            population.sort(key=lambda x: x.fitness)
            for elite_idx in range(self.elite_count):
                next_generation.append(copy.deepcopy(population[elite_idx]))

            # 繁殖与变异生成后代
            while len(next_generation) < self.pop_size:
                parent = self.tournament_selection(population, k=3)
                offspring_graph = copy.deepcopy(parent.graph)
                
                if random.random() < self.mutation_rate:
                    offspring_graph, _ = mutate_graph(offspring_graph, generation=gen, max_generations=self.n_generations)

                offspring = Individual(graph=offspring_graph)
                offspring.evaluate(self.simulator, run_id=f"g{gen}_{len(next_generation)}")
                next_generation.append(offspring)

            # 更新种群
            population = next_generation
            population.sort(key=lambda x: x.fitness)
            current_best = population[0]

            # 记录历史最优
            if current_best.fitness < self.best_individual.fitness:
                self.best_individual = copy.deepcopy(current_best)

            gen_time = time.time() - gen_start
            avg_fit = sum(ind.fitness for ind in population) / len(population)
            
            # 记录本代指标
            stat = {
                "gen": gen,
                "best_fitness": current_best.fitness,
                "avg_fitness": avg_fit,
                "best_s11_band": current_best.result.mean_s11_band,
                "best_tl_count": current_best.graph.get_component_count(),
                "time_sec": gen_time
            }
            self.history.append(stat)

            # 格式化打印当前代进展
            print(f"Gen {gen:02d}/{self.n_generations:02d} [{gen_time:4.1f}s] | "
                  f"Best Fit: {current_best.fitness:8.4f} | "
                  f"Avg Fit: {avg_fit:8.4f} | "
                  f"Mean S11: {current_best.result.mean_s11_band:6.2f} dB | "
                  f"Max S11: {current_best.result.max_s11_band:6.2f} dB | "
                  f"TL Count: {current_best.graph.get_component_count():2d}")

        total_time = time.time() - start_time
        print("\n" + "=" * 70)
        print(f"[Step 3/3] 进化完成! 总耗时: {total_time:.1f} 秒 (平均每代 {total_time/self.n_generations:.2f}s)")
        print(f"  全局最优个体: 适应度={self.best_individual.fitness:.4f}")
        print(f"  微带线数量: {self.best_individual.graph.get_component_count()} 根")
        print(f"  带内平均 S11: {self.best_individual.result.mean_s11_band:.2f} dB")
        print(f"  带内最大 S11: {self.best_individual.result.max_s11_band:.2f} dB")
        print(f"  带内平均 S21: {self.best_individual.result.mean_s21_band:.2f} dB")
        print("=" * 70)
        
        # 1. 严格清理旧结果文件，确保 results 目录永远只有最新一次训练的唯一成果
        clean_results_directory(self.save_dir)

        # 2. 导出最佳电路 ADS 网表
        best_netlist_path = os.path.join(self.save_dir, "best_evolved_circuit.net")
        netlist_text = self.simulator.translator.generate_sparam_netlist(self.best_individual.graph)
        with open(best_netlist_path, "w", encoding="utf-8") as f:
            f.write(netlist_text)
        print(f"\n最佳电路 ADS 网表已保存至:\n  {best_netlist_path}")

        # 3. 同步导出人类可读的最佳结果报告
        report_path = os.path.join(self.save_dir, "最优结果报告_请双击打开.txt")
        tl_details = []
        for c_id, c in self.best_individual.graph.components.items():
            if c.comp_type == 'TL':
                w = c.params.get('W', 0.0)
                l = c.params.get('L', 0.0)
                nets = self.best_individual.graph.comp_to_nets.get(c_id, [])
                tl_details.append(f"  * 元件 {c_id}: 线宽 W = {w:.3f} mm, 线长 L = {l:.3f} mm (两端连接节点: {nets})")

        report_content = f"""======================================================================
  IEEE T-MTT 2026 顶刊电路图进化技术 —— 功放匹配网络最佳优化报告
======================================================================
1. 优化目标: 2.4 GHz GaN 功放输出匹配网络 (带内 2.3 - 2.5 GHz)
2. 端口阻抗:
   - Port 1 (管子漏极端): {self.simulator.z_port1} 欧姆
   - Port 2 (射频输出端): {self.simulator.z_port2} 欧姆
3. 种群进化规模: {self.pop_size} 个体/代，迭代 {self.n_generations} 代
4. 综合适应度得分: {self.best_individual.fitness:.4f} (越小越优)

【最优电路物理结构与尺寸】
  * 微带线总数: {self.best_individual.graph.get_component_count()} 根
{chr(10).join(tl_details)}

【关键射频电性能 (2.3 - 2.5 GHz 目标频带)】
  * 带内平均反射系数 (Mean S11): {self.best_individual.result.mean_s11_band:.2f} dB
  * 带内最差频点反射 (Max S11):  {self.best_individual.result.max_s11_band:.2f} dB
  * 带内平均传输损耗 (Mean S21): {self.best_individual.result.mean_s21_band:.2f} dB
  * 拓扑复杂度惩罚项:           {self.best_individual.result.complexity_penalty:.6f}

对应 ADS 标准网表已保存在同目录下的: best_evolved_circuit.net
可以直接用记事本查看，或在 ADS 软件中通过 File -> Import -> Netlist 导入成微带原理图！
======================================================================
"""
        with open(report_path, "w", encoding="utf-8") as f:
            f.write(report_content)
        print(f"人类可读优化报告已保存至:\n  {report_path}")

        # 4. 自动生成 IEEE 顶刊方案 A 四合一全景分析图
        summary_img_path = os.path.join(self.save_dir, "优化结果全景分析图.png")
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
            print(f"[警告] 自动生成全景分析图失败: {e}")

        return self.best_individual


if __name__ == '__main__':
    # 快速演示运行 (12 个个体，10 代进化，约 15~20 秒)
    evolution = CircuitGraphEvolution(
        pop_size=12,
        n_generations=10,
        elite_count=2,
        mutation_rate=0.85
    )
    best = evolution.evolve()
