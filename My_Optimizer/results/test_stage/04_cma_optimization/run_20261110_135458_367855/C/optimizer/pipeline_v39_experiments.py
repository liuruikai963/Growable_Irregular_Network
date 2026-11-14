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
from datetime import datetime

ROOT = Path(__file__).resolve().parent

def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def clone(destination):
    shutil.copytree(ROOT, destination, ignore=shutil.ignore_patterns(
        'results', 'runs', 'work', '__pycache__', '.git', '*.pyc'))
    (destination / 'work').mkdir(exist_ok=True)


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
    parser.add_argument('--kind', required=True, choices=('cma',))
    parser.add_argument('--input-net')
    parser.add_argument('--output-net')
    args = parser.parse_args()
    if args.kind == 'cma' and not (args.input_net and args.output_net):
        parser.error('CMA 对照必须同时指定 --input-net 和 --output-net')
    run_root = ROOT / 'results' / 'test_stage' / ('v39_' + args.kind + '_' + datetime.now().strftime('%Y%m%d_%H%M%S_%f'))
    run_root.mkdir(parents=True)
    print(f'独立运行目录: {run_root}', flush=True)
    run_cma(run_root, args.input_net, args.output_net)


if __name__ == '__main__':
    main()
