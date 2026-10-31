# -*- coding: utf-8 -*-
"""
pipeline_launch.py —— 四重多尺度多物理协同设计流水线总控 (Four-Layer Co-Design Framework)
架构体系 (严格对标修改点 #81):
  Layer I: Output Graph Synthesis (输出漏极三端口图拓扑自适应生成) -> results/01_output_network/
  Layer II: Input Graph Synthesis & Pre-Equalization (输入栅极图拓扑生成与正斜率预加重) -> results/02_input_network/
  Layer III: Dual-Network CMA-ES Co-Optimization (双网高维 CMA-ES 非线性协同优化) -> results/03_joint_evaluation/
  Layer IV: Macro-Micro Co-Design & CSTL Electromagnetic Mapping (宏微协同流线重塑与 3D 全波终验) -> results/04_em_filleted_validation/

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
import traceback
from datetime import datetime

# Windows重定向时默认可能是GBK；父进程和阶段管道统一UTF-8。
for _stream in (sys.stdout, sys.stderr):
    if hasattr(_stream, "reconfigure"):
        _stream.reconfigure(encoding="utf-8", errors="backslashreplace", line_buffering=True)

CURRENT_DIR = os.path.dirname(os.path.abspath(__file__))
if CURRENT_DIR not in sys.path:
    sys.path.insert(0, CURRENT_DIR)
_core_dir = os.path.join(CURRENT_DIR, "core")
if _core_dir not in sys.path:
    sys.path.insert(0, _core_dir)


import config


def _write_status(state,stage=None,message=""):
    path=os.path.join(CURRENT_DIR,"work",config.ALGORITHM_VERSION,"pipeline_status.json")
    os.makedirs(os.path.dirname(path),exist_ok=True)
    with open(path,"w",encoding="utf8") as handle:
        json.dump(dict(state=state,stage=stage,message=message,
            updated_at=datetime.now().isoformat(),version=config.ALGORITHM_VERSION),handle,ensure_ascii=False,indent=2)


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
        from version_manager import reusable_result
        if not reusable_result(d):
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
    if not (os.path.exists(summary) and os.path.exists(net1)):
        return False
    try:
        import config
        with open(summary, "r", encoding="utf-8") as f:
            d = json.load(f)
        from version_manager import reusable_result
        if not reusable_result(d): return False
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
        from version_manager import reusable_result
        if d.get("version") != config.ALGORITHM_VERSION or not reusable_result(d): return False
        if freqs and (abs(freqs[0] - config.TARGET_BAND[0]) > 0.01 or abs(freqs[-1] - config.TARGET_BAND[1]) > 0.01):
            return False
        return True
    except Exception:
        return False


def _stage4_done() -> bool:
    summary = os.path.join(CURRENT_DIR, "results", "04_em_filleted_validation", "em_filleted_summary.json")
    if not os.path.exists(summary):
        return False
    try:
        import config
        with open(summary, "r", encoding="utf-8") as f:
            d = json.load(f)
        freqs = d.get("freqs_ghz", [])
        from version_manager import reusable_result
        if d.get("version") != config.ALGORITHM_VERSION or not reusable_result(d): return False
        from pathlib import Path
        import hashlib
        from pipeline_stage4_em_filleted import stage4_fingerprint,validate_touchstone,validate_convergence,check_hfss_messages
        stage3=Path(CURRENT_DIR)/'results/03_joint_evaluation'
        if d.get('geometry_scope')!='separate_input_output_3port' or freqs!=list(config.target_freqs()): return False
        if d.get('fingerprint')!=stage4_fingerprint(stage3/'best_joint_input_circuit.net',stage3/'best_joint_output_circuit.net'): return False
        snp=Path(d.get('sparameter_file',''))
        if snp.suffix.lower()!='.s3p' or not snp.is_file(): return False
        if d.get('sparameter_sha256')!=hashlib.sha256(snp.read_bytes()).hexdigest(): return False
        validate_touchstone(snp,3);validate_convergence(snp.parent);check_hfss_messages(snp.parent)
        input_snp=Path(d.get('input_sparameter_file',''))
        if input_snp.suffix.lower()!='.s3p' or not input_snp.is_file(): return False
        if d.get('input_sparameter_sha256')!=hashlib.sha256(input_snp.read_bytes()).hexdigest(): return False
        validate_touchstone(input_snp,3);validate_convergence(input_snp.parent);check_hfss_messages(input_snp.parent)
        if len(d.get('results',[]))!=len(config.target_freqs()): return False
        return True
    except Exception:
        return False


# 各层级执行脚本与产物描述 (严格遵循修改点 #81 四重协同架构 Layer I ~ IV)
STAGES = [
    {
        "n": 1,
        "name": "Layer I: Output Graph Synthesis (输出漏极三端口图拓扑自适应生成)",
        "script": "pipeline_stage1_output.py",
        "summary": "01_output_network/output_summary.json",
        "done": _stage1_done,
        "force": "--force-stage 1"
    },
    {
        "n": 2,
        "name": "Layer II: Input Graph Synthesis & Pre-Equalization (输入栅极图拓扑生成与正斜率预加重)",
        "script": "pipeline_stage2_input.py",
        "summary": "02_input_network/input_summary.json",
        "done": _stage2_done,
        "force": "--force-stage 2"
    },
    {
        "n": 3,
        "name": "Layer III: Dual-Network CMA-ES Co-Optimization (双网高维 CMA-ES 非线性协同优化)",
        "script": "pipeline_stage3_joint.py",
        "summary": "03_joint_evaluation/joint_eval_summary.json",
        "done": _stage3_done,
        "force": "--force-stage 3"
    },
    {
        "n": 4,
        "name": "Layer IV: Output S3P + ADS HB (输出三端口全波与原输入网整机终验)",
        "script": "pipeline_stage4_em_filleted.py",
        "summary": "04_em_filleted_validation/em_filleted_summary.json",
        "done": _stage4_done,
        "force": "--force-stage 4"
    },
]


def _license_failure_signature():
    from license_manager import FAILURE_PATH
    return FAILURE_PATH.read_bytes() if FAILURE_PATH.is_file() else None


def _failure_state(previous, error=None, log_path=None):
    if error is not None and 'BIAS_ISOLATION_FAIL:' in str(error):
        return 'FAILED_BIAS_ISOLATION'
    if log_path:
        try:
            from pathlib import Path
            if 'BIAS_ISOLATION_FAIL:' in Path(log_path).read_text(encoding='utf-8', errors='replace'):
                return 'FAILED_BIAS_ISOLATION'
        except OSError:
            pass
    from license_manager import ADSLicenseError
    if isinstance(error, ADSLicenseError):
        return "PAUSED_PRECHECK" if error.kind == "precheck" else "PAUSED_LICENSE"
    current = _license_failure_signature()
    if current is not None and current != previous:
        try:
            kind = json.loads(current).get("kind", "license")
            return "PAUSED_PRECHECK" if kind == "precheck" else "PAUSED_LICENSE"
        except (ValueError, TypeError):
            pass
    return "PAUSED"


def _run_script(stage: dict, extra_args: list):
    script = os.path.join(CURRENT_DIR, stage["script"])
    cmd = [sys.executable, "-u", script] + extra_args
    print(f"\n{datetime.now().strftime('%H:%M:%S')} >>> [阶段{stage['n']}] {stage['name']}")
    print(f"     命令: {' '.join(cmd)}", flush=True)
    env = dict(os.environ)
    env["PYTHONUNBUFFERED"] = "1"
    env["PYTHONIOENCODING"] = "utf-8:backslashreplace"
    previous = _license_failure_signature()
    log_dir = os.path.join(CURRENT_DIR, "work", config.ALGORITHM_VERSION)
    os.makedirs(log_dir, exist_ok=True)
    log_path = os.path.join(log_dir, f"stage{stage['n']}_{datetime.now():%Y%m%d_%H%M%S_%f}.log")
    from pathlib import Path
    from version_manager import atomic_write_json
    summary_path=Path(CURRENT_DIR)/'results'/stage['summary']
    if summary_path.is_file():
        Path(log_path).with_suffix('.previous_summary.json').write_bytes(summary_path.read_bytes())
    atomic_write_json(str(summary_path),dict(state='RUNNING',version=config.ALGORITHM_VERSION,stage=stage['n'],
        execution_complete=False,solver_valid=False,geometry_valid=None,log=str(log_path)))
    _write_status("RUNNING",stage["n"],stage["script"])
    try:
        with open(log_path, "w", encoding="utf8") as log:
            log.write(f"command={cmd!r}\ncwd={CURRENT_DIR}\n")
            with subprocess.Popen(cmd, cwd=CURRENT_DIR, env=env, stdout=subprocess.PIPE,
                    stderr=subprocess.STDOUT, text=True, encoding="utf8", errors="strict") as proc:
                for line in proc.stdout:
                    print(line, end="", flush=True)
                    log.write(line)
                    log.flush()
                rc = proc.wait()
    except Exception as exc:
        with open(log_path, "a", encoding="utf8") as log:
            log.write(traceback.format_exc())
        failure_state=_failure_state(previous, exc)
        _write_status(failure_state, stage["n"], f"{exc}; log={log_path}")
        failed=json.loads(summary_path.read_text(encoding='utf8'))
        failed.update(state=failure_state,execution_complete=False,solver_valid=False,error=str(exc))
        atomic_write_json(str(summary_path),failed)
        prefix='FAILED' if failure_state.startswith('FAILED') else 'PAUSED'
        print(f"[{prefix}] 阶段{stage['n']}调用异常，诊断: {log_path}", flush=True)
        raise
    if rc != 0:
        failure_state=_failure_state(previous,log_path=log_path)
        _write_status(failure_state,stage["n"],f"exit={rc}; log={log_path}")
        failed=json.loads(summary_path.read_text(encoding='utf8'))
        failed.update(state=failure_state,execution_complete=False,solver_valid=False,process_exit=rc,log=str(log_path))
        if failure_state=='FAILED_BIAS_ISOLATION':
            failed['error']='BIAS_ISOLATION_FAIL'
        atomic_write_json(str(summary_path),failed)
        prefix='FAILED' if failure_state.startswith('FAILED') else 'PAUSED'
        print(f"[{prefix}] 阶段{stage['n']}退出码 {rc}，停止后续阶段；诊断: {log_path}", flush=True)
        sys.exit(rc)
    if not stage['done']():
        _write_status('PAUSED',stage['n'],'子进程结束但结果契约不完整；'+str(summary_path))
        raise RuntimeError('子进程退出成功不能替代几何、求解与溯源验收')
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
            in_net = os.path.abspath(os.path.join(CURRENT_DIR, "results", "02_input_network", "best_input_circuit.net"))
        if os.path.exists(in_net):
            in_png = os.path.abspath(os.path.join(CURRENT_DIR, "results", "02_input_network", "best_input_3port_structure.png"))
            renderer.render_from_file(in_net, in_png)
            print(f"  * [输入三端口] 结构图已生成: {in_png}")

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
    ap.add_argument("--version", default=config.ALGORITHM_VERSION,
                    help="显式指定本轮版本号（默认采用配置，不自动递增）")
    args = ap.parse_args()

    banner = f"""
{'='*78}
  My_Optimizer — 四阶段一体化流水线 (自动化就地覆盖与全链路版本留痕)
  ① 输出三端口联合演化 → ② 输入二端口自生长 → ③ 双网合体真实HB终验 → ④ EM-CSTL全波闭环
  启动时间: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')} (GMT+8)
{'='*78}"""
    print(banner, flush=True)

    sys.path.insert(0, os.path.join(CURRENT_DIR,"core"))
    from license_manager import ensure_license, ADSLicenseError
    try:
        ensure_license(force_check=True)
    except Exception as exc:
        state = "PAUSED_LICENSE" if isinstance(exc, ADSLicenseError) and exc.kind != "precheck" else "PAUSED_PRECHECK"
        _write_status(state,message=str(exc))
        print(f"[PAUSED] ADS前置检查未通过，尚未调用求解器：{exc}",flush=True)
        return 120 if state == "PAUSED_LICENSE" else 2

    _write_status("RUNNING",message="开始目标校验")

    # 目标真值前置守卫
    if not args.skip_target_guard:
        previous = _license_failure_signature()
        try:
            core_dir = os.path.join(CURRENT_DIR, "core")
            if core_dir not in sys.path:
                sys.path.insert(0, core_dir)
            from target_guard import ensure_target
            ensure_target()
        except Exception as e:
            log_path = os.path.join(CURRENT_DIR, "work", config.ALGORITHM_VERSION, "target_guard_failure.log")
            with open(log_path, "w", encoding="utf8") as log:
                log.write(traceback.format_exc())
            _write_status(_failure_state(previous, e),message=f"{e}; log={log_path}")
            print(f"[PAUSED] 目标真值守卫校验未通过: {e}; 诊断: {log_path}")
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

    _write_status("DONE",message="所选阶段完成")

    # 全链路结构可视化
    _render_all_pipeline_structures()

    print("\n" + "=" * 78)
    print("  ★ My_Optimizer 阶段流水线执行完毕！所有结果已就地更新，无任何冗余累积。")
    print("=" * 78)


if __name__ == "__main__":
    sys.exit(main() or 0)
