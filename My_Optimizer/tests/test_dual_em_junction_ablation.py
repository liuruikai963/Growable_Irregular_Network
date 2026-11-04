"""独立双网对照：两侧偏置端边缘对齐、圆角，分别测试支路无补铜和补铜。"""
import json
import math
import shutil
import sys
import time
from pathlib import Path

from shapely.affinity import translate
from shapely.geometry import box, Polygon
from shapely.ops import unary_union

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(Path(__file__).resolve().parent))
sys.path.insert(0, str(ROOT / 'core'))
import config
import license_manager
from ads_hb_simulator import ADSHBSimulator
from board_geometry import apply_board_fillets, validate_port_contacts
from dual_em import input_board, dual_hb_netlist
from network_contract import band_average, junctions, port_net
from pipeline_stage4_em_filleted import board_hb_netlist, stage4_fingerprint, validate_touchstone
from test_output_junction_ablation import digest, run_hfss, save_geometry
from version_manager import atomic_write_json
sys.path.insert(0, str(ROOT / 'tools'))
from preview_left_aligned_bias import make_board

BASE = ROOT / 'results/output_junction_ablation/20261101_172326_258658700'
DEST = ROOT / 'results/dual_em_junction_ablation'
CASES = (('no_branch_patch', False), ('branch_patch', True))


def input_geometry(text, patched, align_source_branch=False):
    board, src, dst = input_board(text)
    net = board['networks'][0]
    graph = net['graph']
    tees = junctions(graph)
    bias_tee = next(j for j in tees if j['net'] == dst and 'bias' in j['branch'].lower())
    bias = bias_tee['branch']
    # 栅侧主干结束于三通节点；偏置右边缘与该端面重合。
    dx = net['coords'][dst][0] - net['segments'][bias].bounds[2]
    for cid in net['segments']:
        if 'bias' in cid.lower():
            net['segments'][cid] = translate(net['segments'][cid], xoff=dx)
    source_shift = 0.0
    if align_source_branch:
        source_tee = next(j for j in tees if j['net'] == src)
        root = source_tee['branch']
        if 'bias' in root.lower(): raise ValueError('输入端支路不是谐波支路')
        source_shift = net['coords'][src][0] - net['segments'][root].bounds[0]
        branch_ids, nodes = {root}, set(graph.comp_to_nets[root]) - {src}
        while True:
            found = {cid for cid in net['segments'] if cid not in branch_ids
                     and any(k in cid.lower() for k in ('sis', 'stub', 'trap'))
                     and nodes.intersection(graph.comp_to_nets[cid])}
            if not found: break
            branch_ids.update(found)
            nodes.update(n for cid in found for n in graph.comp_to_nets[cid] if n != src)
        for cid in branch_ids:
            net['segments'][cid] = translate(net['segments'][cid], xoff=source_shift)
    for p in net['ports']:
        if p['net'] in (src, dst): p['x'] = net['coords'][p['net']][0]
        if p['net'] == port_net(graph, 'bias'): p['x'] += dx
    metal = list(net['segments'].values())
    if patched:
        for j in tees:
            if 'bias' in j['branch'].lower(): continue
            x, y = net['coords'][j['net']]
            if j['net'] == src: x += source_shift
            width, root = max(j['widths'][:2]), j['widths'][2]
            patch = box(x-root/2, y-width/2, x+root/2, y+width/2)
            # RF 端三通只保留参考面以网络内部的部分，保持两组端口面一致。
            if j['net'] == src:
                reference_x = net['coords'][src][0]
                patch = patch.intersection(box(reference_x, y-width, x+root, y+width))
            metal.append(patch)
    copper = unary_union(metal)
    net['polygons'] = list(copper.geoms) if copper.geom_type == 'MultiPolygon' else [copper]
    if len(net['polygons']) != 1: raise ValueError('输入网络铜箔不是单一连通岛')
    validate_port_contacts(net)
    result = dict(networks=[net], polygons=net['polygons'], bounds=copper.bounds, name='Input_Network_3Port')
    result = apply_board_fillets(result)
    validate_port_contacts(net)
    return result, src, dst, dx


def prepare():
    manifest = json.loads((BASE / 'manifest.json').read_text(encoding='utf8'))
    ip, op = BASE / 'best_joint_input_circuit.net', BASE / 'best_joint_output_circuit.net'
    fp = stage4_fingerprint(ip, op)
    for key in ('input_sha256', 'output_sha256', 'config', 'freqs_ghz'):
        if fp[key] != manifest['fingerprint'][key]: raise ValueError(f'对照条件不一致: {key}')
    if digest(config.CGH40_LIB_PATH) != manifest['device_model_sha256']:
        raise ValueError('器件模型不一致')
    cases = {}
    for name, patched in CASES:
        source = BASE / name
        prior = json.loads((source / 'summary.json').read_text(encoding='utf8'))
        snp = Path(prior['s3p'])
        if prior['state'] != 'DONE' or digest(snp) != prior['s3p_sha256']:
            raise ValueError(f'{name} 输出 S3P 不可复用')
        validate_touchstone(snp, 3)
        out, _ = make_board(op.read_text(encoding='utf8'), True, branch_patches=patched)
        saved = json.loads((source / 'geometry_preview.json').read_text(encoding='utf8'))
        old = unary_union([Polygon(shell, holes) for shell,holes in zip(saved['polygons'], saved['holes'])])
        if (unary_union(out['polygons']).symmetric_difference(old).area > 1e-9 or
                out['networks'][0]['ports'] != saved['ports']):
            raise ValueError(f'{name} 输出铜箔或端口与对照不一致')
        inp, src, dst, dx = input_geometry(ip.read_text(encoding='utf8'), patched)
        cases[name] = dict(input=inp, output=out, src=src, dst=dst, dx=dx, snp=snp, prior=prior)
    if cases['no_branch_patch']['input']['networks'][0]['ports'] != cases['branch_patch']['input']['networks'][0]['ports']:
        raise ValueError('两组输入端口位置不同，禁止比较')
    return ip, op, fp, cases


def main():
    ip, op, fp, cases = prepare()
    folder = DEST / (time.strftime('%Y%m%d_%H%M%S') + f'_{time.time_ns()%1000000000:09d}')
    folder.mkdir(parents=True, exist_ok=False)
    license_manager.FAILURE_PATH = folder / 'ads_license_failure.json'
    ip_copy, op_copy = folder / ip.name, folder / op.name
    shutil.copy2(ip, ip_copy); shutil.copy2(op, op_copy)
    report = dict(state='RUNNING', fingerprint=fp, cases={},
        scope='两侧偏置端边缘对齐、圆角；支路接头是否补铜为组别差异；输入/输出分别提取，未包含同板互耦')
    name = None
    try:
        for name, patched in CASES:
            c = cases[name]; case = folder / name; case.mkdir()
            save_geometry(c['input'], case / 'input_geometry.json')
            save_geometry(c['output'], case / 'output_geometry.json')
            out_snp = case / c['snp'].name
            shutil.copy2(c['snp'], out_snp)
            item = dict(state='RUNNING', input_bias_shift_mm=c['dx'], output_s3p_sha256=digest(out_snp),
                output_baseline=str(BASE / name / 'summary.json'), points=[])
            report['cases'][name] = item
            atomic_write_json(str(folder/'summary.json'), report)
            inp_snp, qc = run_hfss(c['input'], case)
            item.update(input_s3p=str(inp_snp), input_s3p_sha256=digest(inp_snp), input_em_qc=qc)
            start = min(0.0, config.PIN_DBM-1.0)
            step = (config.PIN_DBM-start)/math.ceil((config.PIN_DBM-start)/2.0)
            sim = ADSHBSimulator(ads_root=config.ADS_ROOT, cgh40_lib_path=config.CGH40_LIB_PATH,
                work_dir=str(case/'ads_runs'), pin_start=start, pin_stop=config.PIN_DBM, pin_step=step,
                hb_order=config.EM_HB_ORDER, clean_temp=False, retry_license=False)
            for f, base in zip(config.target_freqs(), c['prior']['points']):
                if abs(f-base['freq_ghz'])>1e-8: raise ValueError('对照频点不一致')
                rid = f'dual_em_{f:.6f}'
                net, contract = dual_hb_netlist(board_hb_netlist, sim, c['input'], c['output'], inp_snp,
                    out_snp, ip_copy, op_copy, f, c['src'], c['dst'], rid)
                atomic_write_json(str(case/'port_dc_contract.json'), contract)
                result = sim.simulate_netlist(net, run_id=rid)
                if not result.success: raise RuntimeError(f'ADS/HB {f} GHz: {result.error_msg}')
                pae, pout, pdc = result.pae_at_33, result.pout_at_33, result.pdc_at_33
                if (abs(result.selected_pin-config.PIN_DBM)>1e-8 or not all(map(math.isfinite,(pae,pout,pdc)))
                        or pdc<=0 or not 0<=pae<=100): raise ValueError(f'{f} GHz HB 输出无效')
                log = case/'ads_runs'/(rid+'_data')/'logFile.txt'
                txt = log.read_text(encoding='utf8', errors='replace') if log.is_file() else ''
                item['points'].append(dict(freq_ghz=f, pin_dbm=result.selected_pin, pae=pae, pout=pout,
                    pdc=pdc, gain=pout-config.PIN_DBM,
                    pin_accepted_w=result.pin_accepted_w[result.pin_dbm.index(result.selected_pin)],
                    hb_log_present=log.is_file(), hb_truncation_warning='An HB truncation error may be present' in txt,
                    delta_pae_vs_input_ads_pp=pae-base['pae'], delta_pout_vs_input_ads_db=pout-base['pout']))
                atomic_write_json(str(folder/'summary.json'), report)
                print(f'{name} {f:.2f} GHz PAE={pae:.2f}% Pout={pout:.2f} dBm', flush=True)
            item.update(state='DONE', pae_mean=band_average(config.target_freqs(),[p['pae'] for p in item['points']]),
                        pae_min=min(p['pae'] for p in item['points']), pout_min=min(p['pout'] for p in item['points']))
            atomic_write_json(str(folder/'summary.json'), report)
        if any(digest(p) != fp[k] for p,k in ((ip_copy,'input_sha256'), (op_copy,'output_sha256'))):
            raise ValueError('实验期间网表快照发生变化')
        report['comparison'] = [dict(freq_ghz=a['freq_ghz'], delta_pae_pp=b['pae']-a['pae'],
            delta_pout_db=b['pout']-a['pout']) for a,b in zip(report['cases']['no_branch_patch']['points'],
                                                             report['cases']['branch_patch']['points'])]
        report['state'] = 'DONE'
    except BaseException as exc:
        if name in report['cases']: report['cases'][name]['state'] = 'PAUSED'
        report.update(state='PAUSED', current_case=name, error=f'{type(exc).__name__}: {exc}')
        raise
    finally:
        atomic_write_json(str(folder/'summary.json'), report)
    print(f"实验完成：{folder}", flush=True)


if __name__ == '__main__': main()
