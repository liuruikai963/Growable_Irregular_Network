import os, sys, re, subprocess
from pathlib import Path

ads_runs = Path('My_Optimizer/results/04_em_filleted_validation/output_3port/20261025_144100/ads_runs').resolve()

sys.path.insert(0, 'My_Optimizer')
sys.path.insert(0, 'My_Optimizer/core')
import config
from ads_hb_simulator import ADSHBSimulator
from license_manager import ensure_license

ensure_license()

sim = ADSHBSimulator(
    ads_root=config.ADS_ROOT,
    cgh40_lib_path=config.CGH40_LIB_PATH,
    work_dir=str(ads_runs),
    clean_temp=False
)

base_net = (ads_runs / 'output_em_2.600000.net').read_text(encoding='utf-8')

results = []
freqs = [2.60, 2.95, 3.30, 3.65, 4.00]

for f in freqs:
    run_id = f'eval_5th_{f:.6f}'
    net = re.sub(r'TopDesignName="[^"]+"', f'TopDesignName="{run_id}"', base_net)
    net = re.sub(r'RFfreq=[0-9.]+ GHz', f'RFfreq={f} GHz', net)
    # Use robust power ramp 20 to 30 dBm
    net = re.sub(r'SweepPlan:Plan_Pswp Start=[0-9.]+ Stop=[0-9.]+ Step=[0-9.]+', 'SweepPlan:Plan_Pswp Start=20.0 Stop=30.0 Step=2.0', net)
    net = re.sub(r'Order\[1\]=\d+', 'Order[1]=5', net)
    
    res = sim.simulate_netlist(net, run_id=run_id)
    if res.success:
        results.append({
            'freq': f,
            'pae': res.pae_at_33,
            'pout': res.pout_at_33,
            'gain': res.gain_at_33,
            'pdc': res.pdc_at_33
        })
        print(f'{f:.2f} GHz: PAE={res.pae_at_33:.2f}%, Pout={res.pout_at_33:.3f} dBm, Gain={res.gain_at_33:.2f} dB, Pdc={res.pdc_at_33:.2f} W', flush=True)
    else:
        print(f'{f:.2f} GHz: FAILED: {res.error_msg}', flush=True)

if len(results) == 5:
    mean_pae = sum(r['pae'] for r in results) / 5
    mean_gain = sum(r['gain'] for r in results) / 5
    mean_pout = sum(r['pout'] for r in results) / 5
    min_pae = min(r['pae'] for r in results)
    peak_pae = max(r['pae'] for r in results)
    print('--- 5th-Order HFSS + ADS HB Summary ---')
    print(f'Mean PAE: {mean_pae:.2f}%')
    print(f'Min PAE: {min_pae:.2f}%')
    print(f'Peak PAE: {peak_pae:.2f}%')
    print(f'Mean Gain: {mean_gain:.2f} dB')
    print(f'Mean Pout: {mean_pout:.2f} dBm')
