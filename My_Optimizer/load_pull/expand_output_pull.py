"""Expand verified load-pull samples along qualified edges within a fixed R/X distance."""
import argparse
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime
import hashlib
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT), str(ROOT / 'core')]

import config
from license_manager import ensure_license
from physical_growth_dispatch import normalized_region_deficit
from target_guard import check_target, region_distance
from load_pull.expand_source_pull import read_json, run_frequency, save_json


def build_load_netlist(template, _load, freq, impedance, run_id):
    return template.build_netlist(impedance.real, impedance.imag, run_id, f0_ghz=freq)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--output-dir', type=Path, required=True)
    parser.add_argument('--max-outward-ohm', type=float, default=6.0)
    parser.add_argument('--budget', type=int, default=1800)
    parser.add_argument('--workers', type=int, choices=(1, 2), default=2)
    parser.add_argument('--offline', action='store_true')
    args = parser.parse_args()
    steps = args.max_outward_ohm / config.PULL_FINE_STEP_OHM
    if steps < 1 or abs(steps-round(steps)) > 1e-9 or args.budget < 1:
        parser.error('max outward distance must be a positive multiple of the fine-grid step')
    out = args.output_dir.resolve()
    if not out.is_relative_to(ROOT / 'work') or out == ROOT / 'work':
        parser.error('use an isolated subdirectory of My_Optimizer/work')
    valid, errors, baseline = check_target()
    if not valid:
        raise ValueError(f'原负载目标校验失败: {errors}')
    source_path = Path(ROOT / 'core' / config.Z_TRAJECTORY_FILE)
    summary = read_json(ROOT / 'results/01_output_network/output_summary.json')
    net = ROOT / 'results/01_output_network/best_3port_circuit.net'
    net_hash = hashlib.sha256(net.read_bytes()).hexdigest()
    if summary['version'] != 'v40' or net_hash != summary['candidates'][0]['sha256']:
        raise ValueError('输出网表与版本40阶段一摘要不一致')
    meta = baseline['metadata']
    if meta['reference_plane'] != 'package_drain' or meta['grid_step_ohm'] != config.PULL_FINE_STEP_OHM:
        raise ValueError('输出目标参考面或网格不一致')
    manifest = dict(target_sha256=hashlib.sha256(source_path.read_bytes()).hexdigest(),
                    output_sha256=net_hash, output_run_id=summary['run_id'],
                    max_outward_ohm=args.max_outward_ohm, grid_step_ohm=config.PULL_FINE_STEP_OHM,
                    pae_drop_pp=config.PULL_REGION_PAE_DROP_PP, pout_min_dbm=config.POUT_MIN_FLOOR,
                    gain_min_db=config.MIN_GAIN_REQUIRED_DB)
    out.mkdir(parents=True, exist_ok=True)
    manifest_path = out / 'manifest.json'
    if manifest_path.exists() and read_json(manifest_path) != manifest:
        raise ValueError('输出目录已用于其他目标或工况')
    save_json(manifest_path, manifest)
    if not args.offline:
        ensure_license(force_check=True)
    with ThreadPoolExecutor(max_workers=args.workers) as executor:
        jobs = []
        for old, actual in zip(baseline['trajectory'], summary['point_details'], strict=True):
            if old['freq_ghz'] != actual['freq_ghz']:
                raise ValueError('输出网络和目标频点不一致')
            jobs.append(executor.submit(run_frequency, out, old['freq_ghz'], None, old,
                                        complex(*actual['z_actual']), 0j, args.budget, old,
                                        args.offline, round(steps), build_load_netlist))
        solved = [job.result() for job in jobs]
    trajectory, stats = map(list, zip(*solved))
    actual = summary['point_details']

    def evaluate(points):
        response = [dict(p, distance=region_distance(complex(*p['z_actual']), t['region']))
                    for p, t in zip(actual, points, strict=True)]
        return normalized_region_deficit(response, points, config.PULL_FINE_STEP_OHM)

    before, after = evaluate(baseline['trajectory']), evaluate(trajectory)
    complete = not any(s['remaining_frontier_points'] or s['unresolved_hb_at_boundary'] for s in stats)
    for row, old, new in zip(stats, before['points'], after['points'], strict=True):
        row.update(old_distance=old['distance_gamma'], new_distance=new['distance_gamma'],
                   old_within_tolerance=old['normalized_excess'] == 0,
                   new_within_tolerance=new['normalized_excess'] == 0)
    metadata = dict(meta, scan_time=datetime.now().astimezone().isoformat(),
                    baseline_scan_time=meta['scan_time'], generating_script=str(Path(__file__).resolve()),
                    expansion_manifest=manifest,
                    hb_solver_calls=sum(s['new_fine_attempts'] for s in stats),
                    boundary_coverage={str(s['freq_ghz']): s['boundary'] for s in stats})
    if complete:
        path = out / 'load_target_expanded.json'
        save_json(path, dict(metadata=metadata, trajectory=trajectory))
        valid, errors, _ = check_target(str(path))
        if not valid:
            raise ValueError(f'输出扩窗目标校验失败: {errors}')
    save_json(out / 'comparison.json', dict(manifest=manifest, target_status='ready' if complete else 'incomplete',
              before=before, after=after, frequencies=stats))


if __name__ == '__main__':
    main()
