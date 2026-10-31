import sys, os, subprocess
from pathlib import Path

root = Path('d:/study/research/project/HFSS/Growable_Irregular_Network/My_Optimizer')
sys.path.insert(0, str(root))
sys.path.insert(0, str(root / 'core'))
import config
from ads_hb_simulator import ADSHBSimulator

diag_dir = root / 'results/input_output_em_test/hb_diag_sweep'
diag_dir.mkdir(parents=True, exist_ok=True)

# 1. Initialize ADSHBSimulator in diag_dir and set up ADSlibconfig
sim = ADSHBSimulator(ads_root=config.ADS_ROOT, cgh40_lib_path=config.CGH40_LIB_PATH, work_dir=str(diag_dir))
sim._ensure_adslibconfig()

# 2. Read the original 3.30 GHz netlist
orig_net = root / 'results/input_output_em_test/20261029_161327/ads_runs/dual_em_3.300000.net'
content = orig_net.read_text(encoding='utf-8')

# 3. Modify SweepPlan to 0 dBm -> 30 dBm step 2.0 dB
sweep_content = content.replace(
    'SweepPlan:Plan_Pswp Start=30.0 Stop=30.0 Step=1.0',
    'SweepPlan:Plan_Pswp Start=0.0 Stop=30.0 Step=2.0'
)

net_path = diag_dir / 'dual_em_3.300000_sweep.net'
net_path.write_text(sweep_content, encoding='utf-8')

print("Running ADS HB power sweep (0 to 30 dBm, step 2 dB)...")
res = subprocess.run(
    [sim.sim_exe, 'dual_em_3.300000_sweep.net'],
    cwd=str(diag_dir),
    capture_output=True,
    text=True,
    encoding='utf-8',
    errors='replace',
    env=sim.env,
    timeout=60
)

print("Returncode:", res.returncode)
(diag_dir / 'stdout.txt').write_text(res.stdout, encoding='utf-8')
(diag_dir / 'stderr.txt').write_text(res.stderr, encoding='utf-8')

log_cand = diag_dir / 'dual_em_3.300000_sweep_data/logFile.txt'
if log_cand.is_file():
    log_text = log_cand.read_text(encoding='utf-8', errors='replace')
    print("Log lines:", len(log_text.splitlines()))
    for l in log_text.splitlines()[-25:]:
        print(l)
else:
    print("Stdout preview:", res.stdout[:500])
