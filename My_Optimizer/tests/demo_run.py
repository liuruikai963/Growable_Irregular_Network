# -*- coding: utf-8 -*-
"""
One-Click Demo: Drain–RF–VDD 3-Port Circuit-Graph Evolution
一键运行：我的优化算法 (My_Optimizer) —— 三端口一体化偏置与匹配网络自动进化
"""
import sys
import os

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
    print("  My_Optimizer —— Drain–RF–VDD 三端口一体化微带网络全自动进化引擎")
    print(f"  目标阻抗: Z_target = {config.Z_TARGET} Ω -> 负载 Z_load = {config.Z_LOAD} Ω")
    print(f"  偏置供电: VDS = {config.VDS_VOLTAGE} V (物理微带直接馈电，淘汰理想电感)")
    print(f"  优化频段: {config.TARGET_BAND[0]} - {config.TARGET_BAND[1]} GHz (全局扫描 {config.F_START} - {config.F_STOP} GHz)")
    print(f"  进化规模: 种群 {config.POP_SIZE} 个体 | 代数 {config.N_GENERATIONS} 代 | 实时不变量硬约束检测")
    print("=" * 75)
    print()

    # 共轭匹配参考阻抗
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

    save_dir = os.path.join(CURRENT_DIR, "results", "baseline_sparam")
    os.makedirs(save_dir, exist_ok=True)
    from plotter import clean_results_directory
    clean_results_directory(save_dir)

    ga = CircuitGraphEvolution(
        simulator=simulator,
        pop_size=config.POP_SIZE,
        n_generations=config.N_GENERATIONS,
        elite_count=config.ELITE_COUNT,
        mutation_rate=config.MUTATION_RATE,
        n0_complexity=config.N0_COMPLEXITY,
        save_dir=save_dir
    )
    
    best_ind = ga.evolve()

    print("\n" + "=" * 75)
    print("  【三端口功放网络最终优化总结】")
    print(f"  * 最优拓扑: {best_ind.graph.name}")
    print(f"  * 包含微带元件: {best_ind.graph.get_component_count()} 根微带传输线 + 2 颗物理电容")
    print(f"  * 目标频带 (2.3-2.5 GHz):")
    print(f"      - 带内平均反射 (Mean S11): {best_ind.result.mean_s11_band:.2f} dB")
    print(f"      - 带内最差反射 (Max S11):  {best_ind.result.max_s11_band:.2f} dB")
    print(f"      - 带内平均插损 (Mean S21): {best_ind.result.mean_s21_band:.2f} dB")
    print(f"  * 综合适应度得分: {best_ind.fitness:.4f}")
    print("=" * 75)
    
    # 自动无缝衔接大信号 HB 连续功率扫描验证
    print("\n" + "=" * 75)
    print("  [一键闭环联动] S 参数进化已完成，正在自动执行 Cree CGH40010F 大信号 HB 全功率扫描...")
    print("=" * 75)
    from run_hb_evaluation import run_hb_evaluation
    run_hb_evaluation(target="baseline")

if __name__ == '__main__':
    run_demo()
