"""固定理想负载的 source-pull；探针仅作初值，不生成虚拟目标。"""
import hashlib
import json
import math
import re
import subprocess
import time
from datetime import datetime
from pathlib import Path
import config
from ads_hb_simulator import ADSHBSimulator
from license_manager import ensure_license
from target_guard import region_from_samples,scan_evidence,ensure_target
from common.target_signature import build_metadata, validate_payload
from ideal_tuner import source_drive_netlist, source_boundary, MODEL, REFERENCE_PLANE

ROOT = Path(__file__).resolve().parents[1]
TARGET = ROOT/'core/broadband_gate_z_trajectory.json'


def output_path(path=None):
    return Path(path) if path else ROOT/'results/01_output_network/best_3port_circuit.net'


def load_context():
    """已校验的逐频负载目标是源牵引的对侧边界。"""
    trajectory = ensure_target(verbose=False)
    points = []
    for freq in config.target_freqs():
        matching = [p for p in trajectory if abs(float(p['freq_ghz']) - freq) < 1e-7]
        if len(matching) != 1:
            raise ValueError(f'{freq} GHz 缺少唯一负载目标，不能外推')
        p = matching[0]
        z = complex(float(p['r_opt']), float(p['x_opt']))
        if not math.isfinite(abs(z)) or z.real <= 0:
            raise ValueError(f'{freq} GHz 理想负载目标无效')
        points.append([freq, z.real, z.imag])
    return {'fundamental_ohm': points,
            'load_harmonics_ohm': source_boundary()['load_harmonics_ohm']}


def check_gate_target_validity(traj_path, out_net_path=None):
    if not Path(traj_path).is_file():
        return False,['源目标不存在']
    try:
        data=json.loads(Path(traj_path).read_text(encoding='utf8'))
        ok,reasons=validate_payload(data,config.PIN_DBM,config.VDS_VOLTAGE,config.VGS_VOLTAGE,
            config.DEVICE_MODEL,config.TARGET_BAND,config.TARGET_GRID_STEP_MAX_OHM)
        meta=data['metadata']
        expected={'target_type':'source_terminal_region','reference_plane':REFERENCE_PLANE,
            'model_sha256':hashlib.sha256(Path(config.CGH40_LIB_PATH).read_bytes()).hexdigest(),
            'substrate':[config.SUB_ER,config.SUB_H_MM,config.COPPER_T_MM,config.SUB_TAND],
            'load_boundary':load_context(),
            'freq_list':list(config.target_freqs()),'hb_order':config.HB_ORDER,
            'r_stab':config.IN_R_STAB_OHM,'c_stab_pf':config.IN_C_STAB_PF,
            'source_boundary':source_boundary(), 'tuner':MODEL}
        reasons += [f'源目标 {k} 不一致' for k,v in expected.items() if meta.get(k)!=v]
        if any(not p.get('region') for p in data.get('trajectory',[])): reasons.append('缺少源区域')
        for point in data.get('trajectory',[]):
            if point.get('scan_evidence')!=scan_evidence(point['samples_file']): reasons.append('源扫描样本或范围归档不一致')
        return ok and not reasons,reasons
    except (OSError,ValueError,KeyError,TypeError) as exc:
        return False,[str(exc)]


def _probe_z(dump, freq):
    match=re.search(r'\* Vectorset name:\s*"HB1.HB1.HB"(.*?)(?=\* Vectorset name:|\Z)',dump,re.S)
    if not match: raise ValueError('缺少HB频谱vectorset')
    dump=match[0]
    header=dump.split('----------')[0]
    indices={m[2]:int(m[1]) for m in re.finditer(r'^\s*(\d+):\s+"([^"\n]+)"',header,re.M)}
    lines=dump.splitlines()
    for i,line in enumerate(lines):
        m=re.match(r'^\s*1:\s+([\d.eE+-]+)\s*$',line)
        if m and abs(float(m[1])/1e9-freq)<1e-5:
            def val(name):
                raw=lines[i+1+indices[name]].strip('() \t')
                return complex(*map(float,raw.split(',')))
            z=val('N_tee11')/val('I_tee_probe.i')
            if not math.isfinite(abs(z)) or z.real<=0: raise ValueError('无效栅端探针阻抗')
            return z
    raise RuntimeError('未找到有变量名依据的栅端基波 V/I；不使用常数兜底')


def source_netlist(sim,load_z,freq,z,run):
    text=sim.build_netlist(load_z.real,load_z.imag,run,f0_ghz=freq)
    text,count=re.subn(r'Port:PORT1.*?Short:L_gate_choke[^\n]*',
        lambda match:source_drive_netlist(freq,z),text,flags=re.S)
    if count!=1: raise ValueError('source-pull 未找到唯一共享源测试台，拒绝产生混合边界')
    return text


def extract_gate_z_trajectory(out_net_path=None,force_rescan=False,verbose=True):
    ok,reasons=check_gate_target_validity(TARGET)
    if ok and not force_rescan: return json.loads(TARGET.read_text(encoding='utf8'))
    started=time.perf_counter()
    solver_calls=0
    ensure_license()
    boundary=load_context()
    from load_pull.ads_loadpull_simulator import ADSLoadPullSimulator
    work=ROOT/'runs/source_pull';work.mkdir(parents=True,exist_ok=True)
    sim=ADSHBSimulator(ads_root=config.ADS_ROOT,cgh40_lib_path=config.CGH40_LIB_PATH,
        work_dir=str(work),vds=config.VDS_VOLTAGE,vgs=config.VGS_VOLTAGE,clean_temp=False)
    load_sim=ADSLoadPullSimulator(work_dir=str(work))
    cache_conditions=dict(load_boundary=boundary,source_boundary=source_boundary(),
        model_sha256=hashlib.sha256(Path(config.CGH40_LIB_PATH).read_bytes()).hexdigest(),
        freq_list=list(config.target_freqs()),hb_order=config.HB_ORDER,
        grid=config.PULL_FINE_STEP_OHM,config_band=list(config.TARGET_BAND))
    cache_signature=hashlib.sha256(json.dumps(cache_conditions,sort_keys=True).encode()).hexdigest()
    trajectory=[];points={}
    for freq, load_r, load_x in boundary['fundamental_ohm']:
        load_z=complex(load_r,load_x)
        sample_dir=ROOT/'load_pull/runs'/('source_ideal_'+cache_signature[:16]);sample_dir.mkdir(parents=True,exist_ok=True)
        sample_path=sample_dir/f'{freq:.6f}_samples.json'
        samples=[]
        if sample_path.is_file() and not force_rescan:
            try:
                loaded = json.loads(sample_path.read_text(encoding='utf8'))
                if isinstance(loaded, list):
                    samples = [s for s in loaded if s.get('success')]
            except Exception:
                pass
        def evaluate(z,phase):
            nonlocal solver_calls
            for s in samples:
                if phase != 'probe' and abs(s['r'] - z.real) < 1e-4 and abs(s['x'] - z.imag) < 1e-4 and s.get('success'):
                    class _CachedRes:
                        success = True
                        error_msg = ''
                        pae_at_33 = s['pae']
                        pout_at_33 = s['pout']
                        gain_at_33 = s['gain']
                        pdc_at_33 = s['pdc']
                    return s.get('run_id', f'sp_{int(freq*1e6)}_{phase}_0'), _CachedRes()
            time.sleep(0.04)
            run=f'sp_{int(freq*1e6)}_{phase}_{len(samples)}'
            try:
                solver_calls+=1
                result=sim.simulate_netlist(source_netlist(load_sim,load_z,freq,z,run),run)
            except Exception as exc:
                samples.append({'phase':phase,'r':z.real,'x':z.imag,'success':False,'error':str(exc),
                    'run_id':run,'pin_available_dbm':config.PIN_DBM})
                sample_path.write_text(json.dumps(samples,indent=2,ensure_ascii=False),encoding='utf8')
                raise
            sample={'phase':phase,'r':z.real,'x':z.imag,'success':result.success,'error':result.error_msg,
                'pae':result.pae_at_33,'pout':result.pout_at_33,'gain':result.gain_at_33,
                'pdc':result.pdc_at_33,'pin_available_dbm':config.PIN_DBM}
            if result.success:
                sample['pin_delivered_w']=10**((result.pout_at_33-30)/10)-result.pae_at_33/100*result.pdc_at_33
            samples.append(sample)
            if not result.success:
                sample_path.write_text(json.dumps(samples,indent=2,ensure_ascii=False),encoding='utf8')
                raise RuntimeError(f'{freq} GHz source-pull ADS失败，已保存 {sample_path}: {result.error_msg}')
            return run,result
        run,probe=evaluate(50+0j,'probe')
        if not probe.success: raise RuntimeError(f'{freq} GHz 栅端初值探针失败: {probe.error_msg}')
        dump=subprocess.run([sim.dsdump_exe,str(work/(run+'.ds'))],env=sim.env,
            capture_output=True,text=True,errors='replace',timeout=30)
        if dump.returncode: raise RuntimeError(dump.stderr)
        zin=_probe_z(dump.stdout,freq); seed=zin.conjugate()
        # probe 的50Ω值仅作诊断；已验证样本仍可参与区域筛选。
        radius=config.SOURCE_PULL_RADIUS_OHM; step=config.SOURCE_PULL_COARSE_STEP_OHM
        for expansion in range(config.SOURCE_PULL_MAX_EXPANSIONS+1):
            rs=[max(config.PULL_FINE_STEP_OHM,seed.real-radius)+i*step for i in range(int(2*radius/step)+1)]
            xs=[seed.imag-radius+i*step for i in range(int(2*radius/step)+1)]
            existing={(round(s['r'],6),round(s['x'],6)) for s in samples}
            for r in rs:
                for x in xs:
                    if (round(r,6),round(x,6)) not in existing: evaluate(complex(r,x),'coarse')
            valid=[s for s in samples if s['success']]
            if not valid: raise RuntimeError(f'{freq} GHz source-pull 无有效点')
            best=max(valid,key=lambda s:s['pae']-20*max(0,config.POUT_MIN_FLOOR-s['pout']))
            edge=best['r']<=min(rs)+step/2 or best['r']>=max(rs)-step/2 or best['x']<=min(xs)+step/2 or best['x']>=max(xs)-step/2
            if not edge: break
            radius*=2
        fine=config.PULL_FINE_STEP_OHM
        for i in range(-4,5):
            for j in range(-4,5):
                z=complex(best['r']+i*fine,best['x']+j*fine)
                if z.real>0: evaluate(z,'fine')
        sample_path.write_text(json.dumps(samples,indent=2,ensure_ascii=False),encoding='utf8')
        region=region_from_samples(samples); preferred=max(region,key=lambda s:s['pae'])
        trajectory.append({'freq_ghz':freq,'r_opt':preferred['r'],'x_opt':preferred['x'],
            'region':region,'samples_file':str(sample_path),'scan_evidence':scan_evidence(sample_path),
            'probe_z_in':{'re':zin.real,'im':zin.imag}})
        points[str(freq)]={'z_source':{'re':preferred['r'],'im':preferred['x']},'region':region}
        print(f'[source-pull] {freq:.6f} GHz: {len(samples)} samples, {len(region)} preferred points',flush=True)
    meta=build_metadata(config.PIN_DBM,config.VDS_VOLTAGE,config.VGS_VOLTAGE,config.DEVICE_MODEL,
        config.target_freqs(),config.PULL_FINE_STEP_OHM,datetime.now().isoformat(),'gate_target_guard.py',config.TARGET_BAND)
    meta.update(target_type='source_terminal_region',reference_plane=REFERENCE_PLANE,
        model_sha256=hashlib.sha256(Path(config.CGH40_LIB_PATH).read_bytes()).hexdigest(),
        substrate=[config.SUB_ER,config.SUB_H_MM,config.COPPER_T_MM,config.SUB_TAND],
        load_boundary=boundary,
        freq_points_ghz=list(config.target_freqs()),target_band_ghz=list(config.TARGET_BAND),
        hb_order=config.HB_ORDER,r_stab=config.IN_R_STAB_OHM,c_stab_pf=config.IN_C_STAB_PF,
        source_boundary=source_boundary(),tuner=MODEL,power_definition='available_at_external_50ohm',
        source_harmonics='independent_configured_impedances',gate_bias='ideal_DC_feed_at_Tee11',
        pae_drop_pp=config.PULL_REGION_PAE_DROP_PP,hb_solver_calls=solver_calls,
        scan_elapsed_sec=time.perf_counter()-started,
        solver_count_scope='this_scan_only_cached_samples_excluded')
    payload={'metadata':meta,'trajectory':trajectory,'points':points}
    TARGET.write_text(json.dumps(payload,indent=2,ensure_ascii=False),encoding='utf8')
    return payload
