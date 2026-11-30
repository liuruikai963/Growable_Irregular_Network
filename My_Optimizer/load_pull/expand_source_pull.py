"""Resumable source-pull expansion and fixed-network comparison on a 0.5-ohm grid."""
import argparse
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime
import hashlib
import json
import math
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT), str(ROOT/'core')]

import config
from ads_hb_simulator import ADSHBSimulator
from gate_target_guard import TARGET, check_gate_target_validity, source_netlist
from license_manager import ensure_license
from load_pull.ads_loadpull_simulator import ADSLoadPullSimulator
from network_contract import source_targets_at_gate
from physical_growth_dispatch import normalized_region_deficit
from target_guard import check_target, region_distance, region_from_samples, scan_evidence


def read_json(path):
    return json.loads(Path(path).read_text(encoding='utf8'))


def save_json(path, payload):
    temporary = path.with_suffix('.tmp')
    temporary.write_text(json.dumps(payload, ensure_ascii=False, indent=2, allow_nan=False), encoding='utf8')
    temporary.replace(path)


def performance_valid(sample):
    return (sample.get('success') and 0 < sample['pae'] <= 100 and
            sample['pout'] >= config.POUT_MIN_FLOOR and sample['gain'] >= config.MIN_GAIN_REQUIRED_DB)


def adjacent(cells, grid):
    return {(r+dr, x+dx) for r,x in cells for dr,dx in ((1,0),(-1,0),(0,1),(0,-1))
            if grid((r+dr, x+dx)).real>0}


def expanded_metadata(baseline, manifest, out, stats):
    journal_rows = [json.loads(line) for record in stats
                    for path in out.glob(f'{record["freq_ghz"]:.6f}_new_samples.jsonl')
                    for line in path.read_text(encoding='utf8').splitlines()]
    now = datetime.now().astimezone()
    first = min((datetime.fromisoformat(row['time']) for row in journal_rows), default=now)
    return dict(baseline, scan_time=now.isoformat(), generating_script=str(Path(__file__).resolve()),
                baseline_scan_time=baseline['scan_time'], hb_solver_calls=len(journal_rows),
                scan_elapsed_sec=(now-first).total_seconds(),
                solver_count_scope='supplemental_hb_calls_including_exact_impedance_diagnostics',
                boundary_coverage={str(s['freq_ghz']):s['boundary'] for s in stats}, expansion_manifest=manifest)


def run_frequency(out, freq, load, old, actual, shift, budget, reuse=None, offline=False, max_rings=1,
                  netlist_builder=None):
    raw = read_json(old['samples_file'])
    old_fine = [s for s in raw if s['phase']=='fine' and s['success']]
    step = config.PULL_FINE_STEP_OHM
    origin = complex(old_fine[0]['r'], old_fine[0]['x'])
    prefix = f'{freq:.6f}'
    journal = out/f'{prefix}_new_samples.jsonl'
    solver_dir = out/'ads'/prefix
    new = [json.loads(line) for line in journal.read_text(encoding='utf8').splitlines()] if journal.exists() else []

    def key(z):
        return round((z.real-origin.real)/step), round((z.imag-origin.imag)/step)

    def grid(cell):
        return origin + step * complex(*cell)

    def sample_key(s):
        z = complex(s['r'], s['x'])
        cell = key(z)
        if abs(grid(cell)-z)>1e-6:
            raise ValueError(f'{freq:g} GHz 原始细扫与 {step:g} Ω 网格不一致')
        return cell

    known = {sample_key(s):s for s in old_fine+new if s['phase']=='fine'}
    local_x, local_y = (actual-shift-origin).real/step, (actual-shift-origin).imag/step
    nearby = {(r,x) for r in (math.floor(local_x),math.ceil(local_x))
              for x in (math.floor(local_y),math.ceil(local_y)) if grid((r,x)).real>0}
    old_peak = max(s['pae'] for s in old['region'])
    coarse = set()
    for sample in raw:
        if sample['phase']=='coarse' and performance_valid(sample) and sample['pae']>=old_peak-config.PULL_REGION_PAE_DROP_PP:
            z = complex(sample['r'], sample['x'])
            cell = key(z)
            if abs(grid(cell)-z)<1e-6:
                coarse.add(cell)

    r_min, r_max = min(s['r'] for s in old_fine), max(s['r'] for s in old_fine)
    x_min, x_max = min(s['x'] for s in old_fine), max(s['x'] for s in old_fine)

    def outside(r, x):
        return not (r_min-1e-8<=r<=r_max+1e-8 and x_min-1e-8<=x<=x_max+1e-8)

    if not offline:
        solver_dir.mkdir(parents=True, exist_ok=True)
        sim = ADSHBSimulator(ads_root=config.ADS_ROOT, cgh40_lib_path=config.CGH40_LIB_PATH,
                             work_dir=str(solver_dir), vds=config.VDS_VOLTAGE, vgs=config.VGS_VOLTAGE, clean_temp=True)
        template = ADSLoadPullSimulator(work_dir=str(solver_dir))

    def measure(z, phase):
        run_id = f'sp41_{int(round(freq*1e6))}_{len(new):05d}'
        sample = dict(phase=phase,r=z.real,x=z.imag,run_id=run_id,pin_available_dbm=config.PIN_DBM,
                      time=datetime.now().astimezone().isoformat())
        builder = netlist_builder or source_netlist
        result = sim.simulate_netlist(builder(template, load, freq, z, run_id), run_id)
        values = dict(pae=result.pae_at_33,pout=result.pout_at_33,gain=result.gain_at_33,pdc=result.pdc_at_33)
        if result.success and all(math.isfinite(v) for v in values.values()):
            sample.update(values,success=True,error='')
        else:
            sample.update(success=False,error=result.error_msg or 'HB 指标非有限')
        with journal.open('a',encoding='utf8') as stream:
            stream.write(json.dumps(sample,ensure_ascii=False,allow_nan=False)+'\n')
        new.append(sample)
        return sample

    actual_test = next((s for s in new if s['phase']=='actual_diagnostic'),None)
    if reuse is None and actual_test is None and (actual-shift).real>0:
        actual_test = measure(actual-shift, 'actual_diagnostic')
        print(f'[{freq:g} GHz] 当前阻抗原点诊断 {actual_test}',flush=True)

    def frontier():
        region = region_from_samples(known.values())
        border = adjacent({sample_key(s) for s in region},grid)
        unresolved = sum(k in known and not known[k]['success'] for k in border|nearby|coarse)
        return region, (border|nearby|coarse)-known.keys(), unresolved

    def priority(cell):
        return (cell not in nearby, region_distance(grid(cell)+shift,[{'r':actual.real,'x':actual.imag}]), cell)

    count = sum(s['phase']=='fine' for s in new)
    reused = {}
    if reuse is None:
        region, pending, failures = frontier()
        while pending and count<budget:
            cell = min(pending,key=priority)
            known[cell] = measure(grid(cell),'fine')
            count += 1
            region, pending, failures = frontier()
            if count%25==0 or not known[cell]['success']:
                print(f'[{freq:g} GHz] 补扫 {count}/{budget} · 合格 {len(region)} · 待确认 {len(pending)}',flush=True)
    else:
        cached = {sample_key(s):s for archive_point in (reuse if isinstance(reuse,list) else [reuse])
                  for s in read_json(archive_point['samples_file'])
                  if s['phase']=='fine' and s['success'] and outside(s['r'],s['x'])}
        journal_points = {sample_key(s):s for s in new if s['phase']=='fine'}
        known = {sample_key(s):s for s in old_fine}
        i_min,j_min = key(complex(r_min,x_min))
        i_max,j_max = key(complex(r_max,x_max))

        def ring_number(cell):
            i,j = cell
            return max(i_min-i,i-i_max,0) + max(j_min-j,j-j_max,0)

        pending, failed, rings = set(), set(), []
        region = region_from_samples(known.values())
        for number in range(1,max_rings+1):
            ring = {cell for cell in adjacent({sample_key(s) for s in region},grid) if ring_number(cell)==number}
            if not ring:
                break
            for cell in sorted(ring):
                sample = journal_points.get(cell)
                if sample is None and cell in cached:
                    sample = reused[cell] = cached[cell]
                if not offline and count<budget and (sample is None or not sample['success']):
                    sample = measure(grid(cell),'fine')
                    count += 1
                if sample is not None:
                    known[cell] = sample
            missing = ring-known.keys()
            invalid = {k for k in ring & known.keys() if not known[k]['success']}
            pending.update(missing)
            failed.update(invalid)
            region = region_from_samples(known.values())
            rings.append(dict(ring=number,points=len(ring),reused=len(ring & reused.keys()),
                              pending=len(missing),failed=len(invalid)))
            if not offline and (missing or invalid):
                break
        failures = len(failed)

    samples = out/f'{prefix}_samples.json'
    save_json(samples,raw+list(reused.values())+new)
    # This supplies an isolated candidate target, including explicit boundary status.
    point = dict(old, region=region, samples_file=str(samples),scan_evidence=scan_evidence(samples))
    peak = max(region,key=lambda s:s['pae'])
    point.update(r_opt=peak['r'],x_opt=peak['x'])
    old_set = {sample_key(s) for s in old['region']}
    new_set = {sample_key(s) for s in region}
    stats = dict(freq_ghz=freq, new_fine_attempts=count, old_qualified=len(old_set),qualified=len(new_set),
                 newly_qualified=len(new_set-old_set),old_qualified_removed=len(old_set-new_set),
                 outside_old_fine_window=sum(outside(q['r'],q['x']) for q in region),
                 failed_new_fine=sum(s['phase']=='fine' and not s['success'] for s in new),
                 remaining_frontier_points=len(pending),unresolved_hb_at_boundary=failures,
                 boundary='open' if pending or failures else 'closed_on_sampled_grid',
                 peak_pae=peak['pae'],actual_tee11_hb=actual_test,
                 actual_passes_hb=bool(actual_test and performance_valid(actual_test) and
                                       actual_test['pae']>=peak['pae']-config.PULL_REGION_PAE_DROP_PP))
    if reuse is not None:
        stats.update(boundary='bounded_to_one_ring' if max_rings==1 else 'bounded_to_max_outward_ohm',
                     ring_points=sum(r['points'] for r in rings),reused_ring_points=len(reused),rings=rings,
                     pending_ring_ohm=[[grid(c).real,grid(c).imag] for c in sorted(pending)],
                     failed_ring_ohm=[[grid(c).real,grid(c).imag] for c in sorted(failed)])
    save_json(out/f'{prefix}_summary.json',stats)
    print(f'[{freq:g} GHz] 合格 {len(old_set)} → {len(new_set)} · 扫描边界 {stats["boundary"]}',flush=True)
    return point,stats


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--output-dir',type=Path,required=True)
    parser.add_argument('--budget',type=int,default=500,help='cumulative new fine samples per frequency')
    parser.add_argument('--workers',type=int,choices=(1,2),default=2)
    parser.add_argument('--reuse-from','--one-ring-from',type=Path,
                        help='verified archived expansion target used to reuse HB samples')
    parser.add_argument('--also-reuse-from',type=Path,
                        help='additional verified target, preferred for overlapping samples')
    parser.add_argument('--max-outward-ohm',type=float,
                        help='maximum grid distance outside the original fine window (default: one grid step with --reuse-from)')
    parser.add_argument('--offline',action='store_true',help='inventory and reuse archived HB samples without invoking ADS')
    args=parser.parse_args()
    if args.budget<1:
        parser.error('--budget must be positive')
    if (args.offline or args.max_outward_ohm is not None or args.also_reuse_from) and not args.reuse_from:
        parser.error('--offline and --max-outward-ohm require --reuse-from')
    max_rings = 1
    if args.max_outward_ohm is not None:
        distance = args.max_outward_ohm/config.PULL_FINE_STEP_OHM
        if not math.isfinite(distance) or distance<1 or not math.isclose(distance,round(distance),abs_tol=1e-9):
            parser.error('--max-outward-ohm must be a positive multiple of the fine grid step')
        max_rings = round(distance)
    out=args.output_dir.resolve()
    if not out.is_relative_to(ROOT/'work') or out==ROOT/'work':
        parser.error('use an isolated subdirectory of My_Optimizer/work')
    valid, errors, _ = check_target()
    if not valid:
        raise ValueError(f'负载目标校验失败: {errors}')
    valid,errors=check_gate_target_validity(TARGET)
    if not valid:
        raise ValueError(f'原输入目标校验失败: {errors}')
    base=read_json(TARGET)
    actual_summary=read_json(ROOT/'results/02_input_network/input_summary.json')
    candidate=actual_summary['candidates'][0]
    net=ROOT/'results/02_input_network/best_input_circuit.net'
    if actual_summary.get('version')!='v40' or hashlib.sha256(net.read_bytes()).hexdigest()!=candidate['sha256']:
        raise ValueError('输入网表与版本40阶段二摘要不一致')
    if base['metadata']['grid_step_ohm']!=config.PULL_FINE_STEP_OHM:
        raise ValueError('源牵引原细扫步长与当前配置不一致')
    old_gate=source_targets_at_gate(base['trajectory'])
    manifest=dict(source_target_sha256=hashlib.sha256(TARGET.read_bytes()).hexdigest(),input_sha256=candidate['sha256'],
                  input_run_id=actual_summary['run_id'],pae_drop_pp=config.PULL_REGION_PAE_DROP_PP,
                  pout_min_dbm=config.POUT_MIN_FLOOR,gain_min_db=config.MIN_GAIN_REQUIRED_DB,
                  grid_step_ohm=config.PULL_FINE_STEP_OHM)
    archive = None
    if args.reuse_from:
        archive_path = args.reuse_from.resolve()
        ok, errors = check_gate_target_validity(archive_path)
        if not ok:
            raise ValueError(f'归档输入目标校验失败: {errors}')
        archive = read_json(archive_path)
        archive_manifest = archive['metadata']['expansion_manifest']
        if any(archive_manifest.get(k) != manifest[k] for k in
               ('source_target_sha256','pae_drop_pp','pout_min_dbm','gain_min_db','grid_step_ohm')):
            raise ValueError('归档补扫与原目标或性能门限不一致')
        manifest.update(expansion='one_ring',archive_target_sha256=hashlib.sha256(archive_path.read_bytes()).hexdigest())
        if max_rings>1:
            manifest.update(expansion='bounded_rings',max_outward_ohm=max_rings*config.PULL_FINE_STEP_OHM,
                            max_outward_rings=max_rings)
    extra_archive = None
    if args.also_reuse_from:
        extra_path = args.also_reuse_from.resolve()
        ok, errors = check_gate_target_validity(extra_path)
        if not ok:
            raise ValueError(f'第二份归档输入目标校验失败: {errors}')
        extra_archive = read_json(extra_path)
        extra_manifest = extra_archive['metadata']['expansion_manifest']
        if any(extra_manifest.get(k) != manifest[k] for k in
               ('source_target_sha256','pae_drop_pp','pout_min_dbm','gain_min_db','grid_step_ohm')):
            raise ValueError('第二份归档补扫与原目标或性能门限不一致')
        manifest['additional_archive_target_sha256'] = hashlib.sha256(extra_path.read_bytes()).hexdigest()
    out.mkdir(parents=True,exist_ok=True)
    manifest_path=out/'manifest.json'
    if manifest_path.exists() and read_json(manifest_path)!=manifest:
        raise ValueError('补扫目录已用于不同工况或基准')
    save_json(manifest_path,manifest)
    if not args.offline:
        ensure_license(force_check=True)
    loads={f:complex(r,x) for f,r,x in base['metadata']['load_boundary']['fundamental_ohm']}
    with ThreadPoolExecutor(max_workers=args.workers) as executor:
        jobs=[]
        reuse_points = archive['trajectory'] if archive else [None]*len(old_gate)
        extra_points = extra_archive['trajectory'] if extra_archive else [None]*len(old_gate)
        for old,gate,actual,reuse,extra in zip(base['trajectory'],old_gate,actual_summary['point_details'],reuse_points,extra_points,strict=True):
            f=old['freq_ghz']
            if f!=actual['freq_ghz'] or gate['reference_plane']!='gate_after_stabilizer' or (extra and f!=extra['freq_ghz']):
                raise ValueError('源目标与现有网表频点或参考面不一致')
            shift=complex(gate['r_opt']-old['r_opt'],gate['x_opt']-old['x_opt'])
            jobs.append(executor.submit(run_frequency,out,f,loads[f],old,complex(*actual['z_source']),shift,args.budget,
                                        [reuse,extra] if extra else reuse,args.offline,max_rings))
        solved=[job.result() for job in jobs]
    trajectory,stats=map(list,zip(*solved))
    gate=source_targets_at_gate(trajectory)
    actual=actual_summary['point_details']
    def evaluate(target):
        points=[dict(p,distance=region_distance(complex(*p['z_source']),t['region'])) for p,t in zip(actual,target,strict=True)]
        return normalized_region_deficit(points,target,config.PULL_FINE_STEP_OHM)
    before,after=evaluate(old_gate),evaluate(gate)
    for a,b,c in zip(stats,before['points'],after['points'],strict=True):
        a.update(old_distance=b['distance_gamma'],new_distance=c['distance_gamma'],
                 old_within_tolerance=b['normalized_excess']==0,new_within_tolerance=c['normalized_excess']==0)
    complete = not archive or not any(s['remaining_frontier_points'] or s['unresolved_hb_at_boundary'] for s in stats)
    if complete:
        save_json(out/'source_target_expanded.json',dict(metadata=expanded_metadata(base['metadata'],manifest,out,stats),
            trajectory=trajectory,points={str(p['freq_ghz']):dict(region=p['region'],
                z_source=dict(re=p['r_opt'],im=p['x_opt'])) for p in trajectory}))
    save_json(out/'comparison.json',dict(manifest=manifest,old_max_distance=max(p['old_distance'] for p in stats),
        new_max_distance=max(p['new_distance'] for p in stats),before=before,after=after,frequencies=stats,
        target_status='ready' if complete else 'incomplete'))


if __name__=='__main__':
    main()
