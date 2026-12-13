"""独立启动或断点接续 Group B 正式全流程（PAE 可用输入功率 + md 纯净择优）。"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import subprocess
import sys
import time
import uuid
from datetime import datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parent
CORE = ROOT / 'core'
for p in (str(ROOT), str(CORE)):
    if p not in sys.path:
        sys.path.insert(0, p)

from pipeline_v41_compare import (
    STAGE_INFO,
    TARGETS,
    WORK,
    passive_report,
    preflight,
    validate_passive,
)
from license_manager import ensure_license
from version_manager import atomic_write_json, reusable_result

DEFAULT_CALIBRATION = (
    ROOT / 'work' / 'v41' / 'compare' / '20261123_001643_b98fe909' / 'direction_calibration.json'
)


def _load_passive_resume(run_dir: Path, role: str, run_id: str) -> dict:
    _, folder, summary_name = STAGE_INFO[role]
    stage_dir = run_dir / folder
    summary = json.loads((stage_dir / summary_name).read_bytes())
    if summary.get('run_id') != run_id or summary.get('execution_complete') is not True:
        raise ValueError(f'{role} 无源阶段尚未完成或 run_id 不匹配')
    [candidate] = summary['candidates']
    net_path = Path(candidate['path']).resolve()
    if hashlib.sha256(net_path.read_bytes()).hexdigest() != candidate['sha256']:
        raise ValueError(f'{role} 无源网表 sha256 不符')
    with Path(summary['history_file']).open(encoding='utf8') as stream:
        records = [json.loads(line) for line in stream if line.strip()]
    return {'net': str(net_path), 'sha256': candidate['sha256'], 'summary': summary, 'records': records}


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument('--resume-dir', type=str, default=None, help='从已完成无源生长的隔离目录接续阶段三')
    args = parser.parse_args()

    if not ensure_license(force_check=True):
        raise RuntimeError('ADS 许可证预检失败，终止运行')

    cal_path = Path(os.environ.get('MY_OPT_DIRECTION_CALIBRATION', str(DEFAULT_CALIBRATION))).resolve()
    if not cal_path.is_file():
        raise FileNotFoundError(f'缺少方向校准文件: {cal_path}')

    contract = preflight()
    t0 = time.monotonic()

    if args.resume_dir:
        run_dir = Path(args.resume_dir).resolve()
        status_old = json.loads((run_dir / 'status.json').read_bytes())
        batch = status_old['batch']
        run_id = status_old['run_id']
        passive_sec = status_old.get('passive_sec', 0.0)
    else:
        batch = f"{datetime.now():%Y%m%d_%H%M%S}_{uuid.uuid4().hex[:8]}"
        run_dir = ROOT / 'work' / 'v41' / f'run_b_unified_{batch}'
        (run_dir / 'logs').mkdir(parents=True, exist_ok=True)
        run_id = f'v41_{batch}_B'
        passive_sec = 0.0

    env = os.environ.copy()
    env.update({
        'MY_OPT_GROUP': 'B',
        'MY_OPT_RUN_ID': run_id,
        'MY_OPT_DIRECTION_CALIBRATION': str(cal_path),
        'MY_OPT_BATCH_DIR': str(run_dir),
    })

    status_path = run_dir / 'status.json'

    def write_status(state: str, phase: str, **extra) -> None:
        payload = {
            'batch': batch,
            'group': 'B',
            'run_id': run_id,
            'state': state,
            'phase': phase,
            'elapsed_sec': round(time.monotonic() - t0, 2),
            'updated_at': datetime.now().isoformat(timespec='seconds'),
            'calibration_source': str(cal_path),
            **extra,
        }
        atomic_write_json(str(status_path), payload)

    if args.resume_dir:
        print(f'[Run-B Resume] 接续目录: {run_dir}', flush=True)
        passive = {role: _load_passive_resume(run_dir, role, run_id) for role in STAGE_INFO}
    else:
        print(f'[Run-B] 隔离运行目录: {run_dir}', flush=True)
        write_status('RUNNING', 'B_passive_parallel')
        procs, streams = {}, {}
        t_passive = time.monotonic()
        for role, (stage_num, folder, _) in STAGE_INFO.items():
            script = f'pipeline_stage{stage_num}_{"output" if role == "out" else "input"}.py'
            target_rel, target_flag = TARGETS[role]
            stage_dir = run_dir / folder
            stage_dir.mkdir(parents=True, exist_ok=True)
            log_path = run_dir / 'logs' / f'{role}.log'
            stream = log_path.open('w', encoding='utf8')
            streams[role] = stream
            cmd = [
                sys.executable, '-u', str(ROOT / script),
                '--version', 'v41', '--group', 'B', '--smith-mode', 'verified_pruning',
                target_flag, str(WORK / target_rel), '--out-dir', str(stage_dir),
            ]
            procs[role] = subprocess.Popen(cmd, cwd=ROOT, env=env, stdout=stream, stderr=subprocess.STDOUT)
        exit_codes = {}
        for role, proc in procs.items():
            exit_codes[role] = proc.wait()
            streams[role].close()
        passive_sec = round(time.monotonic() - t_passive, 2)
        if any(code != 0 for code in exit_codes.values()):
            write_status('FAILED', 'B_passive_parallel', exit_codes=exit_codes)
            raise RuntimeError(f'无源生长阶段失败: {exit_codes}')
        passive = {role: validate_passive(run_dir, role, run_id, 'B', contract) for role in STAGE_INFO}

    # 2. 阶段三 CMA-ES 大信号联合优化与 5 频点终验
    write_status('RUNNING', 'B_CMA_HB', passive_sec=passive_sec)
    t_stage3 = time.monotonic()
    dest = run_dir / '03_joint_evaluation'
    dest.mkdir(parents=True, exist_ok=True)
    handoff = {r: {'path': passive[r]['net'], 'sha256': passive[r]['sha256']} for r in STAGE_INFO}
    atomic_write_json(str(dest / 'handoff.json'), {
        'run_id': run_id,
        'group': 'B',
        'targets': contract['targets'],
        'networks': handoff,
    })
    stage3_log = run_dir / 'logs' / 'stage3.log'
    print(f'[Run-B] 启动阶段三 CMA-ES + 5 频点 HB 终验 -> {stage3_log}', flush=True)
    with stage3_log.open('w', encoding='utf8') as stream:
        subprocess.run(
            [
                sys.executable, '-u', str(ROOT / 'pipeline_stage3_joint.py'),
                '--version', 'v41',
                '--input-net', passive['in']['net'],
                '--output-net', passive['out']['net'],
                '--out-dir', str(dest),
            ],
            cwd=ROOT, env=env, stdout=stream, stderr=subprocess.STDOUT, check=True,
        )
    stage3_sec = round(time.monotonic() - t_stage3, 2)

    joint = json.loads((dest / 'joint_eval_summary.json').read_bytes())
    if not reusable_result(joint) or joint.get('pipeline_run_id') != run_id:
        write_status('FAILED', 'B_CMA_HB', error='joint_eval_summary 校验未通过')
        raise RuntimeError('阶段三结果不完整或标识不匹配')

    # 3. Smith 生长轨迹图
    write_status('RUNNING', 'plots', passive_sec=passive_sec, stage3_sec=stage3_sec)
    subprocess.run(
        [sys.executable, str(ROOT / 'tools' / 'plot_smith_growth_trajectory.py'), '--run-dir', str(run_dir)],
        cwd=ROOT, check=True,
    )

    summary_out = {
        'batch': batch,
        'run_id': run_id,
        'run_dir': str(run_dir),
        'passive_elapsed_sec': passive_sec,
        'stage3_elapsed_sec': stage3_sec,
        'total_elapsed_sec': round(time.monotonic() - t0, 2),
        'passive': {role: passive_report(passive[role]) for role in STAGE_INFO},
        'joint_summary_path': str(dest / 'joint_eval_summary.json'),
        'performance_pass': joint.get('performance_pass'),
        'pae_mean': joint.get('pae_mean'),
        'pae_min': joint.get('pae_min'),
        'pae_max': joint.get('pae_max'),
        'pout_min': joint.get('pout_min'),
        'pout_max': joint.get('pout_max'),
        'power_reference': joint.get('power_reference'),
    }
    atomic_write_json(str(run_dir / 'run_summary.json'), summary_out)
    write_status('DONE', 'complete', passive_sec=passive_sec, stage3_sec=stage3_sec)
    print(f'[Run-B] 全流程完成！阶段三耗时 {stage3_sec:.1f}s | PAE均值={joint.get("pae_mean")}%', flush=True)


if __name__ == '__main__':
    main()
