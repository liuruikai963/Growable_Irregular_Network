from pathlib import Path
import sys,json,hashlib,math
from dataclasses import asdict
root=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(root/'My_Optimizer'))
sys.path.insert(0,str(root/'My_Optimizer/core'))
import config
from ads_hb_simulator import ADSHBSimulator
folder=root/'My_Optimizer/work/v41/cma_power_sweep_10freq'
folder.mkdir(parents=True,exist_ok=True)
base=root/'My_Optimizer/work/v41/compare/20261123_001643_b98fe909/B/03_joint_evaluation'
inn=base/'best_joint_input_circuit.net';out=base/'best_joint_output_circuit.net'
summary=json.loads((base/'joint_eval_summary.json').read_text(encoding='utf8'))
previous=json.loads((root/'My_Optimizer/work/v41/cma_power_sweep_review/results.json').read_text(encoding='utf8'))
assert previous['input_sha256']==hashlib.sha256(inn.read_bytes()).hexdigest() and previous['output_sha256']==hashlib.sha256(out.read_bytes()).hexdigest()
assert (previous['pin_start'],previous['pin_stop'],previous['pin_step'],previous['order'])==(14,32,1,5)
results=list(previous['results'])
for freq in [2.75,3.10,3.45,3.80,3.90]:
 run=f'cma_{freq:.2f}'.replace('.','p')
 sim=ADSHBSimulator(work_dir=str(folder),pin_start=14,pin_stop=32,pin_step=1,hb_order=5,clean_temp=False,retry_license=False)
 net=sim.build_dual_network_hb_netlist(str(inn),str(out),run_id=run,rf_freq_ghz=freq)
 res=sim.simulate_netlist(net,run_id=run)
 if not res.success: raise RuntimeError(f'{freq} GHz: {res.error_msg}')
 if len(res.pin_dbm)!=19 or len(res.pout_dbm)!=19: raise RuntimeError(f'{freq} GHz invalid sweep {len(res.pin_dbm)}')
 index=min(range(len(res.pin_dbm)),key=lambda i:abs(res.pin_dbm[i]-30))
 data=asdict(res);data['frequency_ghz']=freq
 for k in ('z_drain_f0_ohm',):
  if data.get(k) is not None: data[k]=[data[k].real,data[k].imag]
 results.append(data)
 results.sort(key=lambda x:x['frequency_ghz'])
 (folder/'results.json').write_text(json.dumps({'input_sha256':hashlib.sha256(inn.read_bytes()).hexdigest(),'output_sha256':hashlib.sha256(out.read_bytes()).hexdigest(),'pin_start':14,'pin_stop':32,'pin_step':1,'order':5,'results':results},ensure_ascii=False,indent=2),encoding='utf8')
 print(f'{freq:.2f} GHz: {len(res.pin_dbm)} samples; 30 dBm Pout={res.pout_dbm[index]:.3f}, PAE={res.pae_percent[index]:.3f}',flush=True)
