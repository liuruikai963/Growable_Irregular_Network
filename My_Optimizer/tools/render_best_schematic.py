# -*- coding: utf-8 -*-
"""
Render Best Circuit Schematic Script (一键渲染最优电路原理图与版图结构)
项目负责人: 柳锐凯
功能定位:
  读取最新演化最优网表 (best_3port_circuit.net)，自动生成出版级原理图与物理版图高清图。
"""

import os
import sys
import shutil
import argparse

# 确保核心模块路径正确加入
tools_dir = os.path.dirname(os.path.abspath(__file__))
current_dir = os.path.dirname(tools_dir)
core_dir = os.path.join(current_dir, "core")
if current_dir not in sys.path:
    sys.path.insert(0, current_dir)
if core_dir not in sys.path:
    sys.path.insert(0, core_dir)

from circuit_schematic_renderer import CircuitSchematicRenderer


def main():
    parser = argparse.ArgumentParser(description="一键渲染微带电路原理图与物理版图结构图")
    parser.add_argument("--netlist", type=str, default=None, help="目标 .net 网表文件路径")
    parser.add_argument("--output", type=str, default=None, help="输出结构图 .png 保存路径")
    args = parser.parse_args()

    default_netlist = os.path.join(current_dir, "results", "proposed_dual_fidelity", "best_3port_circuit.net")
    default_output = os.path.join(current_dir, "results", "proposed_dual_fidelity", "最优电路结构原理图.png")

    netlist_path = os.path.abspath(args.netlist) if args.netlist else default_netlist
    output_path = os.path.abspath(args.output) if args.output else default_output

    if not os.path.exists(netlist_path):
        print(f"[错误] 未找到指定的网表文件: {netlist_path}")
        sys.exit(1)

    print("=" * 80)
    print("  [电路结构图渲染器] 正在解析网表并生成出版级原理图与物理版图...")
    print(f"  * 输入网表: {netlist_path}")
    print(f"  * 输出目标: {output_path}")
    print("=" * 80)

    renderer = CircuitSchematicRenderer(dpi=300)
    saved_file = renderer.render_from_file(netlist_path, output_path)

    # 同步复制到当前会话 Artifact 目录 (以便对话中直接预览)
    artifact_dir = r"C:\Users\27277\.gemini\antigravity\brain\c6bc8204-3887-421e-97a2-51196bce258d"
    if os.path.exists(artifact_dir):
        artifact_copy = os.path.join(artifact_dir, "最优电路结构原理图.png")
        shutil.copyfile(saved_file, artifact_copy)
        print(f"  * 已同步至会话预览: {artifact_copy}")

    print(f"\n[成功] 最优电路结构图已成功生成: {saved_file}")
    print("=" * 80)


if __name__ == "__main__":
    main()
