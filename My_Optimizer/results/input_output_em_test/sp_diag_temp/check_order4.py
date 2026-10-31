import sys, os, subprocess
from pathlib import Path

root = Path('d:/study/research/project/HFSS/Growable_Irregular_Network/My_Optimizer')
sys.path.insert(0, str(root))
sys.path.insert(0, str(root / 'core'))
import config
from ads_hb_simulator import ADSHBSimulator

diag_dir = root / 'results/input_output_em_test/hb_diag_sweep'
sim = ADSHBSimulator(ads_root=config.ADS_ROOT, cgh40_lib_path=config.CGH40_LIB_PATH, work_dir=str(diag_dir))

for f in [2.6, 2.95, 3.3]:
    net_path = root / f'results/input_output_em_test/20261029_161327/ads_runs/dual_em_{f:.6f}.net'
    content = net_path.read_text(encoding='utf-8')
    content = content.replace(f'TopDesignName="dual_em_{f:.6f}"', f'TopDesignName="check_{f:.2f}"')
    content = content.replace('SweepPlan:Plan_Pswp Start=30.0 Stop=30.0 Step=1.0',
                              'SweepPlan:Plan_Pswp Start=0.0 Stop=30.0 Step=2.0')
    test_net = diag_dir / f'check_{f:.2f}.net'
    test_net.write_text(content, encoding='utf-8')
    res = subprocess.run([sim.sim_exe, f'check_{f:.2f}.net'], cwd=str(diag_dir), capture_output=True, text=True, env=sim.env)
    
    ds_path = diag_dir / f'check_{f:.2f}.ds'
    dump = subprocess.run([sim.dsdump_exe, str(ds_path)], capture_output=True, text=True, env=sim.env)
    hbres = sim._parse_hb_dsdump(dump.stdout, run_id=f'check_{f:.2f}')
    print(f'{f:.2f} GHz (Order=4): PAE={hbres.pae_at_33:.2f}%, Pout={hbres.pout_at_33:.2f} dBm, Gain={hbres.pout_at_33-30.0:.2f} dB')
