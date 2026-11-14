"""独立实验：复用支路补铜输出 S3P，提取输入 S3P 并做双网 HB。"""
import argparse
import json
import math
import shutil
import sys
import time
from pathlib import Path

from shapely.geometry import Polygon
from shapely.ops import unary_union

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(Path(__file__).resolve().parent))
sys.path.insert(0, str(ROOT / 'core'))
import config
import license_manager
from ads_hb_simulator import ADSHBSimulator
from board_geometry import validate_port_contacts
from dual_em import input_board, dual_hb_netlist
from network_contract import band_average
from pipeline_stage4_em_filleted import board_hb_netlist, stage4_fingerprint, validate_touchstone, validate_convergence
from test_output_junction_ablation import digest, run_hfss, save_geometry
from version_manager import atomic_write_json
sys.path.insert(0, str(ROOT / 'tools'))
from preview_left_aligned_bias import make_board

BASE = ROOT / 'results/output_junction_ablation/20261101_172326_258658700'
DEST = ROOT / 'results/dual_em_branch_patch'


def prepare():
    manifest = json.loads((BASE / 'manifest.json').read_text(encoding='utf8'))
    prior = json.loads((BASE / 'branch_patch/summary.json').read_text(encoding='utf8'))
    ip, op = (BASE / 'best_joint_input_circuit.net', BASE / 'best_joint_output_circuit.net')
    snp = BASE / 'branch_patch/Branch_Patched.s3p'
    fingerprint = stage4_fingerprint(ip, op)
    recorded = manifest['fingerprint']
    if prior['state'] != 'DONE' or digest(snp) != prior['s3p_sha256']:
        raise ValueError('输出对照组未完成或 S3P 哈希不匹配')
    for key in ('input_sha256', 'output_sha256', 'config', 'freqs_ghz'):
        if fingerprint[key] != recorded[key]:
            raise ValueError(f'输出对照组与当前实验条件不一致: {key}')
    if digest(config.CGH40_LIB_PATH) != manifest['device_model_sha256']:
        raise ValueError('器件模型与输出对照组不一致')
    validate_touchstone(snp, 3)
    out, _ = make_board(op.read_text(encoding='utf8'), True, branch_patches=True)
    saved = json.loads((BASE / 'branch_patch/geometry_preview.json').read_text(encoding='utf8'))
    old = unary_union([Polygon(shell, holes) for shell, holes in zip(saved['polygons'], saved['holes'])])
    if (unary_union(out['polygons']).symmetric_difference(old).area > 1e-9 or
            out['networks'][0]['ports'] != saved['ports']):
        raise ValueError('重建输出几何或端口与已求解对照组不一致')
    inp, src, dst = input_board(ip.read_text(encoding='utf8'))
    validate_port_contacts(inp['networks'][0])
    return ip, op, snp, inp, out, src, dst, prior, fingerprint


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--reuse-input-hfss', default=str(ROOT / 'results/04_em_filleted_validation/output_3port/20261101_140838/input_3port'),
                        help='复用已收敛且几何哈希完全一致的输入网络 HFSS 目录')
    parser.add_argument('--force-hfss', action='store_true', help='强制从零重新求解输入 HFSS')
    args = parser.parse_args()
    ip, op, snp, inp, out, src, dst, prior, fingerprint = prepare()
    folder = DEST / (time.strftime('%Y%m%d_%H%M%S') + f'_{time.time_ns()%1000000000:09d}')
    folder.mkdir(parents=True, exist_ok=False)
    license_manager.FAILURE_PATH = folder / 'ads_license_failure.json'
    ip_copy, op_copy, out_copy = folder / ip.name, folder / op.name, folder / snp.name
    for source, target in ((ip, ip_copy), (op, op_copy), (snp, out_copy)):
        shutil.copy2(source, target)
    save_geometry(inp, folder / 'input_geometry.json')
    save_geometry(out, folder / 'output_geometry.json')
    report = dict(state='RUNNING', baseline=str(BASE / 'branch_patch/summary.json'),
        output_s3p_sha256=digest(out_copy), fingerprint=fingerprint, points=[],
        scope='输入和输出分别提取三端口，不包含两网板级互耦；输入采用现有阶段四圆角及三通几何',
        baseline_hb_truncation_warning=any(p['hb_truncation_warning'] for p in prior['points']))
    atomic_write_json(str(folder / 'summary.json'), report)
    try:
        case = folder / 'input_hfss'
        case.mkdir()
        reused = False
        if args.reuse_input_hfss and not args.force_hfss:
            reuse_dir = Path(args.reuse_input_hfss).resolve()
            snp_src = reuse_dir / 'Input_Network_3Port.s3p'
            geom_src = reuse_dir / 'board_geometry.json'
            conv_src = reuse_dir / 'convergence.csv'
            if snp_src.is_file() and conv_src.is_file() and geom_src.is_file():
                d_src = json.loads(geom_src.read_text(encoding='utf8'))
                d_curr = json.loads((folder / 'input_geometry.json').read_text(encoding='utf8'))
                if d_src['polygons'] == d_curr['polygons'] and d_src['ports'] == d_curr['ports'] and d_src['bounds'] == d_curr['bounds']:
                    shutil.copy2(snp_src, case / snp_src.name)
                    shutil.copy2(conv_src, case / conv_src.name)
                    if (reuse_dir / 'solve_output_3port.log').is_file():
                        shutil.copy2(reuse_dir / 'solve_output_3port.log', case / 'solve_output_3port.log')
                    input_snp = case / snp_src.name
                    delta = validate_convergence(case)
                    qc = validate_touchstone(input_snp, 3)
                    qc['max_delta_s'] = delta
                    report.update(input_s3p=str(input_snp), input_s3p_sha256=digest(input_snp), input_em_qc=qc, reused_input_hfss=str(reuse_dir))
                    reused = True
                    print(f'已确认输入网几何 100% 吻合，成功复用同源收敛 S3P：{snp_src} (Pass 7, max delta S = {delta:.6f})', flush=True)
        if not reused:
            input_snp, qc = run_hfss(inp, case)
            report.update(input_s3p=str(input_snp), input_s3p_sha256=digest(input_snp), input_em_qc=qc)
        start = min(0.0, config.PIN_DBM - 1.0)
        step = (config.PIN_DBM-start) / math.ceil((config.PIN_DBM-start)/2.0)
        sim = ADSHBSimulator(ads_root=config.ADS_ROOT, cgh40_lib_path=config.CGH40_LIB_PATH,
            work_dir=str(folder / 'ads_runs'), pin_start=start, pin_stop=config.PIN_DBM,
            pin_step=step, hb_order=config.EM_HB_ORDER, clean_temp=False, retry_license=False)
        for f, base in zip(config.target_freqs(), prior['points']):
            if abs(f-base['freq_ghz']) > 1e-8:
                raise ValueError('对照频点不一致')
            rid = f'dual_em_{f:.6f}'
            net, contract = dual_hb_netlist(board_hb_netlist, sim, inp, out, input_snp,
                out_copy, ip_copy, op_copy, f, src, dst, rid)
            atomic_write_json(str(folder / 'port_dc_contract.json'), contract)
            result = sim.simulate_netlist(net, run_id=rid)
            if not result.success:
                raise RuntimeError(f'ADS/HB {f} GHz 失败: {result.error_msg}')
            vals = (result.pae_at_33, result.pout_at_33, result.pdc_at_33)
            if (abs(result.selected_pin-config.PIN_DBM)>1e-8 or not all(map(math.isfinite, vals))
                    or vals[2]<=0 or not 0<=vals[0]<=100):
                raise ValueError(f'{f} GHz HB 输出无效')
            log = folder / 'ads_runs' / (rid+'_data') / 'logFile.txt'
            txt = log.read_text(encoding='utf8', errors='replace') if log.is_file() else ''
            point = dict(freq_ghz=f, pin_dbm=result.selected_pin, pae=vals[0], pout=vals[1],
                pdc=vals[2], gain=vals[1]-config.PIN_DBM,
                pin_accepted_w=result.pin_accepted_w[result.pin_dbm.index(result.selected_pin)],
                hb_log_present=log.is_file(), hb_truncation_warning='An HB truncation error may be present' in txt,
                delta_pae_pp=vals[0]-base['pae'], delta_pout_db=vals[1]-base['pout'])
            report['points'].append(point)
            atomic_write_json(str(folder / 'summary.json'), report)
            print(f'{f:.2f} GHz: PAE={vals[0]:.2f}% Pout={vals[1]:.2f} dBm', flush=True)
        if any(digest(p) != fingerprint[k] for p,k in ((ip_copy,'input_sha256'),(op_copy,'output_sha256'))):
            raise ValueError('阶段三网表快照发生变化')
        report.update(state='DONE', pae_mean=band_average(config.target_freqs(), [p['pae'] for p in report['points']]),
            pae_min=min(p['pae'] for p in report['points']), pout_min=min(p['pout'] for p in report['points']))
    except BaseException as exc:
        report.update(state='PAUSED', error=f'{type(exc).__name__}: {exc}')
        raise
    finally:
        atomic_write_json(str(folder / 'summary.json'), report)
    print(f"实验完成：{folder}", flush=True)


if __name__ == '__main__':
    main()
