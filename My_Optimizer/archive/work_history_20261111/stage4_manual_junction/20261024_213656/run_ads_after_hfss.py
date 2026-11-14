"""Run only AFTER HFSS finishes. Independent historical-netlist experiment, not a pipeline DONE result."""
import sys,json,hashlib,math
from pathlib import Path
FOLDER=Path(__file__).resolve().parent
ROOT=FOLDER.parents[2]
sys.path[:0]=[str(ROOT/'My_Optimizer'),str(ROOT/'My_Optimizer/core')]
import config
from pipeline_stage4_em_filleted import validate_touchstone,validate_convergence,check_hfss_messages
from ads_hb_simulator import ADSHBSimulator
from license_manager import ensure_license
from network_contract import band_average
m=json.loads((FOLDER/'preparation_manifest.json').read_text(encoding='utf8'))
for path,sha in list(m['source_files'].items())+[(str(FOLDER/k),v) for k,v in m['files'].items()]:
    if hashlib.sha256(Path(path).read_bytes()).hexdigest()!=sha: raise RuntimeError('Frozen input/code changed: '+path)
check_hfss_messages(FOLDER)
snp=FOLDER/'Filleted_Stepped_3Port.s3p'
qc=validate_touchstone(snp,3)
delta=validate_convergence(FOLDER)
ensure_license()
sim=ADSHBSimulator(ads_root=config.ADS_ROOT,cgh40_lib_path=config.CGH40_LIB_PATH,work_dir=str(FOLDER/'ads_runs'),pin_start=config.PIN_DBM,pin_stop=config.PIN_DBM,clean_temp=False)
points=[]
for item in m['hb_netlists']:
    r=sim.simulate_netlist((FOLDER/item['file']).read_text(encoding='utf8'),run_id=item['run_id'])
    if not r.success: raise RuntimeError(r.error_msg)
    if len(r.pin_dbm)!=1 or abs(r.pin_dbm[0]-config.PIN_DBM)>1e-8: raise RuntimeError('Wrong HB drive')
    if not all(math.isfinite(v) for v in (r.pae_at_33,r.pout_at_33,r.pdc_at_33)) or r.pdc_at_33<=0 or not 0<=r.pae_at_33<=100: raise RuntimeError('Invalid HB result')
    points.append(dict(freq_ghz=item['freq_ghz'],pae=r.pae_at_33,pout=r.pout_at_33,pdc=r.pdc_at_33,gain=r.pout_at_33-config.PIN_DBM,pin_accepted_w=r.pin_accepted_w[0]))
    (FOLDER/'manual_ads_points.json').write_text(json.dumps(points,indent=2),encoding='utf8')
    print(points[-1],flush=True)
f=[p['freq_ghz'] for p in points]
summary=dict(experiment='isolated_stage4_frozen_historical_stage3',state='SOLVED',certifies_current_stage1_3=False,results=points,hfss_qc=qc,max_delta_s=delta,sparameter_sha256=hashlib.sha256(snp.read_bytes()).hexdigest(),pae_mean=band_average(f,[p['pae'] for p in points]),pae_min=min(p['pae'] for p in points),pout_min=min(p['pout'] for p in points),gain_min=min(p['gain'] for p in points),pin_dbm=config.PIN_DBM,power_reference='PAE uses net accepted RF input; gain uses available input',performance_pass=band_average(f,[p['pae'] for p in points])>=config.CO_TUNE_TARGET_PAE and min(p['pout'] for p in points)>=config.POUT_MIN_FLOOR and min(p['gain'] for p in points)>=config.MIN_GAIN_REQUIRED_DB)
(FOLDER/'manual_em_hb_summary.json').write_text(json.dumps(summary,indent=2),encoding='utf8')
print('Saved',FOLDER/'manual_em_hb_summary.json')
