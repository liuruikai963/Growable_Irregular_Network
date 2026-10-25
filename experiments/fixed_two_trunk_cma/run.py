"""Isolated, one-seed fixed-topology ADS/HB experiment; does not run the pipeline."""
import hashlib
import json
import math
import re
import subprocess
import sys
import time
import traceback
from datetime import datetime
from pathlib import Path

sys.dont_write_bytecode = True
sys.stdout.reconfigure(encoding="utf-8", errors="replace", line_buffering=True)
ROOT = Path(__file__).resolve().parents[2]
HERE = Path(__file__).resolve().parent
OPT = ROOT / "My_Optimizer"
sys.path[:0] = [str(OPT), str(OPT / "core")]

import cma
import numpy as np
import config
import license_manager
from ads_hb_simulator import ADSHBSimulator
from microstrip import lambda_g_mm, w_from_z0
from network_contract import band_average, refresh_netlist_junctions

MAX_GENERATIONS = 15
SEED = 42
WORK = HERE / "runs"
RESULTS = HERE / "results"
START = time.monotonic()
SOLVER_CALLS = 0
EVALUATIONS = 0
BEST = None


def save(path, value):
    path.write_text(json.dumps(value, ensure_ascii=False, indent=2, allow_nan=False), encoding="utf-8")


def protected_hashes():
    files = list(OPT.glob("*.py")) + list((OPT / "core").glob("*.py"))
    for folder in ("01_output_network", "02_input_network", "03_joint_evaluation", "04_em_filleted_validation"):
        files += [p for p in (OPT / "results" / folder).glob("*") if p.is_file()]
    return {str(p.relative_to(ROOT)): hashlib.sha256(p.read_bytes()).hexdigest() for p in files}


def skeleton(role):
    fc = math.sqrt(math.prod(config.TARGET_BAND))
    width = w_from_z0(50)
    length = lambda_g_mm(fc, width) * 0.05
    bw = 0.6 if role == "in" else 0.9
    bl = lambda_g_mm(fc, bw) / 4
    common = '\n'.join(f'Port:P{i} N_P{i} 0 Num={i} Z=50' for i in (1, 2, 3)) + '\n'
    if role == "in":
        elements = f'''C:C_Block_In N_P1 N_src C=15 pF
MLIN:TL_main_1 N_src N_mid W={width:.6f} mm L={length:.6f} mm Subst="MSub1"
MLIN:TL_main_2 N_mid N_stab W={width:.6f} mm L={length:.6f} mm Subst="MSub1"
MLIN:TL_bias N_stab N_P3 W={bw:.6f} mm L={bl:.6f} mm Subst="MSub1"
R:R_Stab N_stab N_P2 R=3 Ohm
C:C_Stab N_stab N_P2 C=15 pF
C:C_Bypass_Gate N_P3 0 C=15 pF
'''
    else:
        elements = f'''MLIN:TL_main_1 N_P1 N_mid W={width:.6f} mm L={length:.6f} mm Subst="MSub1"
MLIN:TL_main_2 N_mid N_rf W={width:.6f} mm L={length:.6f} mm Subst="MSub1"
MLIN:TL_bias N_P1 N_P3 W={bw:.6f} mm L={bl:.6f} mm Subst="MSub1"
C:C_Block N_rf N_P2 C=15 pF
C:C_Bypass N_P3 0 C=15 pF
'''
    return common + elements


def run_ads(sim, net, run_id):
    global SOLVER_CALLS
    net_path = WORK / f"{run_id}.net"
    if net_path.exists():
        raise RuntimeError(f"Run ID already exists; refusing cached result: {net_path}")
    net_path.write_text(net, encoding="utf-8")
    SOLVER_CALLS += 1
    started = time.time()
    proc = subprocess.run([sim.sim_exe, net_path.name], cwd=WORK, env=sim.env,
        capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=120,
        creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
    (WORK / f"{run_id}.stdout.txt").write_text(proc.stdout, encoding="utf-8")
    (WORK / f"{run_id}.stderr.txt").write_text(proc.stderr, encoding="utf-8")
    license_manager.check_solver_license(proc.returncode, proc.stdout, proc.stderr)
    if proc.returncode:
        raise RuntimeError(f"ADS solver exit={proc.returncode}, run={run_id}: {proc.stdout[-4000:]} {proc.stderr[-4000:]}")
    ds = WORK / f"{run_id}.ds"
    if not ds.is_file() or ds.stat().st_mtime < started - 2:
        raise RuntimeError(f"Fresh ADS dataset missing: {ds}")
    dump = subprocess.run([sim.dsdump_exe, str(ds)], cwd=WORK, env=sim.env,
        capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=60,
        creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
    (WORK / f"{run_id}.dump.txt").write_text(dump.stdout, encoding="utf-8")
    if dump.returncode:
        raise RuntimeError(f"ADS dataset export exit={dump.returncode}: {dump.stderr}")
    return dump.stdout


def hb(sim, in_path, out_path, freqs, run_id):
    net = sim.build_multi_freq_dual_network_hb_netlist(str(in_path), str(out_path), run_id, config.PIN_DBM)
    step = freqs[1] - freqs[0]
    net, count = re.subn(r"SweepPlan:Plan_Freq[^\n]*",
        f"SweepPlan:Plan_Freq Start={freqs[0]*1e9:.6f} Stop={freqs[-1]*1e9:.6f} Step={step*1e9:.6f}", net)
    assert count == 1
    net = re.sub(r"^RFfreq=.*$", f"RFfreq={freqs[0]} GHz", net, flags=re.M)
    # Add a zero-length current probe at the external drain reference plane.
    lines = [re.sub(r"\bN_drain\b", "N_d_net", line) if re.match(r"\w+:OUT_", line) else line for line in net.splitlines()]
    lines.append("Short:I_drain_conn N_drain N_d_net Mode=0 SaveCurrent=yes")
    data = run_ads(sim, "\n".join(lines) + "\n", run_id)
    parsed = sim._parse_multi_freq_hb_dsdump(data, pin_dbm=config.PIN_DBM, freq_list=freqs)
    rows = []
    for freq in freqs:
        result = parsed.get(round(freq, 4))
        if result is None or not result.success or not result.pout_dbm:
            raise RuntimeError(f"ADS HB missing/invalid frequency {freq}: {getattr(result, 'error_msg', '')}")
        pout = float(result.pout_at_33)
        pae = float(result.pae_at_33)
        pdc = float(result.pdc_at_33)
        if not all(math.isfinite(v) for v in (pout, pae, pdc)) or pdc <= 0 or not 0 <= pae <= 100:
            raise RuntimeError(f"Invalid physical HB metrics at {freq}: {pout}, {pae}, {pdc}")
        power = 10 ** ((pout - 30) / 10)
        pin_net = power - pae / 100 * pdc
        rows.append(dict(freq_ghz=freq, pin_available_dbm=config.PIN_DBM, pin_delivered_w=pin_net,
            pout_dbm=pout, gain_db=pout-config.PIN_DBM, pdc_w=pdc, pae_percent=pae,
            pae_available_percent=100*(power-10**((config.PIN_DBM-30)/10))/pdc,
            de_percent=100*power/pdc, zh2_ohm=result.z_drain_h2_ohm,
            waveform_overlap=result.waveform_overlap))
    paes = [r['pae_percent'] for r in rows]
    gains = [r['gain_db'] for r in rows]
    mean = band_average(freqs, paes)
    gain_mean = band_average(freqs, gains)
    pmin = min(r['pout_dbm'] for r in rows)
    gmin = min(gains)
    score = mean + config.CO_TUNE_WEIGHT_GAIN * gain_mean
    loss = -score + 50*max(0, config.MIN_GAIN_REQUIRED_DB-gmin)**2 + 50*max(0, config.POUT_MIN_FLOOR-pmin)**2
    return dict(loss=loss, score=score, pae_weighted=mean, pae_min=min(paes),
        pae_max=max(paes), pout_min=pmin, gain_min=gmin,
        passes_power_gain=pmin>=config.POUT_MIN_FLOOR and gmin>=config.MIN_GAIN_REQUIRED_DB, points=rows)


def stability(sim, in_path, out_path):
    elements = sim._transform_network_elements(sim._read_elements(str(in_path)), 'in')
    elements += sim._transform_network_elements(sim._read_elements(str(out_path)), 'out')
    net = '\n'.join([
        'Options ResourceUsage=yes UseNutmegFormat=no EnableOptim=no TopDesignName="stability"',
        f'model MSub1 MSUB H={config.SUB_H_MM} mm Er={config.SUB_ER} Mur=1 Cond={config.COPPER_COND} T={config.COPPER_T_MM} mm TanD={config.SUB_TAND}',
        '#uselib "CGH40_r6" , "CGH40010F_r6_CGH40_r6"',
        '"CGH40010F_r6_CGH40_r6":X1 N_gate N_drain 0 0 tcase=25 crth=5.0',
        'Port:P1 N_in_mat 0 Num=1 Z=50', 'Port:P2 N_rf_out 0 Num=2 Z=50',
        f'V_Source:VGS N_gbias_far 0 Type="V_DC" Vdc={config.VGS_VOLTAGE}',
        f'V_Source:VDS N_vdd_feed 0 Type="V_DC" Vdc={config.VDS_VOLTAGE}',
        *elements, 'SweepPlan:Plan1 Start=0.1 GHz Stop=6.0 GHz Step=0.05 GHz',
        'S_Param:SP1 SweepPlan="Plan1" CalcNoise=no'])
    data = run_ads(sim, net, 'stability')
    header = data.split('----------', 1)[0]
    names = {name: int(i) for i, name in re.findall(r'^\s*(\d+):\s+"([^"]+)"', header, re.M)}
    rows = []
    lines = data.splitlines()
    for i, line in enumerate(lines):
        match = re.match(r'^\s*\d+:\s+([\d.eE+-]+)\s*$', line)
        if not match:
            continue
        vals = []
        for following in lines[i+1:i+5]:
            pair = re.match(r'\s*\(([^,]+),\s*([^)]+)\)', following)
            if pair: vals.append(complex(float(pair[1]), float(pair[2])))
        if len(vals) != 4:
            continue
        s11, s12, s21, s22 = vals
        delta = s11*s22-s12*s21
        k = (1-abs(s11)**2-abs(s22)**2+abs(delta)**2)/(2*abs(s12*s21))
        b1 = 1+abs(s11)**2-abs(s22)**2-abs(delta)**2
        rows.append(dict(freq_ghz=float(match[1])/1e9,k=k,b1=b1,
            s11_db=20*math.log10(abs(s11)),s21_db=20*math.log10(abs(s21))))
    band = [r for r in rows if config.TARGET_BAND[0]-1e-6 <= r['freq_ghz'] <= config.TARGET_BAND[1]+1e-6]
    if not band:
        raise RuntimeError(f'SP parser found no in-band points; variables={names}')
    return dict(points=rows, k_min_band=min(r['k'] for r in band), k_min_full=min(r['k'] for r in rows),
        stable_in_band=all(r['k']>1 and r['b1']>0 for r in band))


def main():
    global EVALUATIONS, BEST
    WORK.mkdir(exist_ok=True)
    RESULTS.mkdir(exist_ok=True)
    license_manager.FAILURE_PATH = RESULTS / 'ads_license_failure.json'
    before = protected_hashes()
    save(RESULTS/'protected_hashes_before.json', before)
    (RESULTS/'config_snapshot.py').write_bytes((OPT/'config.py').read_bytes())
    freqs = list(config.target_freqs())
    sim = ADSHBSimulator(ads_root=config.ADS_ROOT, cgh40_lib_path=config.CGH40_LIB_PATH,
        work_dir=str(WORK), pin_start=config.PIN_DBM, pin_stop=config.PIN_DBM, clean_temp=False)
    originals = {role:skeleton(role) for role in ('in','out')}
    meta, x0, lower, upper = [], [], [], []
    limit = 299.792458/(2*config.JUNCTION_VALIDATE_TO_GHZ*math.sqrt(config.SUB_ER))
    for role, text in originals.items():
        for name, w, l in re.findall(r'MLIN:(\w+) [^\n]*?W=([\d.]+) mm L=([\d.]+) mm', text):
            for param, value in (('W',float(w)),('L',float(l))):
                lo = config.CO_TUNE_TL_W_MIN_MM if param=='W' else config.CO_TUNE_TL_L_MIN_MM
                hi = config.CO_TUNE_TL_W_MAX_MM if param=='W' else config.CO_TUNE_TL_L_MAX_MM
                on_tee = name=='TL_bias' or name==('TL_main_2' if role=='in' else 'TL_main_1')
                if param=='W' and on_tee: hi=min(hi,10*config.SUB_H_MM,limit-config.CO_TUNE_TL_W_MIN_MM-1e-5)
                meta.append(dict(role=role,name=name,param=param));x0.append(value);lower.append(lo);upper.append(hi)
    save(RESULTS/'manifest.json',dict(started_at=datetime.now().isoformat(),max_generations=MAX_GENERATIONS,
        seed=SEED,frequencies_ghz=freqs,pin_dbm=config.PIN_DBM,vds=config.VDS_VOLTAGE,vgs=config.VGS_VOLTAGE,
        topology='each network: two trunk TL + one bias TL; no tuning stubs',
        variables=meta,initial_values=x0,lower_bounds=lower,upper_bounds=upper,
        initialization='50-ohm neutral trunks, each 0.05 guided wavelength; quarter-wave bias',
        objective='same stage3 mean PAE + 0.5 mean gain, squared power/gain floor penalties',
        pae_definition='net delivered input power, with available-input PAE also reported',
        stability='final 0.1-6 GHz small-signal check, not a CMA fitness term',
        ads_license_spec=sim.env['ADS_LICENSE_FILE']))
    low=np.array(lower);span=np.array(upper)-low

    def evaluate(x, run_id, generation):
        global EVALUATIONS, BEST
        EVALUATIONS += 1
        texts = dict(originals)
        for v,m in zip(x,meta):
            pattern=rf'(MLIN:{m["name"]}\s+[^\n]*?\b{m["param"]}=)[\d.]+'
            texts[m['role']]=re.sub(pattern,lambda z:z[1]+f'{float(v):.6f}',texts[m['role']])
        try:
            compiled={role:refresh_netlist_junctions(text,role) for role,text in texts.items()}
        except ValueError as exc:
            record=dict(run_id=run_id,generation=generation,geometry_valid=False,error=str(exc),loss=1e6)
        else:
            paths={role:WORK/f'current_{role}.net' for role in compiled}
            for role,text in compiled.items(): paths[role].write_text(text,encoding='utf-8')
            result=hb(sim,paths['in'],paths['out'],freqs,run_id)
            record=dict(run_id=run_id,generation=generation,geometry_valid=True,parameters=list(map(float,x)),**result)
            if BEST is None or result['loss']<BEST['loss']:
                BEST=record
                for role,text in compiled.items(): (RESULTS/f'best_{role}.net').write_text(text,encoding='utf-8')
                save(RESULTS/'best.json',record)
                print(f'BEST {run_id}: PAE={result["pae_weighted"]:.2f}% min={result["pae_min"]:.2f}% Pout_min={result["pout_min"]:.3f} dBm loss={result["loss"]:.3f}',flush=True)
        with (RESULTS/'evaluations.jsonl').open('a',encoding='utf-8') as f:f.write(json.dumps(record,ensure_ascii=False,allow_nan=False)+'\n')
        save(RESULTS/'status.json',dict(state='RUNNING',generation=generation,evaluations=EVALUATIONS,solver_calls=SOLVER_CALLS,elapsed_seconds=time.monotonic()-START))
        return record

    print(f'START fixed two-trunk/one-bias CMA: {freqs}, Pin={config.PIN_DBM}, 12 variables, max {MAX_GENERATIONS} generations',flush=True)
    baseline=evaluate(x0,'baseline',0)
    save(RESULTS/'baseline.json',baseline)
    if not baseline['geometry_valid']: raise ValueError('Initial geometry invalid')
    es=cma.CMAEvolutionStrategy((np.array(x0)-low)/span,0.12,
        dict(bounds=[0,1],maxiter=MAX_GENERATIONS,popsize=max(8,4+int(3*math.log(len(x0)))),seed=SEED,
             verbose=-9,verb_log=0,verb_filenameprefix=str(RESULTS/'cma_')))
    generation=0
    while generation<MAX_GENERATIONS and not es.stop():
        generation+=1
        candidates=es.ask()
        losses=[evaluate(low+span*np.array(y),f'g{generation:02d}_i{i:02d}',generation)['loss'] for i,y in enumerate(candidates)]
        es.tell(candidates,losses)
        print(f'GEN {generation}/{MAX_GENERATIONS}: best-ever PAE={BEST["pae_weighted"]:.2f}% min={BEST["pae_min"]:.2f}% Pout_min={BEST["pout_min"]:.3f}, ADS calls={SOLVER_CALLS}',flush=True)
    final=hb(sim,RESULTS/'best_in.net',RESULTS/'best_out.net',freqs,'final_verify')
    dense=[round(config.TARGET_BAND[0]+i*(config.TARGET_BAND[1]-config.TARGET_BAND[0])/28,6) for i in range(29)]
    dense_result=hb(sim,RESULTS/'best_in.net',RESULTS/'best_out.net',dense,'dense_verify')
    save(RESULTS/'dense_verification.json',dense_result)
    stability_result=stability(sim,RESULTS/'best_in.net',RESULTS/'best_out.net')
    save(RESULTS/'stability.json',stability_result)
    after=protected_hashes()
    changed=[name for name,digest in before.items() if after.get(name)!=digest]
    save(RESULTS/'protected_hashes_after.json',after)
    summary=dict(state='DONE',generations=generation,evaluations=EVALUATIONS,solver_calls=SOLVER_CALLS,
        elapsed_seconds=time.monotonic()-START,baseline=baseline,best=BEST,final_verification=final,
        dense_verification=dense_result,stability=stability_result,existing_files_changed=changed,cma_stop=es.stop())
    save(RESULTS/'summary.json',summary)
    save(RESULTS/'status.json',{k:v for k,v in summary.items() if k not in ('baseline','best','final_verification','dense_verification','stability')})
    print(f'DONE: PAE={final["pae_weighted"]:.2f}% min={final["pae_min"]:.2f}% Pout_min={final["pout_min"]:.3f}; dense PAE_min={dense_result["pae_min"]:.2f}%; K_min={stability_result["k_min_band"]:.3f}; protected changes={changed}',flush=True)


if __name__=='__main__':
    try:
        main()
    except Exception as exc:
        RESULTS.mkdir(exist_ok=True)
        save(RESULTS/'status.json',dict(state='PAUSED_ERROR',error_type=type(exc).__name__,error=str(exc),
            solver_calls=SOLVER_CALLS,evaluations=EVALUATIONS,elapsed_seconds=time.monotonic()-START))
        (RESULTS/'failure.txt').write_text(traceback.format_exc(),encoding='utf-8')
        print(f'PAUSED: {type(exc).__name__}: {exc}',flush=True)
        raise
