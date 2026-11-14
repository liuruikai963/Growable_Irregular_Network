# -*- coding: utf-8 -*-
"""
run_ablation_experiments.py —— 单变量严格受控消融实验总控流水线
对比 5 大实验组 (Group A 基准组 + Group 1~4 单变量对照组):
  Group A: 当前全套物理引导方案 (基准已锁定并归档)
  Group 1: 仅变动二次谐波 2f0 定锚 (ABLATION_ANCHOR_MODE = 'harmonic_2f')
  Group 2: 仅变动单节偏移线 (ABLATION_PRE_SECTIONS = 1)
  Group 3: 仅变动 10.16 历史短偏置线 (ABLATION_BIAS_MODE = 'short_1016')
  Group 4: 仅变动放开工艺与几何约束 (ABLATION_FREE_CONSTRAINTS = True, W<=14.5mm, 阶梯<=6)

每个组独立运行完整四个阶段 (Stage 1 -> Stage 2 -> Stage 3 -> Stage 4 HFSS 全波 + ADS 大信号 HB)，
结果独立归档至 results/ablation_experiments/{group_dir}/，不污染主干，不偷懒，全自动跑通并汇总对比。
"""

import os
import sys
import time
import json
import shutil
import subprocess
from datetime import datetime
from typing import Dict, Any, List

CURRENT_DIR = os.path.dirname(os.path.abspath(__file__))
CONFIG_PATH = os.path.join(CURRENT_DIR, "config.py")
ABLATION_DIR = os.path.join(CURRENT_DIR, "results", "ablation_experiments")
os.makedirs(ABLATION_DIR, exist_ok=True)

EXPERIMENT_GROUPS = [
    {
        "id": "group_1_harmonic_anchor",
        "name": "实验一: 二次谐波反解定锚 (单变量: 2f0 反解 vs 基波 λg/4)",
        "anchor_mode": "harmonic_2f",
        "pre_sections": 2,
        "bias_mode": "lambda_4",
        "free_constraints": False
    },
    {
        "id": "group_2_single_pre_section",
        "name": "实验二: 单节偏移线 (单变量: 单节单一微带 vs 2节等Q阶梯)",
        "anchor_mode": "fundamental",
        "pre_sections": 1,
        "bias_mode": "lambda_4",
        "free_constraints": False
    },
    {
        "id": "group_3_short_bias_1016",
        "name": "实验三: 10.16历史短偏置线 (单变量: 3.94mm短线 vs λg/4长扼流)",
        "anchor_mode": "fundamental",
        "pre_sections": 2,
        "bias_mode": "short_1016",
        "free_constraints": False
    },
    {
        "id": "group_4_free_constraints",
        "name": "实验四: 放开工艺与主干约束 (单变量: W<=14.5mm/阶梯<=6 vs W<=8mm/阶梯<=4)",
        "anchor_mode": "fundamental",
        "pre_sections": 2,
        "bias_mode": "lambda_4",
        "free_constraints": True
    }
]


def update_config_ablation_vars(anchor_mode: str, pre_sections: int, bias_mode: str, free_constraints: bool):
    """原子化更新 config.py 中的 4 大消融控制变量"""
    with open(CONFIG_PATH, "r", encoding="utf-8") as f:
        lines = f.readlines()

    new_lines = []
    for line in lines:
        if line.startswith("ABLATION_ANCHOR_MODE"):
            new_lines.append(f'ABLATION_ANCHOR_MODE = "{anchor_mode}"  # 消融控制\n')
        elif line.startswith("ABLATION_PRE_SECTIONS"):
            new_lines.append(f'ABLATION_PRE_SECTIONS = {pre_sections}             # 消融控制\n')
        elif line.startswith("ABLATION_BIAS_MODE"):
            new_lines.append(f'ABLATION_BIAS_MODE = "{bias_mode}"       # 消融控制\n')
        elif line.startswith("ABLATION_FREE_CONSTRAINTS"):
            new_lines.append(f'ABLATION_FREE_CONSTRAINTS = {free_constraints}     # 消融控制\n')
        else:
            new_lines.append(line)

    with open(CONFIG_PATH, "w", encoding="utf-8") as f:
        f.writelines(new_lines)
    print(f"  [配置已更新] anchor={anchor_mode}, pre_sec={pre_sections}, bias={bias_mode}, free_drc={free_constraints}")


def clean_transient_workspace():
    """清理中间阶段产物，防止上一轮缓存干扰"""
    runs_dir = os.path.join(CURRENT_DIR, "runs")
    if os.path.exists(runs_dir):
        for f in os.listdir(runs_dir):
            if f.endswith((".net", ".sp", ".log", ".txt", ".s2p", ".s3p", ".raw", ".ds")):
                try:
                    os.remove(os.path.join(runs_dir, f))
                except Exception:
                    pass

    # 清理阶段 1、2、3 摘要与网表，确保必须重新执行
    targets_to_clean = [
        os.path.join(CURRENT_DIR, "results", "01_output_network", "output_summary.json"),
        os.path.join(CURRENT_DIR, "results", "02_input_network", "input_summary.json"),
        os.path.join(CURRENT_DIR, "results", "03_joint_evaluation", "joint_eval_summary.json"),
        os.path.join(CURRENT_DIR, "results", "01_output_network", "best_3port_circuit.net"),
        os.path.join(CURRENT_DIR, "results", "02_input_network", "best_input_circuit.net"),
        os.path.join(CURRENT_DIR, "results", "03_joint_evaluation", "best_joint_input_circuit.net"),
        os.path.join(CURRENT_DIR, "results", "03_joint_evaluation", "best_joint_output_circuit.net")
    ]
    for sp in targets_to_clean:
        if os.path.exists(sp):
            try:
                os.remove(sp)
            except Exception:
                pass


def run_cmd(cmd_list: List[str], log_path: str) -> bool:
    """运行子进程并实时落盘日志"""
    print(f"    执行命令: {' '.join(cmd_list)}")
    with open(log_path, "a", encoding="utf-8") as log_file:
        log_file.write(f"\n{'='*60}\nCMD: {' '.join(cmd_list)}\nSTART: {datetime.now()}\n{'='*60}\n")
        proc = subprocess.Popen(
            cmd_list,
            cwd=CURRENT_DIR,
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
            text=True,
            encoding="utf-8",
            errors="replace"
        )
        for line in proc.stdout:
            sys.stdout.write(line)
            sys.stdout.flush()
            log_file.write(line)
            log_file.flush()
        proc.wait()
        log_file.write(f"\nEXIT CODE: {proc.returncode}\nEND: {datetime.now()}\n")
        return proc.returncode == 0


def copy_stage_results(target_group_dir: str):
    """将 Stage 1, 2, 3 产物完整备份到目标实验组目录"""
    os.makedirs(target_group_dir, exist_ok=True)
    for stage_sub in ["01_output_network", "02_input_network", "03_joint_evaluation"]:
        src = os.path.join(CURRENT_DIR, "results", stage_sub)
        dst = os.path.join(target_group_dir, stage_sub)
        if os.path.exists(src):
            if os.path.exists(dst):
                shutil.rmtree(dst)
            shutil.copytree(src, dst)
            print(f"    [备份归档] {stage_sub} -> {dst}")


def extract_group_metrics(group_dir: str) -> Dict[str, Any]:
    """提取该组 Stage 4 的关键指标"""
    stage4_summary = os.path.join(group_dir, "04_em_filleted_validation", "em_filleted_summary.json")
    if not os.path.exists(stage4_summary):
        return {"status": "FAILED", "error": "em_filleted_summary.json not found"}

    try:
        with open(stage4_summary, "r", encoding="utf-8") as f:
            d = json.load(f)

        ablation = d.get("ablation_comparison", {})
        filleted = ablation.get("filleted_stepped", {})
        stepped = ablation.get("stepped_rectangular", {})
        results_pts = d.get("results", [])

        pts_summary = []
        for p in results_pts:
            pts_summary.append({
                "freq_ghz": p.get("freq_ghz"),
                "pae_filleted": p.get("pae_filleted"),
                "pout_filleted": p.get("pout_filleted"),
                "gain_filleted": p.get("gain_filleted"),
                "gain_ss_filleted": p.get("gain_ss_filleted"),
                "pae_stepped": p.get("pae_stepped"),
                "pout_stepped": p.get("pout_stepped")
            })

        return {
            "status": "SUCCESS",
            "pae_mean": filleted.get("pae_mean"),
            "pae_min": filleted.get("pae_min"),
            "pout_min": filleted.get("pout_min"),
            "s21_mean_db": filleted.get("mean_s21_db"),
            "s11_mean_db": filleted.get("mean_s11_db"),
            "stepped_pae_mean": stepped.get("pae_mean"),
            "stepped_pae_min": stepped.get("pae_min"),
            "points": pts_summary,
            "elapsed_sec": d.get("elapsed_sec")
        }
    except Exception as e:
        return {"status": "FAILED", "error": str(e)}


def main():
    print(f"\n{'='*75}")
    print("★ 启动消融实验总控流水线 (Strict Single-Variable Ablation Experiment Suite)")
    print(f"时间: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}")
    print(f"{'='*75}\n")

    py_exe = sys.executable

    all_metrics = {}

    # 1. 检查并记录 Group A (基准组) 指标
    group_a_dir = os.path.join(ABLATION_DIR, "group_A_baseline")
    if os.path.exists(group_a_dir):
        print("--> 提取 Group A 基准组已完成指标...")
        all_metrics["group_A_baseline"] = extract_group_metrics(group_a_dir)
        all_metrics["group_A_baseline"]["name"] = "基准组: 当前物理引导两节等Q方案 (全套基准)"
        all_metrics["group_A_baseline"]["params"] = {
            "anchor_mode": "fundamental",
            "pre_sections": 2,
            "bias_mode": "lambda_4",
            "free_constraints": False
        }
        print(f"    Group A: 均值PAE={all_metrics['group_A_baseline'].get('pae_mean')}% | 最差PAE={all_metrics['group_A_baseline'].get('pae_min')}%\n")
    else:
        print("[警告] Group A 基准目录不存在，请先确保基准组已归档！")

    # 2. 依次执行 Group 1 ~ Group 4
    for grp in EXPERIMENT_GROUPS:
        grp_id = grp["id"]
        grp_name = grp["name"]
        grp_dir = os.path.join(ABLATION_DIR, grp_id)
        os.makedirs(grp_dir, exist_ok=True)
        log_path = os.path.join(grp_dir, f"{grp_id}_run.log")

        # 检查是否已成功完成并有效，若已完成则直接复用
        existing_res = extract_group_metrics(grp_dir)
        if existing_res.get("status") == "SUCCESS":
            print(f"--> [复用已完成组] {grp_name} ({grp_id}) 已有完整有效四阶段成果，直接纳入汇总。")
            existing_res["name"] = grp_name
            existing_res["params"] = {
                "anchor_mode": grp["anchor_mode"],
                "pre_sections": grp["pre_sections"],
                "bias_mode": grp["bias_mode"],
                "free_constraints": grp["free_constraints"]
            }
            all_metrics[grp_id] = existing_res
            continue

        print(f"\n{'#'*75}")
        print(f"★ 正在执行实验组: {grp_name} ({grp_id})")
        print(f"{'#'*75}")

        t0 = time.time()

        # Step A: 更新 config.py
        update_config_ablation_vars(
            anchor_mode=grp["anchor_mode"],
            pre_sections=grp["pre_sections"],
            bias_mode=grp["bias_mode"],
            free_constraints=grp["free_constraints"]
        )

        # Step B: 清理工作区
        clean_transient_workspace()

        # Step C: 执行 Stage 1 (输出图网络生长)
        print("\n--> [阶段一] 输出漏极图网络自适应生长...")
        ok1 = run_cmd([py_exe, "pipeline_stage1_output.py"], log_path)
        if not ok1:
            print(f"    [错误] 阶段一执行失败，略过 {grp_id}")
            continue

        # Step D: 执行 Stage 2 (输入栅极网络生长与预加重)
        print("\n--> [阶段二] 输入栅极图网络自适应生长与预加重...")
        ok2 = run_cmd([py_exe, "pipeline_stage2_input.py"], log_path)
        if not ok2:
            print(f"    [错误] 阶段二执行失败，略过 {grp_id}")
            continue

        # Step E: 执行 Stage 3 (CMA-ES 双网协同微调)
        print("\n--> [阶段三] 双网 CMA-ES 高维协同非线性微调...")
        ok3 = run_cmd([py_exe, "pipeline_stage3_joint.py"], log_path)
        if not ok3:
            print(f"    [错误] 阶段三执行失败，略过 {grp_id}")
            continue

        # Step F: 执行 Stage 4 (HFSS 10 GHz 全波 + ADS 大信号 HB 终验)
        print("\n--> [阶段四] HFSS 3D 全波电磁与 ADS 大信号谐波平衡终验...")
        stage4_out_dir = os.path.join(grp_dir, "04_em_filleted_validation")
        cmd_stage4 = [
            py_exe, "pipeline_stage4_em_filleted.py",
            "--input-net", os.path.join(CURRENT_DIR, "results", "03_joint_evaluation", "best_joint_input_circuit.net"),
            "--output-net", os.path.join(CURRENT_DIR, "results", "03_joint_evaluation", "best_joint_output_circuit.net"),
            "--out-dir", stage4_out_dir
        ]
        ok4 = run_cmd(cmd_stage4, log_path)
        if not ok4:
            print(f"    [错误] 阶段四执行失败，略过 {grp_id}")
            continue

        # Step G: 归档 Stage 1, 2, 3 产物至该组目录
        copy_stage_results(grp_dir)

        # Step H: 提取该组指标
        grp_res = extract_group_metrics(grp_dir)
        grp_res["name"] = grp_name
        grp_res["params"] = {
            "anchor_mode": grp["anchor_mode"],
            "pre_sections": grp["pre_sections"],
            "bias_mode": grp["bias_mode"],
            "free_constraints": grp["free_constraints"]
        }
        grp_res["total_elapsed_min"] = round((time.time() - t0) / 60.0, 2)
        all_metrics[grp_id] = grp_res

        print(f"\n[完成] {grp_name} 全部阶段耗时: {grp_res['total_elapsed_min']} 分钟")
        print(f"       PAE 均值={grp_res.get('pae_mean')}% | 最差点PAE={grp_res.get('pae_min')}% | Pout最低={grp_res.get('pout_min')} dBm")

    # 3. 实验结束，恢复 config.py 回基准设置
    print("\n--> 全部实验组执行完毕，恢复 config.py 至 Group A 基准默认值...")
    update_config_ablation_vars(
        anchor_mode="fundamental",
        pre_sections=2,
        bias_mode="lambda_4",
        free_constraints=False
    )

    # 4. 汇总输出 JSON 与对比报告
    summary_json_path = os.path.join(ABLATION_DIR, "ablation_study_summary.json")
    with open(summary_json_path, "w", encoding="utf-8") as f:
        json.dump(all_metrics, f, indent=2, ensure_ascii=False)
    print(f"\n[产物] 汇总 JSON 写入: {summary_json_path}")

    # 生成 Markdown / TXT 对比报告
    report_txt_path = os.path.join(ABLATION_DIR, "ablation_study_report.txt")
    report_md_path = os.path.join(ABLATION_DIR, "ablation_study_report.md")

    # 构造对比大表
    report_lines = []
    report_lines.append("# 消融对比实验全流程汇总报告 (Single-Variable Ablation Study)")
    report_lines.append(f"生成时间: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}")
    report_lines.append("\n## 一、各实验组全频段五频点 (2.6 ~ 4.0 GHz) 终验结果对比\n")
    report_lines.append("| 实验组代号 | 实验组说明 | 变量变动 | 2.6G PAE | 2.95G PAE | 3.3G PAE | 3.65G PAE | 4.0G PAE | PAE 均值 | 最差点PAE | 最低Pout | 相对基准结论 |")
    report_lines.append("|:---|:---|:---|:---:|:---:|:---:|:---:|:---:|:---:|:---:|:---:|:---:|")

    base_pae_mean = all_metrics.get("group_A_baseline", {}).get("pae_mean", 60.22)
    base_pae_min = all_metrics.get("group_A_baseline", {}).get("pae_min", 57.22)

    for gid, data in all_metrics.items():
        name = data.get("name", gid)
        pts = {p.get("freq_ghz"): p.get("pae_filleted") for p in data.get("points", [])}
        p26 = f"{pts.get(2.6, 0.0):.2f}%" if 2.6 in pts else "-"
        p295 = f"{pts.get(2.95, 0.0):.2f}%" if 2.95 in pts else "-"
        p33 = f"{pts.get(3.3, 0.0):.2f}%" if 3.3 in pts else "-"
        p365 = f"{pts.get(3.65, 0.0):.2f}%" if 3.65 in pts else "-"
        p40 = f"{pts.get(4.0, 0.0):.2f}%" if 4.0 in pts else "-"
        p_mean = f"{data.get('pae_mean', 0.0):.2f}%"
        p_min = f"{data.get('pae_min', 0.0):.2f}%"
        pout_min = f"{data.get('pout_min', 0.0):.2f} dBm"

        if gid == "group_A_baseline":
            var_desc = "基准基线"
            conclusion = "**基准 (Baseline)**"
        elif gid == "group_1_harmonic_anchor":
            var_desc = "定锚: 2f0 反解"
            d_mean = data.get('pae_mean', 0.0) - base_pae_mean
            conclusion = f"优化 ({d_mean:+.2f}%)" if d_mean > 0 else f"倒退 ({d_mean:+.2f}%)"
        elif gid == "group_2_single_pre_section":
            var_desc = "偏移: 单节微带"
            d_mean = data.get('pae_mean', 0.0) - base_pae_mean
            conclusion = f"优化 ({d_mean:+.2f}%)" if d_mean > 0 else f"倒退 ({d_mean:+.2f}%)"
        elif gid == "group_3_short_bias_1016":
            var_desc = "偏置: 3.94mm短线"
            d_mean = data.get('pae_mean', 0.0) - base_pae_mean
            conclusion = f"优化 ({d_mean:+.2f}%)" if d_mean > 0 else f"倒退 ({d_mean:+.2f}%)"
        elif gid == "group_4_free_constraints":
            var_desc = "放开尺寸与节数"
            d_mean = data.get('pae_mean', 0.0) - base_pae_mean
            conclusion = f"优化 ({d_mean:+.2f}%)" if d_mean > 0 else f"倒退 ({d_mean:+.2f}%)"
        else:
            var_desc = "未知"
            conclusion = "-"

        report_lines.append(f"| {gid} | {name.split(':')[0]} | {var_desc} | {p26} | {p295} | {p33} | {p365} | {p40} | **{p_mean}** | {p_min} | {pout_min} | {conclusion} |")

    report_text = "\n".join(report_lines)
    with open(report_md_path, "w", encoding="utf-8") as f:
        f.write(report_text)
    with open(report_txt_path, "w", encoding="utf-8") as f:
        f.write(report_text)
    print(f"\n[产物] 汇总报告写入:\n  {report_md_path}\n  {report_txt_path}")
    print("\n" + report_text)


if __name__ == "__main__":
    main()
