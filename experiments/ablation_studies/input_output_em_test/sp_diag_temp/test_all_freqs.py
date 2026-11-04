import sys, os, subprocess
from pathlib import Path

root = Path('d:/study/research/project/HFSS/Growable_Irregular_Network/My_Optimizer')
sys.path.insert(0, str(root))
sys.path.insert(0, str(root / 'core'))
import config
from ads_hb_simulator import ADSHBSimulator
from pipeline_stage4_em_filleted import board_hb_netlist
from board_geometry import network_layout
import re

diag_dir = root / 'results/input_output_em_test/hb_diag_sweep'
diag_dir.mkdir(parents=True, exist_ok=True)
sim = ADSHBSimulator(ads_root=config.ADS_ROOT, cgh40_lib_path=config.CGH40_LIB_PATH, work_dir=str(diag_dir))
sim._ensure_adslibconfig()

stage3 = root / 'results/03_joint_evaluation'
ip = stage3 / 'best_joint_input_circuit.net'
op = stage3 / 'best_joint_output_circuit.net'

in_s3p = root / 'results/input_output_em_test/20261029_161327/Input_Network_3Port.s3p'
out_s3p = root / 'results/04_em_filleted_validation/output_3port/20261026_203032/Filleted_Stepped_3Port.s3p'

# Load geometry for netlist generation
trimmed_file = root / 'results/input_output_em_test/20261029_161327/input_microstrip_boundary.net'
in_net = network_layout(trimmed_file.read_text(encoding='utf-8'), 'in')
out_net = network_layout(op.read_text(encoding='utf-8'), 'out', lumped_pads=False)

in_board = dict(networks=[in_net])
out_board = dict(networks=[out_net])

src, dst = 'net_net_net_src_rf', 'net_net_net_tee11'

for f in config.target_freqs():
    run_id = f'test_all_{f:.6f}'
    out_text, out_map = board_hb_netlist(sim, out_board, out_s3p, ip, op, f, run_id=run_id)
    in_text, in_map = board_hb_netlist(sim, in_board, in_s3p, ip, op, f, run_id=run_id)
    
    marker = '#uselib "ckt", "S3P"\n"S3P":BOARD '
    in_extra = marker + in_text.split(marker, 1)[1]
    in_extra = in_extra.replace('"S3P":BOARD ', '"S3P":INPUT_EM ')
    in_extra = re.sub(r'\bEM(\d+)\b', r'IEM\1', in_extra)
    in_extra = in_extra.replace('EM_RF_', 'IN_EM_RF_').replace('EM_DC_REF_', 'IN_EM_DC_REF_')
    in_extra = re.sub(r'\bN_in_mat\b', 'IN_'+src, in_extra)
    in_extra = re.sub(r'\bN_gate\b', 'IN_'+dst, in_extra)
    
    out_text = '\n'.join(line for line in out_text.splitlines() if not re.match(r'^(MLIN|MSTEP|MTEE(?:_ADS)?):IN_', line))
    final = out_text + '\n' + in_extra
    
    # Power continuation from 0 to 30 dBm step 2.0
    final = final.replace(
        'SweepPlan:Plan_Pswp Start=30.0 Stop=30.0 Step=1.0',
        'SweepPlan:Plan_Pswp Start=0.0 Stop=30.0 Step=2.0'
    )
    
    net_path = diag_dir / f'{run_id}.net'
    net_path.write_text(final, encoding='utf-8')
    
    res = subprocess.run([sim.sim_exe, f'{run_id}.net'], cwd=str(diag_dir),
                         capture_output=True, text=True, env=sim.env, timeout=60)
    
    ds_path = diag_dir / f'{run_id}.ds'
    if ds_path.is_file():
        dump = subprocess.run([sim.dsdump_exe, str(ds_path)], capture_output=True, text=True, env=sim.env)
        hbres = sim._parse_hb_dsdump(dump.stdout, run_id=run_id)
        print(f"{f:.2f} GHz: returncode={res.returncode}, success={hbres.success}, PAE={hbres.pae_at_33:.2f}%, Pout={hbres.pout_at_33:.2f} dBm, Gain={hbres.pout_at_33-30.0:.2f} dB, Pdc={hbres.pdc_at_33:.2f} W")
    else:
        print(f"{f:.2f} GHz: returncode={res.returncode}, ds not found")
