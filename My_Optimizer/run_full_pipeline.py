# -*- coding: utf-8 -*-
"""
run_full_pipeline.py —— 三阶段一键流水线总入口 (版本十一 #13)

口径: 先输出匹配 → 再输入匹配 → 最后双网合体真实大信号联合评估。整条链路环环相扣,
可一键跑完, 也可单独跑某一阶段, 支持断点续跑复用既有产物。

阶段一 (输出):  run_directed_graph_growth.py
  输出三端口(漏极–射频–VDD)物理失配定向自生长 (束搜索规划), 产出 best_3port_circuit.net。
阶段二 (输入):  run_directed_input_growth.py
  冻结真实输出网络基础上, 演化真实输入二端口(源–栅 + 栅偏置 λ/4), 产出 best_input_network.net。
阶段三 (合体):  run_dual_network_joint_eval.py
  真实输入 + 管芯 + 真实输出同时在场, 三频点大信号 HB 联合评估, 得到最终真实口径 PAE/Pout。

用法:
  python run_full_pipeline.py                 # 整链按序跑(缺哪段补哪段, 已完成自动复用)
  python run_full_pipeline.py --stage 3       # 只跑阶段三
  python run_full_pipeline.py --force-stage 1 # 强制重跑阶段一
"""

import os
import sys
import subprocess
import argparse
import json
from datetime import datetime

CURRENT_DIR = os.path.dirname(os.path.abspath(__file__))


# ---------------------------------------------------------------------------
# 各阶段产物与 "已完成" 判定 (仅当产物真实存在且进度标记 DONE 判定为可复用)
# ---------------------------------------------------------------------------
def _stage1_done() -> bool:
    progress = os.path.join(CURRENT_DIR, "results", "proposed_dual_fidelity", "checkpoints", "progress.json")
    net = os.path.join(CURRENT_DIR, "results", "proposed_dual_fidelity", "best_3port_circuit.net")
    if not (os.path.exists(progress) and os.path.exists(net)):
        return False
    try:
        with open(progress, "r", encoding="utf-8") as f:
            return json.load(f).get("state") == "DONE"
    except Exception:
        return False


def _stage2_done() -> bool:
    summary = os.path.join(CURRENT_DIR, "results", "input_network", "input_network_summary.json")
    net = os.path.join(CURRENT_DIR, "results", "input_network", "best_input_network.net")
    return os.path.exists(summary) and os.path.exists(net)


def _stage3_done() -> bool:
    summary = os.path.join(CURRENT_DIR, "results", "dual_network_joint", "joint_eval_summary.json")
    return os.path.exists(summary)


# 各阶段执行脚本与产物描述
STAGES = [
    {"n": 1, "name": "输出三端口定向图自适应生长 (束搜索规划)", "script": "run_directed_graph_growth.py",
     "done": _stage1_done, "force": "--force-stage 1"},
    {"n": 2, "name": "输入二端口确定性自生长 (极速连续收敛)", "script": "run_directed_input_growth.py",
     "done": _stage2_done, "force": "--force-stage 2"},
    {"n": 3, "name": "双网合体真实 HB 联合评估", "script": "run_dual_network_joint_eval.py",
     "done": _stage3_done, "force": "--force-stage 3"},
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
    """自动化流水线收官: 一键自动渲染输出三端口与输入二端口出版级拓扑与物理版图"""
    print("\n" + "=" * 78)
    print("  [电路结构自动可视化] 正在生成最新出版级原理图与物理版图 (View a/b)...")
    print("=" * 78)
    try:
        core_dir = os.path.join(CURRENT_DIR, "core")
        if core_dir not in sys.path:
            sys.path.insert(0, core_dir)
        from circuit_schematic_renderer import CircuitSchematicRenderer
        renderer = CircuitSchematicRenderer(dpi=300)

        # 1. 渲染输出三端口
        out_net = os.path.join(CURRENT_DIR, "results", "proposed_dual_fidelity", "best_3port_circuit.net")
        if os.path.exists(out_net):
            out_png = os.path.join(CURRENT_DIR, "results", "proposed_dual_fidelity", "最优输出三端口电路结构图.png")
            renderer.render_from_file(out_net, out_png)
            print(f"  * [输出三端口] 结构图已生成: {out_png}")

        # 2. 渲染输入二端口
        in_net = os.path.join(CURRENT_DIR, "results", "input_network", "best_input_network.net")
        if os.path.exists(in_net):
            in_png = os.path.join(CURRENT_DIR, "results", "input_network", "最优输入二端口电路结构图.png")
            renderer.render_from_file(in_net, in_png)
            print(f"  * [输入二端口] 结构图已生成: {in_png}")

        print("  [电路结构自动可视化] 双网原理图与物理版图一体化图纸更新完毕。")
    except Exception as e:
        print(f"  [警告] 自动渲染流水线结构图遇到轻微异常: {e}")


def main():
    ap = argparse.ArgumentParser(description="My_Optimizer 三阶段一键流水线 (#13)")
    ap.add_argument("--stage", type=int, default=None,
                    help="只跑指定阶段 (1=输出演化, 2=输入演化, 3=双网合体评估)")
    ap.add_argument("--force-stage", type=int, default=None,
                    help="强制重跑指定阶段 (无视已完成标记)")
    ap.add_argument("--force-all", action="store_true",
                    help="强制从头完整重跑全部三阶段 (1->2->3，无视旧产物)")
    ap.add_argument("--resume", action="store_true",
                    help="演化阶段传入 --resume (从断点续跑, 默认仅对未完成阶段自动续跑)")
    args = ap.parse_args()

    banner = f"""
{'='*78}
  我的优化器 — 三阶段一体化流水线
  ① 输出三端口主演化(理想输入) → ② 输入二端口演化(真实输出底座) → ③ 双网合体真实HB联合评估
  启动时间: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')} (GMT+8)
{'='*78}"""
    print(banner, flush=True)

    # 确定本次要跑的阶段序列
    if args.stage is not None:
        seq = [s for s in STAGES if s["n"] == args.stage]
        if not seq:
            print(f"[FATAL] 无效阶段号: {args.stage} (可选 1/2/3)")
            sys.exit(2)
    else:
        seq = list(STAGES)

    for stage in seq:
        forced = (args.force_stage == stage["n"]) or args.force_all
        already = stage["done"]()
        if already and not forced:
            print(f"[阶段{stage['n']}] 已完成产物在场, 复用跳过。 (用 --force-stage {stage['n']} 或 --force-all 强制重跑)")
            continue
        extra = []
        if args.resume and stage["n"] in (1, 2):
            extra.append("--resume")
        _run_script(stage, extra)

    # 流水线执行完毕后自动触发双网结构图渲染
    _render_all_pipeline_structures()

    # 自动刷新最新 IEEE Transactions 对标大表高清图片
    try:
        from generate_benchmark_table_image import generate_benchmark_table_image
        table_path = generate_benchmark_table_image()
        print(f"  [对标大表] 最新 IEEE 三线表已自动刷新: {table_path}")
    except Exception as e:
        print(f"  [警告] 自动生成对标大表跳过: {e}")

    print("\n" + "=" * 78)
    print("  三阶段流水线执行完毕。")
    joint_summary = os.path.join(CURRENT_DIR, "results", "dual_network_joint", "joint_eval_summary.json")
    if os.path.exists(joint_summary):
        print(f"  最终结果见: {joint_summary}")
        print(f"          与  results/dual_network_joint/joint_eval_report.txt")
    print("=" * 78, flush=True)



if __name__ == '__main__':
    main()