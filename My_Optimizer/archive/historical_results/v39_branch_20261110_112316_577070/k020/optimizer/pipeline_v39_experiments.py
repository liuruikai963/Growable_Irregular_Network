#!/usr/bin/env python3
"""隔离运行版本39对照；不传参数时不启动任何仿真。"""
import argparse
import hashlib
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import time
from datetime import datetime

ROOT = Path(__file__).resolve().parent
TARGETS = ('broadband_zopt_trajectory.json', 'broadband_gate_z_trajectory.json',
           'harmonic_loadpull_trajectory.json', 'harmonic_sourcepull_trajectory.json')


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def target_snapshot(root):
    """记录真值与语义内容：生成时间变化不等同于目标轨迹变化。"""
    result = {}
    for name in TARGETS:
        path = root / 'core' / name
        if not path.is_file():
            raise FileNotFoundError(f'缺少目标文件: {path}')
        data = json.loads(path.read_text(encoding='utf-8'))
        meta = dict(data.get('metadata', {}))
        meta.pop('scan_time', None)
        semantic = json.dumps({'metadata': meta, 'trajectory': data.get('trajectory', data.get('points'))},
                              ensure_ascii=False, sort_keys=True, separators=(',', ':'))
        result[name] = {'sha256': digest(path), 'semantic_sha256': hashlib.sha256(semantic.encode()).hexdigest()}
    return result


def clone(destination):
    shutil.copytree(ROOT, destination, ignore=shutil.ignore_patterns(
        'results', 'runs', 'work', '__pycache__', '.git', '*.pyc'))
    (destination / 'work').mkdir(exist_ok=True)


def run_branch(run_root):
    before = target_snapshot(ROOT)
    group_roots = {}
    for name in ('k010', 'k020'):
        group_roots[name] = run_root / name / 'optimizer'
        clone(group_roots[name])
    records = {}
    running = {}
    manifest = run_root / 'manifest.json'

    def save():
        manifest.write_text(json.dumps(records, indent=2, ensure_ascii=False), encoding='utf-8')

    for name, k in (('k010', '0.10'), ('k020', '0.20')):
        opt = group_roots[name]
        env = os.environ.copy()
        env['PYTHONUTF8'] = '1'
        env['MY_OPT_BRANCH_HARMONIC_K'] = k
        # 不继承外部 CMA 实验配置，保持两组相同的默认评价工况。
        env.pop('MY_OPT_CMA_MIN_GAIN_DB', None)
        env.pop('MY_OPT_CMA_PAE_AVERAGING', None)
        logpath = run_root / name / 'run.log'
        cmd = [sys.executable, '-u', str(opt / 'pipeline_launch.py'), '--test-stage']
        records[name] = {'k': float(k), 'state': 'starting', 'log': str(logpath), 'target_before': before}
        save()
        log = None
        try:
            log = logpath.open('w', encoding='utf-8')
            proc = subprocess.Popen(cmd, cwd=str(opt), env=env, stdout=log, stderr=subprocess.STDOUT)
            running[name] = (proc, log, opt)
            records[name].update(state='running', pid=proc.pid)
            print(f'启动 {name}: PID {proc.pid}, 日志 {logpath}', flush=True)
        except OSError as exc:
            if log is not None:
                log.close()
            records[name].update(state='start_failed', error=str(exc))
            print(f'{name} 启动失败: {exc}', flush=True)
        save()
    while running:
        for name, (proc, log, opt) in list(running.items()):
            rc = proc.poll()
            if rc is None:
                continue
            log.close()
            record = records[name]
            record['exit_code'] = rc
            try:
                after = target_snapshot(opt)
                changed = [n for n in TARGETS if before[n]['semantic_sha256'] != after[n]['semantic_sha256']]
                record.update(target_after=after, changed_targets=changed,
                              state='done' if rc == 0 and not changed else 'failed')
            except (OSError, ValueError, KeyError) as exc:
                record.update(state='failed', error=f'目标数据检查失败: {exc}')
            del running[name]
            save()
            print(f'{name} 结束: {record["state"]}，退出码 {rc}', flush=True)
        if running:
            time.sleep(0.5)
    failed = [name for name, record in records.items() if record['state'] != 'done']
    if failed:
        raise RuntimeError(f'对照组失败或目标轨迹变化: {failed}；详情见 {manifest}')
    print(f'两组测试完成：{run_root}', flush=True)


def run_cma(run_root, input_net, output_net):
    baseline = run_root / 'baseline'
    baseline.mkdir()
    source_nets = [Path(input_net).resolve(), Path(output_net).resolve()]
    for path in source_nets:
        if not path.is_file():
            raise FileNotFoundError(path)
    frozen = [baseline / 'input.net', baseline / 'output.net']
    for src, dst in zip(source_nets, frozen):
        shutil.copy2(src, dst)
    groups = [('A', '11.0', 'trapezoidal'), ('B', '11.0', 'arithmetic'), ('C', '10.5', 'trapezoidal')]
    processes = []
    manifest = {'source_sha256': [digest(p) for p in source_nets], 'groups': {}}
    for name, gain, average in groups:
        opt = run_root / name / 'optimizer'
        clone(opt)
        env = os.environ.copy()
        env['PYTHONUTF8'] = '1'
        env['MY_OPT_CMA_MIN_GAIN_DB'] = gain
        env['MY_OPT_CMA_PAE_AVERAGING'] = average
        output = run_root / name / 'result'
        output.mkdir()
        log = (run_root / name / 'run.log').open('w', encoding='utf-8')
        cmd = [sys.executable, '-u', str(opt / 'pipeline_stage3_joint.py'),
               '--input-net', str(frozen[0]), '--output-net', str(frozen[1]), '--out-dir', str(output)]
        proc = subprocess.Popen(cmd, cwd=str(opt), env=env, stdout=log, stderr=subprocess.STDOUT)
        processes.append((name, proc, log))
        manifest['groups'][name] = {'gain_db': float(gain), 'averaging': average, 'pid': proc.pid}
        print(f'启动 CMA {name}: PID {proc.pid}', flush=True)
    errors = []
    for name, proc, log in processes:
        rc = proc.wait()
        log.close()
        manifest['groups'][name]['exit_code'] = rc
        if rc:
            errors.append(name)
    (run_root / 'manifest.json').write_text(json.dumps(manifest, indent=2, ensure_ascii=False), encoding='utf-8')
    if errors:
        raise RuntimeError(f'CMA 组失败: {errors}，查看各组 run.log')


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--kind', required=True, choices=('branch', 'cma'))
    parser.add_argument('--input-net')
    parser.add_argument('--output-net')
    args = parser.parse_args()
    if args.kind == 'cma' and not (args.input_net and args.output_net):
        parser.error('CMA 对照必须同时指定 --input-net 和 --output-net')
    run_root = ROOT / 'results' / 'test_stage' / ('v39_' + args.kind + '_' + datetime.now().strftime('%Y%m%d_%H%M%S_%f'))
    run_root.mkdir(parents=True)
    print(f'独立运行目录: {run_root}', flush=True)
    if args.kind == 'branch':
        run_branch(run_root)
    else:
        run_cma(run_root, args.input_net, args.output_net)


if __name__ == '__main__':
    main()
