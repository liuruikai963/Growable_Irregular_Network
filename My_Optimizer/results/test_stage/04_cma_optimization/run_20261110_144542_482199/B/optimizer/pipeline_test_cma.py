#!/usr/bin/env python3
"""对 test_stage 中选定的双网并行执行 A/B/C/D CMA，不重跑生长或 HFSS。"""
import hashlib
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import time
from datetime import datetime

import config
from pipeline_v39_experiments import clone

ROOT = Path(__file__).resolve().parent
TEST_ROOT = ROOT / 'results' / 'test_stage'


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def validate_baseline(test_root=TEST_ROOT):
    """验证所选网络和直通HB来自同一对网表；允许性能未达标。"""
    items = (('in', '02_input_network', 'best_input_circuit.net', 'input_summary.json'),
             ('out', '01_output_network', 'best_3port_circuit.net', 'output_summary.json'))
    expected = {'freqs_ghz': list(config.target_freqs()), 'pin_dbm': config.PIN_DBM,
                'vds': config.VDS_VOLTAGE, 'vgs': config.VGS_VOLTAGE,
                'branch_harmonic_k': config.BRANCH_HARMONIC_K}
    nets = {}
    for role, folder, netname, summaryname in items:
        net, summary = test_root / folder / netname, test_root / folder / summaryname
        if not net.is_file() or not summary.is_file():
            raise FileNotFoundError(f'{role} 缺少测试网表或摘要: {net} / {summary}')
        data = json.loads(summary.read_text(encoding='utf-8'))
        if not all(data.get(key) is True for key in ('execution_complete', 'solver_valid', 'geometry_valid')):
            raise ValueError(f'{role} 测试阶段求解或几何无效')
        digest = sha(net)
        provenance = data.get('provenance', {})
        if not data.get('candidates') or data['candidates'][0].get('sha256') != digest:
            raise ValueError(f'{role} 网表与阶段摘要哈希不一致')
        for key, value in expected.items():
            if provenance.get(key) != value:
                raise ValueError(f'{role} 工况 {key} 不一致: {provenance.get(key)} != {value}')
        nets[role] = {'net': net, 'summary': summary, 'sha256': digest,
                      'performance_pass': data.get('performance_pass')}
    hb = test_root / '03_joint_evaluation' / 'joint_eval_summary.json'
    if not hb.is_file():
        raise FileNotFoundError(f'缺少测试阶段直接HB摘要: {hb}')
    data = json.loads(hb.read_text(encoding='utf-8'))
    if not all(data.get(key) is True for key in ('execution_complete', 'solver_valid', 'geometry_valid')):
        raise ValueError('测试阶段直接HB求解或几何无效')
    if data.get('winner_track') != 'Baseline Direct Evaluation':
        raise ValueError('测试HB不是双网未优化的直接评价')
    provenance = data.get('provenance', {})
    for key, value in expected.items():
        if provenance.get(key) != value:
            raise ValueError(f'测试HB工况 {key} 不一致: {provenance.get(key)} != {value}')
    if set(provenance.get('netlists', {}).values()) != {nets['in']['sha256'], nets['out']['sha256']}:
        raise ValueError('测试HB网表与当前阶段一二不一致；请先重新完成测试阶段')
    return nets, hb, data


def run_test_cma(version=None):
    parent = TEST_ROOT / '04_cma_optimization'
    run = parent / datetime.now().strftime('run_%Y%m%d_%H%M%S_%f')
    run.mkdir(parents=True)
    manifest = {'state': 'preparing', 'started_at': datetime.now().isoformat(),
                'branch_harmonic_k': config.BRANCH_HARMONIC_K,
                'planned_generations': config.CO_TUNE_CMAES_MAX_ITERS, 'random_seed': 42,
                'networks': {}, 'groups': {}}
    manifest_path = run / 'manifest.json'
    def save():
        manifest_path.write_text(json.dumps(manifest, ensure_ascii=False, indent=2), encoding='utf-8')
    save()
    try:
        nets, hb_path, hb = validate_baseline()
        manifest.update(baseline_hb_sha256=sha(hb_path), baseline_performance_pass=hb.get('performance_pass'))
        save()
        from core.license_manager import ensure_license
        ensure_license(force_check=True)
        baseline = run / 'baseline'
        frozen = {}
        for role, info in nets.items():
            folder = baseline / info['net'].parent.name
            folder.mkdir(parents=True)
            for path in (info['net'], info['summary']):
                shutil.copy2(path, folder / path.name)
            frozen[role] = folder / info['net'].name
            if sha(frozen[role]) != info['sha256'] or sha(info['net']) != info['sha256']:
                raise RuntimeError(f'{role} 网表复制期间发生变化')
            manifest['networks'][role] = {'source': str(info['net']), 'frozen': str(frozen[role]),
                                          'sha256': info['sha256'], 'performance_pass': info['performance_pass']}
        shutil.copy2(hb_path, baseline / 'baseline_hb_summary.json')
        if sha(baseline / 'baseline_hb_summary.json') != manifest['baseline_hb_sha256']:
            raise RuntimeError('基准HB摘要复制期间发生变化')
        groups = [('A', 11.0, 'trapezoidal'), ('B', 11.0, 'arithmetic'),
                  ('C', 10.5, 'trapezoidal'), ('D', 10.5, 'arithmetic')]
        for name, gain, average in groups:
            group = run / name
            clone(group / 'optimizer')
            (group / 'result').mkdir()
            manifest['groups'][name] = {'state': 'prepared', 'min_gain_db': gain,
                                        'pae_averaging': average, 'log': str(group / 'cma.log')}
        manifest['state'] = 'running'
        save()
        print(f'CMA 输出目录: {run}', flush=True)
        print('输入输出未全部性能达标也可以继续；详见基准摘要。', flush=True)
        running = {}
        for name, gain, average in groups:
            group = run / name
            optimizer = group / 'optimizer'
            result_dir = group / 'result'
            cmd = [sys.executable, '-u', str(optimizer / 'pipeline_stage3_joint.py'),
                   '--input-net', str(frozen['in']), '--output-net', str(frozen['out']),
                   '--out-dir', str(result_dir), '--version', version or config.ALGORITHM_VERSION]
            env = os.environ.copy()
            env.update(PYTHONUTF8='1', MY_OPT_CMA_MIN_GAIN_DB=str(gain), MY_OPT_CMA_PAE_AVERAGING=average)
            record = manifest['groups'][name]
            record['command'] = cmd
            log = None
            try:
                log = (group / 'cma.log').open('w', encoding='utf-8')
                process = subprocess.Popen(cmd, cwd=str(optimizer), env=env, stdout=log, stderr=subprocess.STDOUT)
                running[name] = (process, log, result_dir)
                record.update(state='running', pid=process.pid)
                print(f'{name} 组启动，PID {process.pid}，日志 {record["log"]}', flush=True)
            except OSError as exc:
                if log is not None:
                    log.close()
                record.update(state='failed', error=str(exc))
            save()
        while running:
            for name, (process, log, result_dir) in list(running.items()):
                rc = process.poll()
                if rc is None:
                    continue
                log.close()
                record = manifest['groups'][name]
                record['exit_code'] = rc
                try:
                    if rc:
                        raise RuntimeError(f'CMA 进程退出码 {rc}')
                    result = result_dir / 'joint_eval_summary.json'
                    summary = json.loads(result.read_text(encoding='utf-8'))
                    if not all(summary.get(key) is True for key in ('execution_complete', 'solver_valid', 'geometry_valid')):
                        raise RuntimeError('CMA 求解或几何结果无效')
                    if summary.get('winner_track') != 'Track A (CMA-ES)':
                        raise RuntimeError('结果并非 CMA 优化')
                    if summary.get('cma_min_gain_db') != record['min_gain_db'] or summary.get('cma_pae_average_mode') != record['pae_averaging']:
                        raise RuntimeError('CMA 结果工况与组别不一致')
                    record.update(state='done', result=str(result), performance_pass=summary.get('performance_pass'))
                except (OSError, ValueError, RuntimeError) as exc:
                    record.update(state='failed', error=str(exc))
                del running[name]
                save()
                print(f'{name} 组结束: {record["state"]}', flush=True)
            if running:
                time.sleep(0.5)
        failed = [name for name, record in manifest['groups'].items() if record['state'] != 'done']
        if failed:
            raise RuntimeError(f'CMA 组失败: {failed}，请查看各组 cma.log')
        manifest.update(state='done', finished_at=datetime.now().isoformat())
        save()
        (parent / 'latest.json').write_text(json.dumps({'run': str(run), 'manifest': str(manifest_path)},
                                                       ensure_ascii=False, indent=2), encoding='utf-8')
        print(f'四组 CMA 完成: {run}', flush=True)
        return run
    except Exception as exc:
        manifest.update(state='failed', finished_at=datetime.now().isoformat(), error=str(exc))
        save()
        raise


if __name__ == '__main__':
    run_test_cma()
