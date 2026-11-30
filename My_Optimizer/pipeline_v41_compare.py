"""Version 41 experiment entry used by pipeline_launch. Preflight is solver-free."""
from collections import defaultdict
from datetime import datetime
import hashlib
import json
import math
import os
from pathlib import Path
import subprocess
import sys
import uuid

ROOT = Path(__file__).resolve().parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))
if str(ROOT/'core') not in sys.path:
    sys.path.insert(0, str(ROOT/'core'))

import config
from physical_growth_dispatch import worst_frequency_direction
from target_guard import read_explicit_target
from version_manager import atomic_write_json, result_fingerprint, reusable_result


ROOT = Path(__file__).resolve().parent
WORK = ROOT/'work/v41'
STAGE_INFO = {'out':(1,'01_output_network','output_summary.json'),
              'in':(2,'02_input_network','input_summary.json')}
TARGETS = {'in':('source_pull_6ohm/source_target_expanded.json','--source-target'),
           'out':('output_pull_6ohm/load_target_expanded.json','--load-target')}


def preflight():
    targets = {}
    for role, (filename, _) in TARGETS.items():
        path = WORK/filename
        payload, identity = read_explicit_target(path, role)
        comparison = json.loads(path.with_name('comparison.json').read_bytes())
        if (comparison.get('target_status') != 'ready'
                or comparison.get('manifest') != payload['metadata'].get('expansion_manifest')):
            raise ValueError(f'扩窗对照未就绪或与目标不一致: {path}')
        targets[role] = identity
    if not 0 < config.PASSIVE_GROWTH_TERMINAL_RESERVE < config.PASSIVE_GROWTH_MAX_SOLVER_CALLS:
        raise ValueError('无源生长预算或末尾预留无效')
    return dict(version='v41', targets=targets, source=result_fingerprint([]),
                smith_mode='verified_pruning', passive_solver_budget=config.PASSIVE_GROWTH_MAX_SOLVER_CALLS,
                passive_terminal_reserve=config.PASSIVE_GROWTH_TERMINAL_RESERVE,
                passive_round_limit=config.PASSIVE_GROWTH_MAX_STEPS, cma_seed=config.CO_TUNE_CMAES_SEED,
                cma_generations=config.CO_TUNE_CMAES_MAX_ITERS, python=sys.executable,
                cma_retries=config.CO_TUNE_GEOMETRY_RETRIES,
                cpu_count=os.cpu_count(), scheduling='A then B; both passive sides parallel within each group')


def read_events(summary):
    with Path(summary['history_file']).open(encoding='utf8') as stream:
        return [json.loads(line) for line in stream if line.strip()]


def validate_passive(group_dir, role, run_id, group, contract):
    _, folder, summary_name = STAGE_INFO[role]
    stage_dir = group_dir/folder
    summary = json.loads((stage_dir/summary_name).read_bytes())
    if (summary.get('run_id') != run_id or summary.get('group') != group
            or summary.get('role') != role or summary.get('version') != contract['version']
            or summary.get('execution_complete') is not True or not reusable_result(summary)
            or result_fingerprint([]) != contract['source']
            or any(summary['metadata'].get(k) != v for k,v in contract['targets'][role].items())
            or summary['metadata'].get('smith_mode') != contract['smith_mode']):
        raise ValueError(f'{run_id} {role} 无源接力契约不符')
    [candidate] = summary['candidates']
    path = Path(candidate['path']).resolve()
    if path.parent != stage_dir.resolve() or hashlib.sha256(path.read_bytes()).hexdigest() != candidate['sha256']:
        raise ValueError(f'{run_id} {role} 无源网表路径或哈希不符')
    history_file = Path(summary['history_file']).resolve()
    if history_file.parent != stage_dir.resolve():
        raise ValueError(f'{run_id} {role} 无源日志目录不符')
    records = read_events(summary)
    if any(row['run_id'] != run_id or row['role'] != role or row['group'] != group for row in records):
        raise ValueError(f'{run_id} {role} 日志混入其他实验数据')
    [start] = [row for row in records if row['action']=='growth_start']
    return dict(net=str(path), sha256=candidate['sha256'], start=start,
                summary=summary, records=records)


def calibrate(baseline, targets, run_id):
    """Use only A's complete unrefined ADS points paired with the original prediction."""
    uncertainties, counts = {}, {}
    for role, stage in baseline.items():
        predictions = {row['candidate_id']: row for row in stage['records']
                       if row['action']=='smith_candidate_order'}
        errors = defaultdict(list)
        for row in stage['records']:
            predicted = predictions.get(row.get('candidate_id'))
            actual = row.get('refinement', {}).get('before', {}).get('response')
            if not row.get('success') or not predicted or not predicted.get('direction') or not actual:
                continue
            points = predicted['direction']['points']
            if len(points) != len(config.target_freqs()) or [p['freq_ghz'] for p in points] != [p['freq_ghz'] for p in actual['points']]:
                continue
            residuals = []
            for pred, solved in zip(points, actual['points']):
                z = complex(*(solved.get('z_source') or solved['z_actual']))
                residuals.append(abs((z-50)/(z+50)-complex(*pred['gamma'])))
            if all(math.isfinite(v) for v in residuals):
                errors[predicted['candidate_action']].append(max(residuals))
        counts[role] = {action:len(values) for action, values in errors.items()}
        uncertainties[role] = {action:max(values) for action, values in errors.items() if len(values)>=3}
    return dict(baseline_run_id=run_id, targets=targets, uncertainty_gamma=uncertainties, paired_candidates=counts,
                method='max initial ADS/probe residual across complete paired candidates; minimum three per side and action')


def passive_report(stage):
    rows = stage['records']
    summary = stage['summary']
    events = defaultdict(list)
    for row in rows:
        events[row['action']].append(row)
    scans = [row['scan'] for row in events['seed_search']+events['branch_scan_complete']]
    scans.extend(row['growth_report']['seed'] for row in events['trunk_probe_ready'])
    return dict(stop_reason=summary['stop_reason'], performance_pass=summary['performance_pass'],
        acceptance=summary['acceptance'], point_details=summary['point_details'],
        selected_rounds=[dict(round=r['generation'], topology=r['topology'], candidate=r.get('candidate_id'),
                              points=r['metrics']['response']['points']) for r in rows
                         if r.get('selected') and r.get('generation',0)>0 and 'topology' in r],
        direction_skipped=sum(r.get('status')=='skipped_direction' for r in events['smith_candidate_order']),
        full_candidate_ads_entries=len(events['candidate_ads_start']),
        solver_budget=events['solver_budget'][-1], time_breakdown=summary['time_breakdown'],
        trial_count=sum(s['numeric_search_count'] for s in scans)+sum(r['scan_count'] for r in events['bias_growth']),
        probes=sum(r.get('probe_calls',1) for r in events['seed_probe']+events['bias_probe']+events['smith_probe']
                   if r.get('status')=='completed'))


def audit_skips(baseline, experimental):
    """Only compare genuinely identical parent and initial candidate netlists."""
    def key(row):
        return row['generation'], row['parent_sha256'], row['candidate_action'], row['candidate_sha256']

    paired = defaultdict(list)
    for row in baseline['records']:
        if row['action']=='smith_candidate_order':
            paired[key(row)].append(row['candidate_id'])
    completed = {r['generation'] for r in baseline['records'] if r['action']=='round_complete'}
    selected = {(r.get('generation'),r['candidate_id']) for r in baseline['records']
                if r.get('selected') and r.get('candidate_id')}
    outcomes = {r['candidate_id']:r for r in baseline['records']
                if r['action'] in ('trunk','branch') and r.get('candidate_id') and 'success' in r}
    result = []
    for row in experimental['records']:
        if row.get('status') != 'skipped_direction':
            continue
        matches = paired.get(key(row),[])
        comparable = [outcomes[x] for x in matches if x in outcomes]
        generation = row['generation']
        result.append(dict(candidate_id=row['candidate_id'], round=generation, baseline_candidates=matches,
            baseline_selected=(any((generation,cid) in selected for cid in matches)
                               if comparable and generation in completed else None),
            baseline_ads=[dict(candidate_id=r['candidate_id'], success=r['success'],
                               max_distance=r.get('max_distance'), hard_pass=r.get('hard_pass')) for r in comparable]))
    return result


def run_comparison(*, check_only=False):
    contract = preflight()
    if check_only:
        print(json.dumps(contract, ensure_ascii=False, indent=2))
        return
    from pipeline_launch import STAGES, _run_parallel_passive
    from license_manager import ensure_license

    batch = f'{datetime.now():%Y%m%d_%H%M%S}_{uuid.uuid4().hex[:8]}'
    folder = WORK/'compare'/batch
    folder.mkdir(parents=True, exist_ok=False)
    contract_path = folder/'contract.json'
    atomic_write_json(str(contract_path),contract)

    def status(state, phase, **extra):
        atomic_write_json(str(folder/'status.json'),dict(state=state, phase=phase, batch=batch,
            time=datetime.now().astimezone().isoformat(), **extra))

    def environment(group):
        return dict(os.environ, MY_OPT_ALGORITHM_VERSION='v41', MY_OPT_RUN_ID=f'{batch}-{group}',
                    MY_OPT_EXPERIMENT_GROUP=group, MY_OPT_EXPERIMENT_CONTRACT=str(contract_path),
                    MY_OPT_ADS_WORK_DIR=str(folder/group/'03_joint_evaluation'/'ads_runs'),
                    PYTHONIOENCODING='utf-8', PYTHONUNBUFFERED='1')

    phase = 'license'
    status('RUNNING', phase)
    try:
        ensure_license(force_check=True)
        passive = {}
        calibration_path = folder/'direction_calibration.json'
        for group in ('A','B'):
            phase = f'{group}_passive'
            status('RUNNING', phase)
            env = environment(group)
            destinations = {stage:folder/group/name for stage,name,_ in STAGE_INFO.values()}
            stage_args = {}
            for role,(stage,_,_) in STAGE_INFO.items():
                stage_args[stage] = [TARGETS[role][1], contract['targets'][role]['target_path'],
                                     '--smith-mode',contract['smith_mode']]
                if group=='B':
                    stage_args[stage] += ['--direction-calibration',str(calibration_path)]
            _run_parallel_passive(STAGES[:2], ['--version','v41'], destinations,
                stage_args=stage_args, run_env=env, log_dir=folder/group/'logs')
            passive[group] = {role:validate_passive(folder/group,role,env['MY_OPT_RUN_ID'],group,contract)
                              for role in STAGE_INFO}
            if group=='A':
                atomic_write_json(str(calibration_path),calibrate(passive['A'],contract['targets'],env['MY_OPT_RUN_ID']))

        for role in STAGE_INFO:
            a,b = (passive[group][role]['start'] for group in ('A','B'))
            def start_points(row):
                return {p['freq_ghz']:complex(*(p.get('z_source') or p['z_actual']))
                        for p in row['metrics']['response']['points']}
            za,zb = start_points(a),start_points(b)
            coherent = (za.keys()==zb.keys()==set(config.target_freqs()) and all(
                abs((za[f]-50)/(za[f]+50)-(zb[f]-50)/(zb[f]+50))<=1e-10 for f in za))
            if a['sha256']!=b['sha256'] or not coherent:
                raise ValueError(f'A/B {role} 起点网表或逐频阻抗不一致，暂停联合评价')

        from pipeline_stage3_joint import _build_tunable_interface, cma_population_size
        phase = 'AB_handoff'
        population_size = max(cma_population_size(_build_tunable_interface(sides['in']['net'],sides['out']['net'])['n_vars'])
                              for sides in passive.values())
        report = dict(batch=batch, cma_population_size=population_size, groups={g:{role:passive_report(x) for role,x in sides.items()}
                                         for g,sides in passive.items()},
                      skip_audit={r:audit_skips(passive['A'][r],passive['B'][r]) for r in STAGE_INFO})
        comparison_path = folder/'comparison.json'
        atomic_write_json(str(comparison_path),report)
        for group in ('A','B'):
            phase = f'{group}_CMA_HB'
            status('RUNNING',phase)
            env = environment(group)
            nets = {r:validate_passive(folder/group,r,env['MY_OPT_RUN_ID'],group,contract) for r in STAGE_INFO}
            for role in STAGE_INFO:
                _, identity = read_explicit_target(contract['targets'][role]['target_path'],role)
                if identity != contract['targets'][role] or nets[role]['sha256']!=passive[group][role]['sha256']:
                    raise ValueError(f'{group} {role} 的目标或接力网表后来发生变化')
            dest = folder/group/'03_joint_evaluation'
            (dest/'handoff.json').parent.mkdir(parents=True,exist_ok=True)
            handoff = {r:dict(path=n['net'],sha256=n['sha256']) for r,n in nets.items()}
            atomic_write_json(str(dest/'handoff.json'),dict(run_id=env['MY_OPT_RUN_ID'],group=group,
                targets=contract['targets'],networks=handoff,cma_population_size=population_size))
            log = folder/group/'logs/stage3.log'
            print(f'{group} 组阶段三实时日志: {log}',flush=True)
            with log.open('w',encoding='utf8') as stream:
                subprocess.run([sys.executable,'-u',str(ROOT/'pipeline_stage3_joint.py'),'--version','v41',
                    '--input-net',nets['in']['net'],'--output-net',nets['out']['net'],'--out-dir',str(dest)],
                    cwd=ROOT,env=env,stdout=stream,stderr=subprocess.STDOUT,check=True)
            joint = json.loads((dest/'joint_eval_summary.json').read_bytes())
            if not reusable_result(joint) or joint.get('pipeline_run_id')!=env['MY_OPT_RUN_ID']:
                raise ValueError(f'{group} 组阶段三结果不完整或标识不匹配')
            report['groups'][group]['joint'] = {k:joint[k] for k in ('execution_complete','solver_valid',
                'performance_pass','acceptance','results','hb_objective','track_a_cmaes')}
            atomic_write_json(str(comparison_path),report)
        phase = 'plots'
        for group in ('A','B'):
            subprocess.run([sys.executable,str(ROOT/'tools/plot_smith_growth_trajectory.py'),
                            '--run-dir',str(folder/group)],cwd=ROOT,check=True)
        status('DONE','complete',comparison=str(comparison_path))
    except (Exception,KeyboardInterrupt) as exc:
        status('PAUSED',phase,error=f'{type(exc).__name__}: {exc}')
        raise
