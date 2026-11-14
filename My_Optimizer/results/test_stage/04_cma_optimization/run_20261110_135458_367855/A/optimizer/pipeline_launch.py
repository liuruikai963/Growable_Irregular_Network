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
  python pipeline_launch.py --test-stage    # 重跑输入/输出无源网络并直接双网 HB；不运行 CMA/HFSS
  python pipeline_launch.py --test-cma      # 以测试阶段网表为起点，并行运行 A/B/C/D CMA
  python pipeline_launch.py --force-all     # 强制从头完整重跑全部四重层级
"""

import os
import sys
import shutil
import subprocess
import argparse
import json
import traceback
import time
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

STAGE_TIMINGS = []


def _write_status(state,stage=None,message=""):
    path=os.path.join(CURRENT_DIR,"work",config.ALGORITHM_VERSION,"pipeline_status.json")
    os.makedirs(os.path.dirname(path),exist_ok=True)
    with open(path,"w",encoding="utf8") as handle:
        json.dump(dict(state=state,stage=stage,message=message,
            updated_at=datetime.now().isoformat(),version=config.ALGORITHM_VERSION),handle,ensure_ascii=False,indent=2)


def _archive_existing_results():
    """保存将被流水线覆盖的正式阶段产物和目标文件。"""
    from pathlib import Path
    root=Path(CURRENT_DIR)
    sources=[root/'results'/name for name in ('01_output_network','02_input_network',
        '03_joint_evaluation','04_em_filleted_validation')]
    sources += [root/'core'/name for name in ('broadband_zopt_trajectory.json','broadband_gate_z_trajectory.json')]
    sources=[p for p in sources if p.exists()]
    if not sources: return None
    dest=root/'work'/config.ALGORITHM_VERSION/f"pre_run_{datetime.now():%Y%m%d_%H%M%S_%f}"
    for source in sources:
        target=dest/source.relative_to(root)
        target.parent.mkdir(parents=True,exist_ok=True)
        if source.is_dir(): shutil.copytree(source,target)
        else: shutil.copy2(source,target)
    print(f'[归档] 旧阶段结果与目标已保存至 {dest}',flush=True)
    return dest


def _archive_test_results():
    """测试阶段重跑前留存当前已选结果。"""
    from pathlib import Path
    root = Path(CURRENT_DIR)
    test_root = root / 'results' / 'test_stage'
    sources = [test_root / name for name in ('01_output_network', '02_input_network', '03_joint_evaluation')]
    sources = [p for p in sources if p.exists()]
    if not sources:
        return None
    dest = root / 'work' / config.ALGORITHM_VERSION / f'test_stage_before_{datetime.now():%Y%m%d_%H%M%S_%f}'
    for source in sources:
        shutil.copytree(source, dest / source.name)
    print(f'[归档] 测试阶段原结果已备份至 {dest}', flush=True)
    return dest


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
        acc = d.get('acceptance', [])
        constraints_ok = all(c.get('passed') for c in acc if c.get('kind') == 'constraint')
        isolation_ok = any('bias_isolation' in c.get('metric', '') and c.get('passed') for c in acc)
        if not (constraints_ok and isolation_ok):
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
        if not reusable_result(d):
            return False
        acc = d.get('acceptance', [])
        constraints_ok = all(c.get('passed') for c in acc if c.get('kind') == 'constraint')
        isolation_ok = any('bias_isolation' in c.get('metric', '') and c.get('passed') for c in acc)
        if not (constraints_ok and isolation_ok):
            return False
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
        "name": "网络匹配（输出网络自生长）",
        "script": "pipeline_stage1_output.py",
        "summary": "01_output_network/output_summary.json",
        "done": _stage1_done,
        "force": "--force-stage 1"
    },
    {
        "n": 2,
        "name": "网络匹配（输入网络自生长）",
        "script": "pipeline_stage2_input.py",
        "summary": "02_input_network/input_summary.json",
        "done": _stage2_done,
        "force": "--force-stage 2"
    },
    {
        "n": 3,
        "name": "双网大信号进化（CMA-ES 联合驱动）",
        "script": "pipeline_stage3_joint.py",
        "summary": "03_joint_evaluation/joint_eval_summary.json",
        "done": _stage3_done,
        "force": "--force-stage 3"
    },
    {
        "n": 4,
        "name": "三维仿真HFSS（3D EM 场路协同终验）",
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
    stage_started=time.perf_counter()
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
    dur = time.perf_counter() - stage_started
    STAGE_TIMINGS.append({
        "stage_id": stage["n"],
        "stage_name": stage["name"],
        "start_time": datetime.fromtimestamp(time.time() - dur).strftime("%Y-%m-%d %H:%M:%S"),
        "end_time": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
        "duration_sec": round(dur, 2),
        "status": "DONE"
    })
    print(f"{datetime.now().strftime('%H:%M:%S')} <<< 阶段{stage['n']} 完成，耗时 {dur:.1f} 秒", flush=True)


def _run_parallel_passive(stages, extra_args, result_dirs=None):
    """并行运行独立无源生长；一侧失败时停止另一侧。"""
    import time
    from pathlib import Path
    from version_manager import atomic_write_json
    env = dict(os.environ, PYTHONUNBUFFERED='1', PYTHONIOENCODING='utf-8:backslashreplace')
    log_dir = Path(CURRENT_DIR)/'work'/config.ALGORITHM_VERSION
    log_dir.mkdir(parents=True,exist_ok=True)
    started=time.perf_counter()
    running=[]
    offsets={}
    def show_progress():
        for stage, _, _, path, _ in running:
            with path.open('r', encoding='utf8', errors='replace') as stream:
                stream.seek(offsets.get(path, 0))
                for line in stream.read().splitlines(keepends=True):
                    print(f"[阶段{stage['n']}] {line}", end='', flush=True)
                offsets[path] = stream.tell()
    def stop_child(proc):
        if proc.poll() is None:
            if os.name == 'nt':
                subprocess.run(['taskkill','/PID',str(proc.pid),'/T','/F'],
                    stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL,
                    creationflags=getattr(subprocess,'CREATE_NO_WINDOW',0))
            else:
                proc.terminate()
    try:
        for stage in stages:
            path=log_dir/f"stage{stage['n']}_{datetime.now():%Y%m%d_%H%M%S_%f}.log"
            summary=(Path(result_dirs[stage['n']])/Path(stage['summary']).name if result_dirs
                     else Path(CURRENT_DIR)/'results'/stage['summary'])
            summary.parent.mkdir(parents=True,exist_ok=True)
            if summary.is_file():
                path.with_suffix('.previous_summary.json').write_bytes(summary.read_bytes())
            atomic_write_json(str(summary),dict(state='RUNNING',version=config.ALGORITHM_VERSION,
                stage=stage['n'],execution_complete=False,solver_valid=False,geometry_valid=None,log=str(path)))
            handle=path.open('w',encoding='utf8')
            cmd=[sys.executable,'-u',os.path.join(CURRENT_DIR,stage['script'])]+extra_args
            if result_dirs:
                cmd += ['--out-dir', str(result_dirs[stage['n']])]
            print(f"[并行阶段{stage['n']}] 日志: {path}",flush=True)
            proc=subprocess.Popen(cmd,cwd=CURRENT_DIR,env=env,stdout=handle,stderr=subprocess.STDOUT)
            running.append((stage,proc,handle,path,summary))
        while any(proc.poll() is None for _,proc,_,_,_ in running):
            show_progress()
            failed=next(((stage,proc,path) for stage,proc,_,path,_ in running
                         if proc.poll() not in (None,0)),None)
            if failed:
                for _,proc,_,_,_ in running:
                    stop_child(proc)
                for _,proc,_,_,_ in running: proc.wait()
                raise RuntimeError(f"阶段{failed[0]['n']}失败，已停止另一侧；日志: {failed[2]}")
            time.sleep(.25)
        show_progress()
        for stage,proc,_,path,summary in running:
            if result_dirs:
                from version_manager import reusable_result
                data=json.loads(summary.read_text(encoding='utf8')) if summary.is_file() else {}
                valid=reusable_result(data)
            else:
                valid=stage['done']()
            if proc.returncode != 0 or not valid:
                raise RuntimeError(f"阶段{stage['n']}退出或产物验收失败，日志: {path}")
            print(f"[并行阶段{stage['n']}] 已完成",flush=True)
        par_dur = time.perf_counter() - started
        STAGE_TIMINGS.append({
            "stage_id": "1&2",
            "stage_name": "网络匹配（输入+输出双流并行自生长）",
            "start_time": datetime.fromtimestamp(time.time() - par_dur).strftime("%Y-%m-%d %H:%M:%S"),
            "end_time": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
            "duration_sec": round(par_dur, 2),
            "status": "DONE"
        })
        print(f'[并行阶段1/2] 总墙钟耗时 {par_dur:.1f} 秒',flush=True)
    except Exception as exc:
        for stage,proc,_,path,summary in running:
            stop_child(proc)
            proc.wait()
            if result_dirs or not stage['done']():
                existing=json.loads(summary.read_text(encoding='utf8')) if summary.is_file() else {}
                existing.update(state='PAUSED',version=config.ALGORITHM_VERSION,
                    stage=stage['n'],execution_complete=False,error=str(exc),log=str(path))
                atomic_write_json(str(summary),existing)
        _write_status('PAUSED',message=str(exc))
        raise
    finally:
        for _,_,handle,_,_ in running: handle.close()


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
        from circuit_schematic_renderer import render_stage_candidate

        # 1. 渲染输出三端口
        out_net = os.path.abspath(os.path.join(CURRENT_DIR, "results", "01_output_network", "best_3port_circuit.net"))
        if os.path.exists(out_net):
            out_png = os.path.abspath(os.path.join(CURRENT_DIR, "results", "01_output_network", "best_output_3port_structure.png"))
            render_stage_candidate(out_net, out_png, os.path.join(CURRENT_DIR, 'results', '01_output_network', 'output_summary.json'))
            print(f"  * [输出三端口] 结构图已生成: {out_png}")

        # 2. 渲染输入三端口
        in_net = os.path.abspath(os.path.join(CURRENT_DIR, "results", "02_input_network", "best_input_circuit.net"))
        if os.path.exists(in_net):
            in_png = os.path.abspath(os.path.join(CURRENT_DIR, "results", "02_input_network", "best_input_3port_structure.png"))
            render_stage_candidate(in_net, in_png, os.path.join(CURRENT_DIR, 'results', '02_input_network', 'input_summary.json'))
            print(f"  * [输入三端口] 结构图已生成: {in_png}")

    except Exception as e:
        print(f"  [警告] 自动渲染流水线结构图遇到轻微异常: {e}")


def main():
    started=time.perf_counter()
    ap = argparse.ArgumentParser(description="My_Optimizer 四阶段一键全闭环流水线")
    ap.add_argument("--stage", default=None,
                    help="只跑指定阶段，支持逗号分隔多阶段 (如 1 或 1,2)")
    ap.add_argument("--force-stage", default=None,
                    help="强制重跑指定阶段，支持逗号分隔 (如 1 或 1,2)")
    ap.add_argument("--force-all", action="store_true",
                    help="强制从头完整重跑全部四阶段 (1->2->3->4，无视旧产物)")
    ap.add_argument("--test-stage", action="store_true", help="并行重跑输入/输出无源生长并直接做双网HB；不运行CMA/HFSS")
    ap.add_argument("--test-cma", action="store_true", help="使用测试阶段已选输入输出网表，并行运行A/B/C/D四组CMA及HB")
    ap.add_argument("--skip-target-guard", action="store_true",
                    help="跳过目标真值前置校验 (仅调试用)")
    ap.add_argument("--version", default=config.ALGORITHM_VERSION,
                    help="显式指定本轮版本号（默认采用配置，不自动递增）")
    args = ap.parse_args()
    if args.test_cma and (args.test_stage or args.stage or args.force_stage or args.force_all or args.skip_target_guard):
        ap.error('--test-cma 独立运行，不能与其他阶段或跳过目标校验参数同时使用')
    if args.version:
        os.environ['MY_OPT_ALGORITHM_VERSION'] = args.version
        config.ALGORITHM_VERSION = args.version

    if args.test_cma:
        from pipeline_test_cma import run_test_cma
        run_test_cma(version=args.version)
        return 0

    banner = f"""
{'='*78}
  My_Optimizer — 四阶段一体化流水线 (自动化就地覆盖与全链路版本留痕)
  ①/② 输入、输出无源网络并行生长 → ③ 双网HB与CMA → ④ 双S3P场路验证
  启动时间: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')} (GMT+8)
{'='*78}"""
    print(banner, flush=True)

    if not args.test_stage:
        _archive_existing_results()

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

    # 阶段零：目标真值与谐波牵引前置守卫 (逐频复用强校验)
    if not args.skip_target_guard:
        previous = _license_failure_signature()
        try:
            core_dir = os.path.join(CURRENT_DIR, "core")
            load_pull_dir = os.path.join(CURRENT_DIR, "load_pull")
            for d_p in (core_dir, load_pull_dir):
                if d_p not in sys.path:
                    sys.path.insert(0, d_p)
            from target_guard import ensure_target
            ensure_target(force_rescan=False)
            from gate_target_guard import extract_gate_z_trajectory
            extract_gate_z_trajectory(force_rescan=False)

            # 阶段零：谐波牵引逐频强校验复用
            try:
                from scan_harmonic_pull import scan_harmonic_pull
                print("\n>>> [阶段零] 离线双侧物理谐波牵引（Load-Pull & Source-Pull 强校验缓存检查）...")
                t0_h = time.perf_counter()
                scan_harmonic_pull(role='load')
                scan_harmonic_pull(role='source')
                h_dur = time.perf_counter() - t0_h
                STAGE_TIMINGS.append({
                    "stage_id": 0,
                    "stage_name": "阶段零: 离线双侧物理谐波牵引",
                    "start_time": datetime.fromtimestamp(time.time() - h_dur).strftime("%Y-%m-%d %H:%M:%S"),
                    "end_time": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
                    "duration_sec": round(h_dur, 2),
                    "status": "DONE (CACHE_VERIFIED)"
                })
                print(f">>> [阶段零] 完成，耗时 {h_dur:.2f} 秒 (缓存校验/复用)", flush=True)
            except Exception as he:
                print(f"[阶段零] 谐波牵引校验提示: {he}", flush=True)

        except Exception as e:
            log_path = os.path.join(CURRENT_DIR, "work", config.ALGORITHM_VERSION, "target_guard_failure.log")
            with open(log_path, "w", encoding="utf8") as log:
                log.write(traceback.format_exc())
            _write_status(_failure_state(previous, e),message=f"{e}; log={log_path}")
            print(f"[PAUSED] 目标真值守卫校验未通过: {e}; 诊断: {log_path}")
            sys.exit(1)

    if args.test_stage:
        from pathlib import Path
        _archive_test_results()
        root=Path(CURRENT_DIR)/'results'/'test_stage'
        dirs={1:root/'01_output_network',2:root/'02_input_network'}
        _run_parallel_passive([s for s in STAGES if s['n'] in (1,2)], ['--version',args.version], dirs)
        input_net=dirs[2]/'best_input_circuit.net'
        output_net=dirs[1]/'best_3port_circuit.net'
        hb_dir=root/'03_joint_evaluation'
        cmd=[sys.executable,'-u',str(Path(CURRENT_DIR)/'pipeline_stage3_joint.py'),
             '--no-cotune','--input-net',str(input_net),'--output-net',str(output_net),
             '--out-dir',str(hb_dir),'--version',args.version]
        print(f'>>> 测试阶段双网 HB: {cmd}',flush=True)
        hb_dir.mkdir(parents=True,exist_ok=True)
        with (hb_dir/'hb.log').open('w',encoding='utf8') as log:
            proc=subprocess.Popen(cmd,cwd=CURRENT_DIR,stdout=subprocess.PIPE,stderr=subprocess.STDOUT,
                                  text=True,encoding='utf8',errors='replace')
            for line in proc.stdout:
                print(line,end='',flush=True); log.write(line); log.flush()
            rc=proc.wait()
        if rc:
            _write_status('PAUSED',message=f'测试阶段 HB 失败: {hb_dir / "hb.log"}')
            return rc
        summary=hb_dir/'joint_eval_summary.json'
        if not summary.is_file() or not json.loads(summary.read_text(encoding='utf8')).get('solver_valid'):
            raise RuntimeError('测试阶段 HB 结果无效或缺失')
        _write_status('DONE',message=f'测试阶段完成: {root}')
        print(f'测试阶段结果: {root}',flush=True)
        return 0

    # 阶段过滤与执行
    target_stages = None
    if args.stage is not None:
        target_stages = [int(x.strip()) for x in str(args.stage).split(',') if x.strip()]

    force_stages = []
    if args.force_stage is not None:
        force_stages = [int(x.strip()) for x in str(args.force_stage).split(',') if x.strip()]

    scheduled = [s for s in STAGES if target_stages is None or s['n'] in target_stages]
    first = [s for s in scheduled if s['n'] in (1, 2) and
             (args.force_all or s['n'] in force_stages or not s['done']())]
    if len(first) == 2:
        extra=['--version', args.version] if args.version else []
        _run_parallel_passive(first, extra)
        scheduled = [s for s in scheduled if s not in first]
    for s in scheduled:
        n = s["n"]
        if target_stages is not None and n not in target_stages:
            continue

        force = args.force_all or (n in force_stages)
        if not force and s["done"]():
            print(f"\n>>> [阶段{n}] {s['name']} —— 产物已完备，自动复用 (使用 {s['force']} 可强制重跑)")
            continue

        extra = []
        if args.version:
            extra.extend(["--version", args.version])

        _run_script(s, extra)

    total_sec = time.perf_counter() - started
    _write_status("DONE",message=f"所选阶段完成（含目标守卫），耗时 {total_sec:.2f} 秒")

    # 全链路结构可视化
    _render_all_pipeline_structures()

    timing_file = os.path.join(CURRENT_DIR, "results", "pipeline_timing_profile.json")
    timing_report = {
        "pipeline_start": datetime.fromtimestamp(time.time() - total_sec).strftime("%Y-%m-%d %H:%M:%S"),
        "pipeline_end": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
        "total_wall_sec": round(total_sec, 2),
        "stage_timings": STAGE_TIMINGS
    }
    try:
        os.makedirs(os.path.dirname(timing_file), exist_ok=True)
        with open(timing_file, "w", encoding="utf-8") as tf:
            json.dump(timing_report, tf, indent=2, ensure_ascii=False)
        print("\n" + "=" * 78)
        print("  ★ 全流程各环节耗时与时间戳明细表 (Timing Profile)")
        print("=" * 78)
        for st in STAGE_TIMINGS:
            pct = (st['duration_sec'] / max(0.01, total_sec)) * 100
            print(f"  [{st['start_time']} -> {st['end_time']}] {st['stage_name']:<35} : {st['duration_sec']:7.2f}s ({pct:5.1f}%)")
        print(f"  总耗时: {total_sec:.2f}s ({total_sec/60:.2f} 分钟)")
        print("=" * 78)
    except Exception as te:
        print(f"  [警告] 写入 timing profile 失败: {te}")

    print("\n" + "=" * 78)
    print("  ★ My_Optimizer 阶段流水线执行完毕！所有结果已就地更新，无任何冗余累积。")
    print("=" * 78)


if __name__ == "__main__":
    sys.exit(main() or 0)
