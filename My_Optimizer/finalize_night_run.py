# -*- coding: utf-8 -*-
"""
finalize_night_run.py —— 夜间自主优化收官汇总与联合验证脚本 (02:35 AM 收官)
1. 提取输入演化最优个体，落盘 results/input_network/best_input_network.net
2. 自动渲染输入与输出电路的出版级 300 DPI 原理图与物理版图 (View a/b)
3. 运行阶段三真实双网大信号 HB 联合终验 (1.8 / 2.25 / 2.7 / 3.15 / 3.6 GHz)
4. 生成 IEEE Transactions 官方标准三线表高清对标图片 (benchmark_table_latest.png)
5. 复制全部核心成果图纸到 Artifacts 目录
"""

import os
import sys
import pickle
import json
import shutil

CURRENT_DIR = os.path.dirname(os.path.abspath(__file__))
CORE_DIR = os.path.join(CURRENT_DIR, "core")
if CORE_DIR not in sys.path:
    sys.path.insert(0, CORE_DIR)

from run_input_evolution import InputIndividual
from ads_translator import ADSNetlistTranslator
from circuit_schematic_renderer import CircuitSchematicRenderer
from run_dual_network_joint_eval import run_dual_network_joint_eval
from generate_benchmark_table_image import generate_benchmark_table_image

def main():
    print("=" * 80)
    print("  夜间自主闭环优化终极收官管线 (02:35 AM)")
    print("=" * 80)

    # 1. 提取最优输入网络
    pkl_path = os.path.join(CURRENT_DIR, "results", "input_network", "checkpoints", "input_resume_state.pkl")
    with open(pkl_path, "rb") as f:
        data = pickle.load(f)
    best_ind = data['best_ind']
    best_gen = data.get('gen', 10)

    input_net_path = os.path.join(CURRENT_DIR, "results", "input_network", "best_input_network.net")
    net_content = ADSNetlistTranslator().generate_sparam_netlist(best_ind.graph)
    with open(input_net_path, "w", encoding="utf-8") as f:
        f.write(net_content)
    print(f"  [1/5] 最优输入网络网表已导出: {input_net_path}")
    print(f"        TL数: {best_ind.graph.get_component_count()} | S11: {best_ind.result.mean_s11_band:.2f}dB | S21: {best_ind.result.mean_s21_band:.2f}dB | CV: {best_ind.constraint_violation:.4f}")

    # 2. 渲染电路结构图纸 (300 DPI)
    renderer = CircuitSchematicRenderer(dpi=300)
    
    # 渲染输入二端口
    input_png = os.path.join(CURRENT_DIR, "results", "input_network", "最优输入二端口电路结构图.png")
    renderer.render_from_file(input_net_path, input_png, generation_info=f"自适应生长最优收敛个体 (TL数={best_ind.graph.get_component_count()}, S11={best_ind.result.mean_s11_band:.2f}dB, S21={best_ind.result.mean_s21_band:.2f}dB)")
    print(f"  [2/5] 最优输入二端口电路结构图已生成: {input_png}")

    # 渲染输出三端口
    output_net_path = os.path.join(CURRENT_DIR, "results", "proposed_dual_fidelity", "best_3port_circuit.net")
    output_png = os.path.join(CURRENT_DIR, "results", "proposed_dual_fidelity", "最优输出三端口电路结构图.png")
    renderer.render_from_file(output_net_path, output_png, generation_info="4节单调Chebyshev阻抗变换+全频平衡偏置+谐波调谐")
    print(f"        最优输出三端口电路结构图已生成: {output_png}")

    # 3. 运行阶段三真实双网大信号联合 HB 评估
    print("\n  [3/5] 启动阶段三: 双网合体 5 黄金频点真实大信号 HB 联合终验...")
    joint_summary = run_dual_network_joint_eval(
        input_net_path=input_net_path,
        output_net_path=output_net_path,
        freqs_ghz=(1.8, 2.25, 2.7, 3.15, 3.6),
        rf_freq_ghz=2.7
    )

    # 4. 生成 IEEE Transactions 论文三线表高清图片
    print("\n  [4/5] 生成 IEEE Transactions 标准三线表高清对标图片...")
    bench_png = os.path.join(CURRENT_DIR, "results", "benchmark_table_latest.png")
    generate_benchmark_table_image(save_path=bench_png)
    print(f"        对标大表已生成: {bench_png}")

    # 5. 同步至 Artifacts 目录
    artifact_dir = r"C:\Users\27277\.gemini\antigravity\brain\579df1d7-555f-4006-97e3-3b824b91399d"
    if os.path.exists(artifact_dir):
        shutil.copy2(bench_png, os.path.join(artifact_dir, "benchmark_table_latest.png"))
        shutil.copy2(output_png, os.path.join(artifact_dir, "best_output_3port_structure_latest.png"))
        shutil.copy2(input_png, os.path.join(artifact_dir, "best_input_2port_structure_latest.png"))
        print(f"  [5/5] 成果图纸已同步至 Artifacts 目录: {artifact_dir}")

    print("\n" + "=" * 80)
    print("  夜间收官管线全部顺利执行完毕!")
    print("=" * 80)

if __name__ == '__main__':
    main()
