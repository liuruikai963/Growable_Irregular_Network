# -*- coding: utf-8 -*-
"""
run_full_pipeline.py —— 三阶段一键闭环流水线总入口
口径: 先输出匹配 (阶段一) → 再输入匹配 (阶段二) → 最后双网合体真实大信号联合评估 (阶段三)。
整条链路环环相扣，支持一键跑完，也可单独跑某一阶段，并完全支持自适应版本号与就地原子覆盖。

阶段一 (输出): pipeline_stage1_output.py
  输出三端口 (漏极–射频–VDD) 自适应联合演化，产出 results/01_output_network/best_3port_circuit.net。
阶段二 (输入): pipeline_stage2_input.py
  在冻结真实输出网络基础上，定向演化真实输入二端口，产出 results/02_input_network/best_input_network.net。
阶段三 (合体): pipeline_stage3_joint.py
  真实输入 + 管芯 + 真实输出同时在场，大信号 HB 联合评估，刷新 results/03_joint_evaluation/ 及论文对标大表。

用法:
  python pipeline_launch.py                 # 整链按序运行 (缺哪段补哪段，已完成自动复用)
  python pipeline_launch.py --stage 3       # 只跑阶段三
  python pipeline_launch.py --force-stage 1 # 强制重跑阶段一
  python pipeline_launch.py --force-all     # 强制从头完整重跑全部三阶段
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
        with open(summary, "r", encoding="utf-8") as f:
            return json.load(f).get("state") == "DONE"
    except Exception:
        return False


def _stage2_done() -> bool:
    summary = os.path.join(CURRENT_DIR, "results", "02_input_network", "input_summary.json")
    net = os.path.join(CURRENT_DIR, "results", "02_input_network", "best_input_network.net")
    return os.path.exists(summary) and os.path.exists(net)


def _stage3_done() -> bool:
    summary = os.path.join(CURRENT_DIR, "results", "03_joint_evaluation", "joint_eval_summary.json")
    return os.path.exists(summary)


def _stage4_done() -> bool:
    summary = os.path.join(CURRENT_DIR, "results", "04_em_cstl_validation", "em_cstl_summary.json")
    s3p = os.path.join(CURRENT_DIR, "results", "04_em_cstl_validation", "Proposed_CSTL_3Port.s3p")
    return os.path.exists(summary) and os.path.exists(s3p)


# 各阶段执行脚本与产物描述
STAGES = [
    {
        "n": 1,
        "name": "输出三端口自适应联合演化 (主干/偏置/支节同图同评)",
        "script": "pipeline_stage1_output.py",
        "done": _stage1_done,
        "force": "--force-stage 1"
    },
    {
        "n": 2,
        "name": "输入二端口物理失配自生长 (极速连续收敛)",
        "script": "pipeline_stage2_input.py",
        "done": _stage2_done,
        "force": "--force-stage 2"
    },
    {
        "n": 3,
        "name": "双网合体真实 HB 联合评估与对标大表刷新",
        "script": "pipeline_stage3_joint.py",
        "done": _stage3_done,
        "force": "--force-stage 3"
    },
    {
        "n": 4,
        "name": "EM-CSTL 宏微协同转化 + HFSS 3D 全波与 ADS 大信号终极闭环",
        "script": "pipeline_stage4_em_cstl.py",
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
        out_net = os.path.join(CURRENT_DIR, "results", "01_output_network", "best_3port_circuit.net")
        if os.path.exists(out_net):
            out_png = os.path.join(CURRENT_DIR, "results", "01_output_network", "best_output_3port_structure.png")
            renderer.render_from_file(out_net, out_png)
            print(f"  * [输出三端口] 结构图已生成: {out_png}")

        # 2. 渲染输入三端口
        in_net = os.path.join(CURRENT_DIR, "results", "02_input_network", "best_input_circuit.net")
        if not os.path.exists(in_net):
            in_net = os.path.join(CURRENT_DIR, "results", "02_input_network", "best_input_network.net")
        if os.path.exists(in_net):
            in_png = os.path.join(CURRENT_DIR, "results", "02_input_network", "best_input_3port_structure.png")
            renderer.render_from_file(in_net, in_png)
            # 同步更新兼容镜像
            legacy_png = os.path.join(CURRENT_DIR, "results", "02_input_network", "best_input_2port_structure.png")
            renderer.render_from_file(in_net, legacy_png)
            print(f"  * [输入三端口] 结构图已生成: {in_png}")

        # 3. 刷新 IEEE 三线对标大表与学术雷达图 (并自动同步到 paper_draft)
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