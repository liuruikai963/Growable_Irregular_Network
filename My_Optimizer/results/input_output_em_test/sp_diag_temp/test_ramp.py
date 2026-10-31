import sys, os, subprocess
from pathlib import Path

root = Path('d:/study/research/project/HFSS/Growable_Irregular_Network/My_Optimizer')
sys.path.insert(0, str(root))
sys.path.insert(0, str(root / 'core'))
import config
from ads_hb_simulator import ADSHBSimulator

diag_dir = root / 'results/input_output_em_test/hb_diag_sweep'
sim = ADSHBSimulator(ads_root=config.ADS_ROOT, cgh40_lib_path=config.CGH40_LIB_PATH, work_dir=str(diag_dir))
orig_net = root / 'results/input_output_em_test/20261029_161327/ads_runs/dual_em_3.300000.net'
content = orig_net.read_text(encoding='utf-8')

for pstart, step in [(26.0, 2.0), (20.0, 2.0), (10.0, 5.0), (0.0, 2.0)]:
    run_name = f'test_ramp_{int(pstart)}_{int(step)}'
    net_txt = content.replace('TopDesignName="dual_em_3.300000"', f'TopDesignName="{run_name}"')
    net_txt = net_txt.replace(
        'SweepPlan:Plan_Pswp Start=30.0 Stop=30.0 Step=1.0',
        f'SweepPlan:Plan_Pswp Start={pstart} Stop=30.0 Step={step}'
    )
    net_path = diag_dir / f'{run_name}.net'
    net_path.write_text(net_txt, encoding='utf-8')
    res = subprocess.run([sim.sim_exe, f'{run_name}.net'], cwd=str(diag_dir),
                         capture_output=True, text=True, env=sim.env, timeout=30)
    
    ds_path = diag_dir / f'{run_name}.ds'
    if ds_path.is_file():
        dump = subprocess.run([sim.dsdump_exe, str(ds_path)], capture_output=True, text=True, env=sim.env)
        hbres = sim._parse_hb_dsdump(dump.stdout, run_id=run_name)
        print(f"Ramp from {pstart:4.1f} dBm (step {step} dB): returncode={res.returncode}, success={hbres.success}, PAE={hbres.pae_at_33:.2f}%, Pout={hbres.pout_at_33:.2f} dBm")
    else:
        print(f"Ramp from {pstart:4.1f} dBm: ds not found")
