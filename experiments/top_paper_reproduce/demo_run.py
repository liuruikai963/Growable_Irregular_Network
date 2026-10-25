# -*- coding: utf-8 -*-
"""
One-Click Demo: Circuit-Graph Evolution for PA Matching Network
一键运行演示：IEEE T-MTT 2026 顶刊论文电路图进化技术路径复刻
'Automated Broadband Power Amplifier Design via Circuit-Graph Evolution and Layout-Aware Synthesis'
"""

import sys
import os

# 将核心算法模块 core 目录加入搜索路径
CURRENT_DIR = os.path.dirname(os.path.abspath(__file__))
CORE_DIR = os.path.join(CURRENT_DIR, "core")
if CORE_DIR not in sys.path:
    sys.path.insert(0, CORE_DIR)

import config
from evolutionary_search import CircuitGraphEvolution
from ads_simulator import ADSSimulator

if sys.stdout:
    try:
        sys.stdout.reconfigure(encoding='utf-8', errors='replace')
    except Exception:
        pass


def run_demo():
    print("=" * 75)
    print("  IEEE T-MTT 2026 顶刊电路图进化技术 —— 功放匹配网络自动生成与优化引擎")
    print(f"  目标阻抗: Z_target = {config.Z_TARGET} Ω -> 负载 Z_load = {config.Z_LOAD} Ω")
    print(f"  优化频段: {config.TARGET_BAND[0]} - {config.TARGET_BAND[1]} GHz (全局扫描 {config.F_START} - {config.F_STOP} GHz)")
    print(f"  进化规模: 种群规模 {config.POP_SIZE} 个体 | 迭代代数 {config.N_GENERATIONS} 代")
    print("=" * 75)
    print()

    # 自动计算晶体管漏极最佳共轭匹配参考阻抗: Z_ref = Z_target*
    z_port1_ref = complex(config.Z_TARGET.real, -config.Z_TARGET.imag)

    simulator = ADSSimulator(
        z_port1=z_port1_ref,
        z_port2=config.Z_LOAD,
        f_start_ghz=config.F_START,
        f_stop_ghz=config.F_STOP,
        f_step_ghz=config.F_STEP,
        target_band=config.TARGET_BAND,
        clean_temp=True
    )

    ga = CircuitGraphEvolution(
        simulator=simulator,
        pop_size=config.POP_SIZE,
        n_generations=config.N_GENERATIONS,
        elite_count=config.ELITE_COUNT,
        mutation_rate=config.MUTATION_RATE,
        n0_complexity=config.N0_COMPLEXITY
    )
    
    best_ind = ga.evolve()

    print("\n" + "=" * 75)
    print("  【GaN 功放匹配网络最终优化结果总结】")
    print(f"  * 最优电路拓扑结构: {best_ind.graph.name}")
    print(f"  * 包含微带元件数:   {best_ind.graph.get_component_count()} 根微带传输线")
    print(f"  * 目标频带 (2.3-2.5 GHz):")
    print(f"      - 带内平均反射 (Mean S11): {best_ind.result.mean_s11_band:.2f} dB")
    print(f"      - 带内最差反射 (Max S11):  {best_ind.result.max_s11_band:.2f} dB")
    print(f"      - 带内平均插损 (Mean S21): {best_ind.result.mean_s21_band:.2f} dB")
    print(f"  * 复杂度惩罚项:     {best_ind.result.complexity_penalty:.6f}")
    print(f"  * 综合适应度得分:   {best_ind.fitness:.4f}")
    print("=" * 75)
    
    # 防止双击运行时黑窗口直接闪退 (仅在交互式控制台下等待)
    try:
        if sys.stdin and sys.stdin.isatty():
            input("\n[提示] 程序运行完毕，按任意键或回车退出控制台...")
    except Exception:
        pass


if __name__ == '__main__':
    run_demo()
