"""独立对照：偏置左对齐、有圆角，比较谐波支路接头有无补铜。

只写入 results/output_junction_ablation/<时间戳>/；不改原始结果与主流水线。
"""
import argparse
import hashlib
import json
import math
import shutil
import subprocess
import sys
import time
from pathlib import Path

from shapely.geometry import Point
from shapely.ops import unary_union

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(Path(__file__).resolve().parent))
sys.path.insert(0, str(ROOT / 'core'))
import config
from ads_hb_simulator import ADSHBSimulator
from board_geometry import apply_board_fillets, network_layout, validate_port_contacts
from network_contract import band_average, junctions
from pipeline_stage4_em_filleted import (board_hb_netlist, check_hfss_messages,
    stage4_fingerprint, validate_convergence, validate_touchstone, write_hfss_script)
from version_manager import atomic_write_json
sys.path.insert(0, str(ROOT/'tools'))
from preview_left_aligned_bias import make_board

STAGE3 = ROOT / 'results/03_joint_evaluation'
OUTPUT = ROOT / 'results/output_junction_ablation'


def digest(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def geometry(output_text, filleted):
    """移除所有三通矩形，仅保留原始微带矩形；端口参考面不移动。"""
    net = network_layout(output_text, 'out', lumped_pads=False)
    copper = unary_union(list(net['segments'].values()))
    net['polygons'] = list(copper.geoms) if copper.geom_type == 'MultiPolygon' else [copper]
    board = dict(networks=[net], polygons=net['polygons'], bounds=copper.bounds,
                 name='Output_NoPatch_Fillet' if filleted else 'Output_NoPatch_Rect')
    before = config.CORNER_STYLE
    try:
        config.CORNER_STYLE = 'filleted' if filleted else 'rectangular'
        board = apply_board_fillets(board)
    finally:
        config.CORNER_STYLE = before
    return board


def geometry_report(board):
    net = board['networks'][0]
    copper = unary_union(net['polygons'])
    sections = []
    for junction in junctions(net['graph']):
        trunk = unary_union([net['segments'][c] for c in junction['main']])
        root = net['segments'][junction['branch']]
        contact = trunk.intersection(root)
        root_width = float(net['graph'].components[junction['branch']].params['W'])
        sections.append(dict(node=junction['net'], branch=junction['branch'],
            distance_mm=float(trunk.distance(root)), intersection_type=contact.geom_type,
            contact_length_mm=float(contact.length), contact_area_mm2=float(contact.area),
            branch_width_mm=root_width, touching=bool(trunk.intersects(root))))
    try:
        validate_port_contacts(net)
        ports_ok, error = True, None
    except ValueError as exc:
        ports_ok, error = False, str(exc)
    return dict(copper_islands=len(net['polygons']), ports_contact=ports_ok, port_error=error,
        all_three_ports_same_island=any(all(poly.covers(Point(p['x'], p['y']))
            for p in net['ports']) for poly in net['polygons']), junctions=sections,
        note='接头线段接触为补铜及圆角前检查；P1/P3参考面随偏置左对齐改变；与阶段三电气等效尚未验证')


def save_geometry(board, path):
    atomic_write_json(str(path), dict(polygons=[list(p.exterior.coords) for p in board['polygons']],
        holes=[[list(h.coords) for h in p.interiors] for p in board['polygons']],
        ports=[p for net in board['networks'] for p in net['ports']], bounds=list(board['bounds'])))


def run_hfss(board, folder):
    script, snp = write_hfss_script(board, folder)
    started = time.monotonic()
    with (folder / 'hfss_solver.log').open('w', encoding='utf8') as log:
        proc = subprocess.Popen([config.EM_EXE_PATH, '-ng', '-RunScriptAndExit', str(script)],
            cwd=folder, stdout=log, stderr=subprocess.STDOUT,
            creationflags=getattr(subprocess, 'CREATE_NO_WINDOW', 0))
        try:
            while proc.poll() is None:
                check_hfss_messages(folder)
                if time.monotonic() - started > config.EM_TIMEOUT_SECONDS:
                    raise TimeoutError('HFSS 求解超时')
                print(f'{folder.name}: HFSS 已运行 {time.monotonic()-started:.0f} 秒', flush=True)
                time.sleep(15)
        except BaseException:
            if proc.poll() is None:
                subprocess.run(['taskkill', '/PID', str(proc.pid), '/T', '/F'], capture_output=True)
            raise
    if proc.returncode:
        raise RuntimeError(f'HFSS 退出码 {proc.returncode}')
    check_hfss_messages(folder)
    delta = validate_convergence(folder)
    qc = validate_touchstone(snp, 3)
    return snp, dict(**qc, max_delta_s=delta)


def run_hb(board, snp, ip, op, folder):
    start = min(0.0, config.PIN_DBM - 1.0)
    step = (config.PIN_DBM-start) / math.ceil((config.PIN_DBM-start)/2.0)
    sim = ADSHBSimulator(ads_root=config.ADS_ROOT, cgh40_lib_path=config.CGH40_LIB_PATH,
        work_dir=str(folder / 'ads_runs'), pin_start=start, pin_stop=config.PIN_DBM,
        pin_step=step, hb_order=config.EM_HB_ORDER, clean_temp=False, retry_license=False)
    points = []
    for f in config.target_freqs():
        run_id = f'output_em_{f:.6f}'
        net, contract = board_hb_netlist(sim, board, snp, ip, op, f, run_id=run_id)
        atomic_write_json(str(folder / 'port_dc_contract.json'), contract)
        result = sim.simulate_netlist(net, run_id=run_id)
        if not result.success:
            raise RuntimeError(f'ADS/HB {f} GHz 失败: {result.error_msg}')
        vals = (result.pae_at_33, result.pout_at_33, result.pdc_at_33)
        if (abs(result.selected_pin-config.PIN_DBM)>1e-8 or not all(map(math.isfinite, vals))
                or vals[2]<=0 or not 0<=vals[0]<=100):
            raise ValueError(f'{f} GHz 的 HB 输出无效')
        raw_log = folder / 'ads_runs' / (run_id+'_data') / 'logFile.txt'
        log = raw_log.read_text(encoding='utf8', errors='replace') if raw_log.is_file() else ''
        point = dict(freq_ghz=f, pin_dbm=config.PIN_DBM, pae=vals[0], pout=vals[1],
            pdc=vals[2], gain=vals[1]-config.PIN_DBM,
            pin_accepted_w=result.pin_accepted_w[result.pin_dbm.index(result.selected_pin)],
            hb_truncation_warning='An HB truncation error may be present' in log,
            hb_log_present=raw_log.is_file())
        points.append(point)
        atomic_write_json(str(folder / 'ads_points.json'), points)
        print(f'{folder.name}: {f:.2f} GHz PAE={vals[0]:.2f}% Pout={vals[1]:.2f} dBm', flush=True)
    return points


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.parse_args()
    ip, op = STAGE3/'best_joint_input_circuit.net', STAGE3/'best_joint_output_circuit.net'
    reference = json.loads((STAGE3/'joint_eval_summary.json').read_text(encoding='utf8'))
    fingerprint = stage4_fingerprint(ip, op)
    recorded = reference.get('provenance', {}).get('netlists', {})
    if reference.get('state') != 'DONE' or any(recorded.get(str(p)) != digest(p) for p in (ip,op)):
        raise ValueError('阶段三摘要与输入/输出网表不一致，禁止混用')
    folder = OUTPUT / (time.strftime('%Y%m%d_%H%M%S') + f'_{time.time_ns()%1000000000:09d}')
    folder.mkdir(parents=True, exist_ok=False)
    # 许可诊断只写到本次实验，避免修改主流程的状态文件。
    import license_manager
    license_manager.FAILURE_PATH = folder/'ads_license_failure.json'
    ip_copy, op_copy = folder/ip.name, folder/op.name
    shutil.copy2(ip, ip_copy); shutil.copy2(op, op_copy)
    atomic_write_json(str(folder/'manifest.json'), dict(stage3_summary=str(STAGE3/'joint_eval_summary.json'),
        fingerprint=fingerprint,
        device_model_path=str(config.CGH40_LIB_PATH), device_model_sha256=digest(config.CGH40_LIB_PATH),
        experiment_script_sha256=digest(__file__), input_model='stage3 ADS', hb_order=config.EM_HB_ORDER,
        note='两组均偏置左对齐、有圆角、P1/P3同位置；与旧阶段四参考面不同，须各自重新提取S3P'))
    results = {}
    name = None
    try:
        text = op_copy.read_text(encoding='utf8')
        boards = {name: make_board(text, True, branch_patches=patch) for name,patch in
                  [('no_branch_patch', False), ('branch_patch', True)]}
        if (boards['no_branch_patch'][0]['networks'][0]['ports'] != boards['branch_patch'][0]['networks'][0]['ports']
                or boards['no_branch_patch'][1] != boards['branch_patch'][1]):
            raise ValueError('两组端口或偏置位置不一致，禁止比较')
        for name, patch in [('no_branch_patch', False), ('branch_patch', True)]:
            case = folder/name
            case.mkdir()
            board, offset = boards[name]
            board['name'] = 'Branch_Patched' if patch else 'Branch_Unpatched'
            geom = geometry_report(board)
            geom.update(branch_patches=patch, bias_offset_mm=offset, rounded=True)
            save_geometry(board, case/'geometry_preview.json')
            atomic_write_json(str(case/'geometry_check.json'), geom)
            if not geom['ports_contact'] or not geom['all_three_ports_same_island']:
                results[name] = dict(state='GEOMETRY_BLOCKED', geometry=geom)
                atomic_write_json(str(case/'summary.json'), results[name])
                print(name+': 端口未完整接触或三端口不在同一铜岛，保留几何并跳过该组', flush=True)
                continue
            snp, qc = run_hfss(board, case)
            points = run_hb(board, snp, ip_copy, op_copy, case)
            results[name] = dict(state='DONE', geometry=geom, s3p=str(snp), s3p_sha256=digest(snp),
                em_qc=qc, points=points, pae_mean=band_average(config.target_freqs(),[p['pae'] for p in points]),
                pae_min=min(p['pae'] for p in points), pout_min=min(p['pout'] for p in points),
                note='固定30 dBm；存在截断警告的结果须先做阶数收敛复核')
            atomic_write_json(str(case/'summary.json'), results[name])
            if digest(ip_copy)!=fingerprint['input_sha256'] or digest(op_copy)!=fingerprint['output_sha256']:
                raise RuntimeError('实验期间网表快照发生变化')
    except BaseException as exc:
        atomic_write_json(str(folder/'summary.json'), dict(state='PAUSED', current_case=name,
            error=f'{type(exc).__name__}: {exc}', cases=results))
        raise
    state = 'DONE' if all(v['state']=='DONE' for v in results.values()) else 'PARTIAL_GEOMETRY_BLOCKED'
    comparisons = {}
    for first, second in [('no_branch_patch', 'branch_patch')]:
        if results[first]['state'] == results[second]['state'] == 'DONE':
            comparisons[second+'_minus_'+first] = [dict(freq_ghz=a['freq_ghz'],
                delta_pae_pp=b['pae']-a['pae'], delta_pout_db=b['pout']-a['pout'],
                delta_gain_db=b['gain']-a['gain']) for a,b in zip(results[first]['points'], results[second]['points'])]
    atomic_write_json(str(folder/'summary.json'), dict(state=state, cases=results, comparisons=comparisons))
    print(f'实验完成：{state}，结果目录 {folder}', flush=True)


if __name__ == '__main__':
    main()
