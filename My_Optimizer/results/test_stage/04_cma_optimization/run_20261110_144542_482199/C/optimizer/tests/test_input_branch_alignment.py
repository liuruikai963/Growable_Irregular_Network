"""独立单组：补铜输入端支路左对齐，重提输入 S3P 并复用原输出 S3P。"""
import json
import math
import shutil
import time
from pathlib import Path
from shapely.geometry import Polygon
from shapely.ops import unary_union

import test_dual_em_junction_ablation as common
from test_output_junction_ablation import digest, run_hfss, save_geometry
from pipeline_stage4_em_filleted import board_hb_netlist, stage4_fingerprint, validate_touchstone
from dual_em import dual_hb_netlist
from ads_hb_simulator import ADSHBSimulator
from version_manager import atomic_write_json
import config
import license_manager

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(Path(__file__).resolve().parent))
BASE = ROOT/'results/dual_em_junction_ablation/20261101_191929_097112500'
DEST = ROOT/'results/input_branch_alignment'


def saved_copper(data):
    return unary_union([Polygon(s, h) for s, h in zip(data['polygons'], data['holes'])])


def prepare():
    ip, op, fp, cases = common.prepare()
    old = json.loads((BASE/'summary.json').read_text(encoding='utf8'))
    if old['state'] != 'DONE' or old['cases']['branch_patch']['state'] != 'DONE':
        raise ValueError('旧双S3P补铜组未完成')
    for key in ('input_sha256', 'output_sha256', 'config', 'freqs_ghz'):
        if fp[key] != old['fingerprint'][key]: raise ValueError(f'实验条件不一致: {key}')
    case = cases['branch_patch']
    for name, board in (('input',case['input']), ('output',case['output'])):
        data = json.loads((BASE/'branch_patch'/f'{name}_geometry.json').read_text(encoding='utf8'))
        if (saved_copper(data).symmetric_difference(unary_union(board['polygons'])).area > 1e-9 or
                data['ports'] != board['networks'][0]['ports']):
            raise ValueError(f'重建的原{name}几何或端口与上次实验不一致')
    old_snp = BASE/'branch_patch/Branch_Patched.s3p'
    if digest(old_snp) != old['cases']['branch_patch']['output_s3p_sha256'] or digest(old_snp) != digest(case['snp']):
        raise ValueError('原输出S3P不一致')
    validate_touchstone(old_snp, 3)
    board, src, dst, _ = common.input_geometry(ip.read_text(encoding='utf8'), True, align_source_branch=True)
    before, after = case['input']['networks'][0], board['networks'][0]
    if before['ports'] != after['ports']: raise ValueError('输入端口参考面不一致')
    tee = next(j for j in common.junctions(after['graph']) if j['net'] == src)
    if abs(after['segments'][tee['branch']].bounds[0] - after['coords'][src][0]) > 1e-9:
        raise ValueError('输入端支路左边缘与主干左边缘未对齐')
    moved = [cid for cid in before['segments'] if not before['segments'][cid].equals(after['segments'][cid])]
    if not moved or any(not any(k in cid.lower() for k in ('sis','stub','trap')) for cid in moved):
        raise ValueError('存在非支路微带移动或支路未移动')
    return ip,op,fp,case,old['cases']['branch_patch'],old_snp,board,src,dst,moved


def main():
    ip,op,fp,case,baseline,out_snp,inp,src,dst,moved = prepare()
    folder = DEST/(time.strftime('%Y%m%d_%H%M%S')+f'_{time.time_ns()%1000000000:09d}')
    folder.mkdir(parents=True,exist_ok=False)
    license_manager.FAILURE_PATH = folder/'ads_license_failure.json'
    ip_copy,op_copy,out_copy = folder/ip.name,folder/op.name,folder/out_snp.name
    for a,b in ((ip,ip_copy),(op,op_copy),(out_snp,out_copy)): shutil.copy2(a,b)
    save_geometry(inp,folder/'input_geometry.json')
    save_geometry(case['output'],folder/'output_geometry.json')
    report = dict(state='RUNNING', baseline=str(BASE/'summary.json'), fingerprint=fp,
        moved_components=moved, output_s3p_sha256=digest(out_copy), points=[],
        scope='仅输入RF端支路整体右移使根部左边缘对齐主干左端；保留支路补铜、圆角、端口及输出S3P；两网分别提取')
    atomic_write_json(str(folder/'summary.json'),report)
    try:
        em=folder/'input_hfss';em.mkdir()
        input_snp,qc=run_hfss(inp,em)
        report.update(input_s3p=str(input_snp),input_s3p_sha256=digest(input_snp),input_em_qc=qc)
        start=min(0.0,config.PIN_DBM-1.0)
        step=(config.PIN_DBM-start)/math.ceil((config.PIN_DBM-start)/2.0)
        sim=ADSHBSimulator(ads_root=config.ADS_ROOT,cgh40_lib_path=config.CGH40_LIB_PATH,
            work_dir=str(folder/'ads_runs'),pin_start=start,pin_stop=config.PIN_DBM,pin_step=step,
            hb_order=config.EM_HB_ORDER,clean_temp=False,retry_license=False)
        if len(baseline['points']) != len(config.target_freqs()): raise ValueError('基线频点数量不一致')
        for f,prev in zip(config.target_freqs(),baseline['points']):
            if abs(f-prev['freq_ghz'])>1e-8: raise ValueError('基线频点不一致')
            rid=f'input_branch_aligned_{f:.6f}'
            net,contract=dual_hb_netlist(board_hb_netlist,sim,inp,case['output'],input_snp,out_copy,
                ip_copy,op_copy,f,src,dst,rid)
            atomic_write_json(str(folder/'port_dc_contract.json'),contract)
            result=sim.simulate_netlist(net,run_id=rid)
            if not result.success: raise RuntimeError(f'ADS/HB {f} GHz: {result.error_msg}')
            pae,pout,pdc=result.pae_at_33,result.pout_at_33,result.pdc_at_33
            if (abs(result.selected_pin-config.PIN_DBM)>1e-8 or not all(map(math.isfinite,(pae,pout,pdc)))
                    or pdc<=0 or not 0<=pae<=100): raise ValueError(f'{f} GHz HB输出无效')
            log=folder/'ads_runs'/(rid+'_data')/'logFile.txt'
            txt=log.read_text(encoding='utf8',errors='replace') if log.is_file() else ''
            report['points'].append(dict(freq_ghz=f,pin_dbm=result.selected_pin,pae=pae,pout=pout,pdc=pdc,
                gain=pout-config.PIN_DBM,pin_accepted_w=result.pin_accepted_w[result.pin_dbm.index(result.selected_pin)],
                hb_log_present=log.is_file(),hb_truncation_warning='An HB truncation error may be present' in txt,
                delta_pae_pp=pae-prev['pae'],delta_pout_db=pout-prev['pout']))
            atomic_write_json(str(folder/'summary.json'),report)
            print(f'{f:.2f} GHz: PAE={pae:.2f}% Pout={pout:.2f} dBm',flush=True)
        if digest(ip_copy)!=fp['input_sha256'] or digest(op_copy)!=fp['output_sha256'] or digest(out_copy)!=digest(out_snp):
            raise ValueError('实验快照发生变化')
        report['state']='DONE'
    except BaseException as exc:
        report.update(state='PAUSED',error=f'{type(exc).__name__}: {exc}')
        raise
    finally:
        atomic_write_json(str(folder/'summary.json'),report)
    print(f'实验完成：{folder}',flush=True)


if __name__ == '__main__': main()
