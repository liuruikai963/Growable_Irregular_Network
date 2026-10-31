import sys, subprocess, re, math
from pathlib import Path

root = Path('d:/study/research/project/HFSS/Growable_Irregular_Network/My_Optimizer')
sys.path.insert(0, str(root))
sys.path.insert(0, str(root / 'core'))
import config
from ads_hb_simulator import ADSHBSimulator

diag_dir = root / 'results/input_output_em_test/hb_diag_sweep'
sim = ADSHBSimulator(ads_root=config.ADS_ROOT, cgh40_lib_path=config.CGH40_LIB_PATH)

def extract_hb_details(ds_name):
    p = diag_dir / ds_name
    dump = subprocess.run([sim.dsdump_exe, str(p)], capture_output=True, text=True, env=sim.env)
    lines = dump.stdout.splitlines()
    
    i = 0
    in_hb = False
    var_names = []
    while i < len(lines):
        l = lines[i].strip()
        if '* Vectorset name:' in l and '"HB1.HB1.HB"' in l:
            in_hb = True
        if in_hb and '* Dependent number of variables:' in l:
            num_vars = int(l.split(':')[1])
            while len(var_names) < num_vars and i < len(lines):
                i += 1
                vl = lines[i].strip()
                if '"' in vl and ':' in vl:
                    var_names.append(vl.split('"')[1])
            break
        i += 1
        
    vload_idx = var_names.index('Vload')
    iload_idx = var_names.index('Iload.i')
    vshigh_idx = var_names.index('Vs_high')
    ishigh_idx = var_names.index('Is_high.i')
    vslow_idx = var_names.index('Vs_low')
    islow_idx = var_names.index('Is_low.i')
    vin_idx = var_names.index('N_in_probe')
    iin_idx = var_names.index('I_input.i')
    
    # parse leaf nodes
    # We want Pin = 30 dBm (the last power point)
    # Under HB1.HB1.HB, each leaf node is a power point
    # Format:
    # * Leaf node name: "DN=1=1" ... 0: <RFpower>
    leaf_power = None
    last_leaf_data = {}
    
    while i < len(lines):
        l = lines[i].strip()
        if l.startswith('* Leaf node name:'):
            # next lines: attributes, number of dependents, number of points
            # e.g.:
            # * Number of points: 6 (number of harmonics: fund + 0..5)
            pass
        if l.startswith('0:') and (' ' in l) and not l.startswith('0: "'):
            # This is the independent value, e.g. "0: 30"
            parts = l.split()
            val = float(parts[1])
            leaf_power = val
            # Now read points
            # Each point is a frequency harmonic
            n_harm = 0
            harm_dict = {}
            # read until next leaf or vectorset
            while i + 1 < len(lines):
                i += 1
                hl = lines[i].strip()
                if hl.startswith('* Leaf node') or hl.startswith('###') or hl.startswith('* Vectorset'):
                    i -= 1
                    break
                # Each harmonic starts with mix_val, then var_names lines
                # Wait, let's see how dsdump outputs multiple dependents per harmonic
            pass
        i += 1
        
    res = sim._parse_hb_dsdump(dump.stdout, run_id=ds_name)
    return res

for name in ['test_all_3.650000.ds', 'test_all_4.000000.ds', 'check_3.30.ds']:
    res = extract_hb_details(name)
    p = diag_dir / name
    print(f"File: {name}")
    print(f"  Path: {p.resolve()}")
    print(f"  PAE:  {res.pae_at_33:.4f}%")
    print(f"  Pout: {res.pout_at_33:.4f} dBm")
    print(f"  Pdc:  {res.pdc_at_33:.4f} W")
    print(f"  Gain: {res.pout_at_33 - 30.0:.4f} dB")
