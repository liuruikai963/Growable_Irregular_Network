# -*- coding: utf-8 -*-
"""
pipeline_launch.py —— 四重多尺度多物理协同设计流水线总控 (Four-Layer Co-Design Framework)
架构体系 (严格对标修改点 #81):
  Layer I: Output Graph Synthesis (输出漏极三端口图拓扑自适应生成) -> results/01_output_network/
  Layer II: Input Graph Synthesis & Pre-Equalization (输入栅极图拓扑生成与正斜率预加重) -> results/02_input_network/
  Layer III: Dual-Network CMA-ES Co-Optimization (双网高维 CMA-ES 非线性协同优化) -> results/03_joint_evaluation/
  Layer IV: Macro-Micro Co-Design & CSTL Electromagnetic Mapping (宏微协同流线重塑与 3D 全波终验) -> results/04_em_cstl_validation/

用法:
  python pipeline_launch.py                 # 整链按序运行 (缺哪层补哪层，已完成自动复用)
  python pipeline_launch.py --stage 1       # 运行 Layer I
  python pipeline_launch.py --force-all     # 强制从头完整重跑全部四重层级
"""

import os
import sys
import shutil
import subprocess
import argparse
import json
from datetime import datetime

CURRENT_DIR = os.path.dirname(os.path.abspath(__file__))


# ---------------------------------------------------------------------------
# 各阶段产物与 "已完成" 判定 (仅当产物真实存在且标记 DONE 判定为可复用)
# ---------------------------------------------------------------------------
def _stage1_done() -> bool:
    summary = os.path.join(CURRENT_DIR, "results", "01_output_network", "output_summary.json")
    net = os.path.join(CURRENT_DIR, "results", "01_output_network", "best_3port_circuit.net")
    if not (os.path.exists(summary) and os.path.exists(net)):
        return False
    try:
        import config
        with open(summary, "r", encoding="utf-8") as f:
            d = json.load(f)
        if d.get("state") != "DONE":
            return False
        # 严格检查频段一致性
        pts = d.get("point_details", [])
        if pts:
            f_min_c, f_max_c = config.TARGET_BAND
            if abs(pts[0].get("freq_ghz", 0.0) - f_min_c) > 0.01 or abs(pts[-1].get("freq_ghz", 0.0) - f_max_c) > 0.01:
                return False
        return True
    except Exception:
        return False


def _stage2_done() -> bool:
    summary = os.path.join(CURRENT_DIR, "results", "02_input_network", "input_summary.json")
    net1 = os.path.join(CURRENT_DIR, "results", "02_input_network", "best_input_circuit.net")
    net2 = os.path.join(CURRENT_DIR, "results", "02_input_network", "best_input_network.net")
    if not (os.path.exists(summary) and (os.path.exists(net1) or os.path.exists(net2))):
        return False
    try:
        import config
        with open(summary, "r", encoding="utf-8") as f:
            d = json.load(f)
        band = d.get("metadata", {}).get("target_band_ghz", [])
        if band and (abs(band[0] - config.TARGET_BAND[0]) > 0.01 or abs(band[1] - config.TARGET_BAND[1]) > 0.01):
            return False
        return True
    except Exception:
        return False


def _stage3_done() -> bool:
    summary = os.path.join(CURRENT_DIR, "results", "03_joint_evaluation", "joint_eval_summary.json")
    if not os.path.exists(summary):
        return False
    try:
        import config
        with open(summary, "r", encoding="utf-8") as f:
            d = json.load(f)
        freqs = d.get("freqs_ghz", [])
        if freqs and (abs(freqs[0] - config.TARGET_BAND[0]) > 0.01 or abs(freqs[-1] - config.TARGET_BAND[1]) > 0.01):
            return False
        return True
    except Exception:
        return False


def clean_runs_workspace(preserve_subdirs: list = None):
    """
    工作区前置重置逻辑 (Workspace Sanitation · 自动清除旧版本临时仿真缓存):
    在启动新版本训练或重跑时，自动清空 runs 目录下的旧临时网表 (.net)、数据包 (.net_data, .ds) 与临时碎片，
    保持仿真环境 100% 纯净，避免跨版本历史垃圾堆积。
    """
    runs_dir = os.path.join(CURRENT_DIR, "runs")
    if not os.path.exists(runs_dir):
        os.makedirs(runs_dir, exist_ok=True)
        return

    if preserve_subdirs is None:
        preserve_subdirs = ["hfss_workspace"]

    count_files = 0
    count_dirs = 0
    for item in os.listdir(runs_dir):
        if item in preserve_subdirs:
            continue
        p = os.path.join(runs_dir, item)
        try:
            if os.path.isdir(p):
                shutil.rmtree(p, ignore_errors=True)
                count_dirs += 1
            else:
                os.remove(p)
                count_files += 1
        except Exception:
            pass
    if count_files > 0 or count_dirs > 0:
        print(f"  [工作区重置] 已自动清空 runs 旧临时缓存: {count_files} 个文件, {count_dirs} 个临时数据目录。")


def _stage4_done() -> bool:
    summary = os.path.join(CURRENT_DIR, "results", "04_em_filleted_validation", "em_filleted_summary.json")
    s3p = os.path.join(CURRENT_DIR, "results", "04_em_filleted_validation", "Filleted_Stepped_3Port.s3p")
    if not (os.path.exists(summary) and os.path.exists(s3p)):
        return False
    try:
        import config
        with open(summary, "r", encoding="utf-8") as f:
            d = json.load(f)
        freqs = d.get("freqs_ghz", [])
        if freqs and (abs(freqs[0] - config.TARGET_BAND[0]) > 0.01 or abs(freqs[-1] - config.TARGET_BAND[1]) > 0.01):
            return False
        return True
    except Exception:
        return False


# 各层级执行脚本与产物描述 (严格遵循修改点 #81 四重协同架构 Layer I ~ IV)
STAGES = [
    {
        "n": 1,
        "name": "Layer I: Output Graph Synthesis (输出漏极三端口图拓扑自适应生成)",
        "script": "pipeline_stage1_output.py",
        "done": _stage1_done,
        "force": "--force-stage 1"
    },
    {
        "n": 2,
        "name": "Layer II: Input Graph Synthesis & Pre-Equalization (输入栅极图拓扑生成与正斜率预加重)",
        "script": "pipeline_stage2_input.py",
        "done": _stage2_done,
        "force": "--force-stage 2"
    },
    {
        "n": 3,
        "name": "Layer III: Dual-Network CMA-ES Co-Optimization (双网高维 CMA-ES 非线性协同优化)",
        "script": "pipeline_stage3_joint.py",
        "done": _stage3_done,
        "force": "--force-stage 3"
    },
    {
        "n": 4,
        "name": "Layer IV: Macro-Micro Co-Design & Filleted EM Mapping (宏微协同阶梯与倒圆角 3D 全波终验)",
        "script": "pipeline_stage4_em_filleted.py",
        "done": _stage4_done,
        "force": "--force-stage 4"
    },
]


def _run_script(stage: dict, extra_args: list):
    script = os.path.join(CURRENT_DIR, stage["script"])
    cmd = [sys.executable, "-u", script] + extra_args
    print(f"\n{datetime.now().strftime('%H:%M:%S')} >>> [阶段{stage['n']}] {stage['name']}")
    print(f"     命令: {' '.join(cmd)}", flush=True)
    env = dict(os.environ)
    env["PYTHONUNBUFFERED"] = "1"
    rc = subprocess.call(cmd, cwd=CURRENT_DIR, env=env)
    if rc != 0:
        print(f"[FATAL] 阶段{stage['n']} 退出码 {rc}, 流水线停滞。", flush=True)
        sys.exit(rc)
    print(f"{datetime.now().strftime('%H:%M:%S')} <<< 阶段{stage['n']} 完成", flush=True)


def _render_all_pipeline_structures():
    """自动化流水线收官: 刷新输出三端口、输入二端口出版级原理图与物理版图一体化图纸"""
    print("\n" + "=" * 78)
    print("  [电路结构自动可视化] 正在生成最新出版级原理图与物理版图 (View a/b)...")
    print("=" * 78)
    try:
        core_dir = os.path.join(CURRENT_DIR, "core")
        tools_dir = os.path.join(CURRENT_DIR, "tools")
        if core_dir not in sys.path:
            sys.path.insert(0, core_dir)
        if tools_dir not in sys.path:
            sys.path.insert(0, tools_dir)
        from circuit_schematic_renderer import CircuitSchematicRenderer
        renderer = CircuitSchematicRenderer(dpi=300)

        # 1. 渲染输出三端口
        out_net = os.path.abspath(os.path.join(CURRENT_DIR, "results", "01_output_network", "best_3port_circuit.net"))
        if os.path.exists(out_net):
            out_png = os.path.abspath(os.path.join(CURRENT_DIR, "results", "01_output_network", "best_output_3port_structure.png"))
            renderer.render_from_file(out_net, out_png)
            print(f"  * [输出三端口] 结构图已生成: {out_png}")

        # 2. 渲染输入三端口
        in_net = os.path.abspath(os.path.join(CURRENT_DIR, "results", "02_input_network", "best_input_circuit.net"))
        if not os.path.exists(in_net):
            in_net = os.path.abspath(os.path.join(CURRENT_DIR, "results", "02_input_network", "best_input_network.net"))
        if os.path.exists(in_net):
            in_png = os.path.abspath(os.path.join(CURRENT_DIR, "results", "02_input_network", "best_input_3port_structure.png"))
            renderer.render_from_file(in_net, in_png)
            print(f"  * [输入三端口] 结构图已生成: {in_png}")

        # 3. 渲染阶段三双网微调最优结构 (CMA-ES 协同微调后)
        joint_out_net = os.path.abspath(os.path.join(CURRENT_DIR, "results", "03_joint_evaluation", "best_joint_output_circuit.net"))
        joint_in_net = os.path.abspath(os.path.join(CURRENT_DIR, "results", "03_joint_evaluation", "best_joint_input_circuit.net"))
        if os.path.exists(joint_out_net):
            joint_out_png = os.path.abspath(os.path.join(CURRENT_DIR, "results", "03_joint_evaluation", "best_joint_output_3port_structure.png"))
            renderer.render_from_file(joint_out_net, joint_out_png)
            print(f"  * [阶段三微调后输出] 结构图已生成: {joint_out_png}")

        if os.path.exists(joint_in_net):
            joint_in_png = os.path.abspath(os.path.join(CURRENT_DIR, "results", "03_joint_evaluation", "best_joint_input_3port_structure.png"))
            renderer.render_from_file(joint_in_net, joint_in_png)
            print(f"  * [阶段三微调后输入] 结构图已生成: {joint_in_png}")

        if os.path.exists(joint_in_net) and os.path.exists(joint_out_net):
            joint_dual_png = os.path.abspath(os.path.join(CURRENT_DIR, "results", "03_joint_evaluation", "best_joint_dual_network_structure.png"))
            renderer.render_joint_dual_network(joint_in_net, joint_out_net, joint_dual_png)
            print(f"  ★ [阶段三双网同图全貌] 结构图已生成: {joint_dual_png}")

        # 4. 刷新 IEEE 三线对标大表与学术雷达图 (并自动同步到 paper_draft)
        from generate_benchmark_table_image import generate_all_benchmark_figures
        t_png, r_png = generate_all_benchmark_figures()
        paper_fig_dirs = [
            os.path.join(CURRENT_DIR, "..", "paper_draft", "figures"),
            os.path.join(CURRENT_DIR, "..", "paper_draft", "zh", "figures"),
            os.path.join(CURRENT_DIR, "..", "paper_draft", "en", "figures")
        ]
        for p_dir in paper_fig_dirs:
            if os.path.exists(p_dir):
                shutil.copyfile(t_png, os.path.join(p_dir, "fig9_benchmark_table.png"))
                shutil.copyfile(r_png, os.path.join(p_dir, "Fig10_Radar_Benchmark.png"))
        print(f"  * [权威对标大表] 已自动生成并同步至手稿: {t_png}")
        print(f"  * [综合对标雷达图] 已自动生成并同步至手稿: {r_png}")

        print("  [电路结构自动可视化] 双网原理图、物理版图与全套学术对标图纸更新完毕。")
    except Exception as e:
        print(f"  [警告] 自动渲染流水线结构图遇到轻微异常: {e}")


def main():
    ap = argparse.ArgumentParser(description="My_Optimizer 四阶段一键全闭环流水线")
    ap.add_argument("--stage", type=int, default=None,
                    help="只跑指定阶段 (1=输出演化, 2=输入演化, 3=双网合体评估, 4=EM-CSTL全波闭环)")
    ap.add_argument("--force-stage", type=int, default=None,
                    help="强制重跑指定阶段 (无视已完成标记)")
    ap.add_argument("--force-all", action="store_true",
                    help="强制从头完整重跑全部四阶段 (1->2->3->4，无视旧产物)")
    ap.add_argument("--clean-runs", action="store_true", default=True,
                    help="自动清空 runs 历史仿真临时缓存 (默认自动开启)")
    ap.add_argument("--skip-target-guard", action="store_true",
                    help="跳过目标真值前置校验 (仅调试用)")
    ap.add_argument("--version", default=None,
                    help="显式指定本轮运行的版本号 (缺省自动自增)")
    args = ap.parse_args()

    banner = f"""
{'='*78}
  My_Optimizer — 四阶段一体化流水线 (自动化就地覆盖与全链路版本留痕)
  ① 输出三端口联合演化 → ② 输入二端口自生长 → ③ 双网合体真实HB终验 → ④ EM-CSTL全波闭环
  启动时间: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')} (GMT+8)
{'='*78}"""
    print(banner, flush=True)

    # 自动重置与清理 runs 历史临时缓存
    if args.clean_runs or args.force_all:
        clean_runs_workspace()

    # 目标真值前置守卫
    if not args.skip_target_guard:
        try:
            core_dir = os.path.join(CURRENT_DIR, "core")
            if core_dir not in sys.path:
                sys.path.insert(0, core_dir)
            from target_guard import ensure_target
            ensure_target()
        except Exception as e:
            print(f"[FATAL] 目标真值守卫校验未通过: {e}")
            sys.exit(1)

    # 阶段过滤与执行
    for s in STAGES:
        n = s["n"]
        if args.stage is not None and args.stage != n:
            continue

        force = args.force_all or (args.force_stage == n)
        if not force and s["done"]():
            print(f"\n>>> [阶段{n}] {s['name']} —— 产物已完备，自动复用 (使用 {s['force']} 可强制重跑)")
            continue

        extra = []
        if args.version:
            extra.extend(["--version", args.version])

        _run_script(s, extra)

    # 全链路可视化与对标大表刷新
    _render_all_pipeline_structures()

    print("\n" + "=" * 78)
    print("  ★ My_Optimizer 阶段流水线执行完毕！所有结果已就地更新，无任何冗余累积。")
    print("=" * 78)


if __name__ == "__main__":
    main()