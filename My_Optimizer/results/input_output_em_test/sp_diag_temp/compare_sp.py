import sys, subprocess, os, re
from pathlib import Path
import numpy as np

root = Path('d:/study/research/project/HFSS/Growable_Irregular_Network/My_Optimizer')
sys.path.insert(0, str(root))
sys.path.insert(0, str(root / 'core'))
import config
from ads_hb_simulator import ADSHBSimulator

diag_dir = root / 'results/input_output_em_test/sp_diag_temp'
sim = ADSHBSimulator(ads_root=config.ADS_ROOT, cgh40_lib_path=config.CGH40_LIB_PATH)
dump = subprocess.run([sim.dsdump_exe, str(diag_dir / 'test.net.ds')], capture_output=True, text=True, env=sim.env)
lines = dump.stdout.splitlines()

# Parse SP1.SP
i = 0
in_sp = False
var_names = []
while i < len(lines):
    l = lines[i].strip()
    if '* Vectorset name:' in l and '"SP1.SP"' in l:
        in_sp = True
    if in_sp and '* Dependent number of variables:' in l:
        num_vars = int(l.split(':')[1])
        while len(var_names) < num_vars and i < len(lines):
            i += 1
            vl = lines[i].strip()
            if '"' in vl and ':' in vl:
                name = vl.split('"')[1]
                var_names.append(name)
        break
    i += 1

# Parse points
pts = {}
while i < len(lines):
    l = lines[i].strip()
    if l.startswith('* Number of points:'):
        npts = int(l.split(':')[1])
        i += 1
        for _ in range(npts):
            pt_line = lines[i].strip()
            # "0: 1800000000"
            freq = float(pt_line.split()[1])
            var_dict = {}
            for vname in var_names:
                i += 1
                val_str = lines[i].strip()
                # "(re, im)" or "val"
                m = re.match(r'\(([^,]+),\s*([^)]+)\)', val_str)
                if m:
                    c = complex(float(m.group(1)), float(m.group(2)))
                else:
                    c = float(val_str)
                var_dict[vname] = c
            pts[freq] = var_dict
            i += 1
        break
    i += 1

# Read HFSS s3p
s3p_file = root / 'results/input_output_em_test/20261029_161327/Input_Network_3Port.s3p'
raw = []
for line in s3p_file.read_text().splitlines():
    line = line.split('!')[0].strip()
    if not line or line.startswith('#'): continue
    raw.extend([float(x) for x in line.split()])
hfss_arr = np.array(raw).reshape(-1, 19)
hfss_freqs = hfss_arr[:, 0]

print(f"{'Freq':<6} | {'Sch |S21|':<10} {'HFSS |S32|':<10} | {'Sch ang(S21)':<13} {'HFSS ang(S32)':<13} | {'Sch |S22|':<10} {'HFSS |S33|':<10} | {'Sch |S11|':<10} {'HFSS |S22|':<10}")
print("-" * 110)

for target_f in [2.6, 2.8, 2.95, 3.1, 3.3, 3.5, 3.65, 3.8, 4.0]:
    freq_hz = min(pts.keys(), key=lambda f: abs(f/1e9 - target_f))
    freq_ghz = freq_hz / 1e9
    sch = pts[freq_hz]
    
    sch_s21 = sch['S[2,1]']
    sch_s11 = sch['S[1,1]']
    sch_s22 = sch['S[2,2]']
    
    sch_s21_m = abs(sch_s21)
    sch_s21_a = np.rad2deg(np.angle(sch_s21))
    sch_s11_m = abs(sch_s11)
    sch_s22_m = abs(sch_s22)
    
    # HFSS
    h_idx = np.argmin(np.abs(hfss_freqs - target_f))
    h_row = hfss_arr[h_idx]
    # HFSS: P1=bias, P2=RF in, P3=Gate side
    h_s32_m, h_s32_a = h_row[15], h_row[16] # Gate to RF in
    h_s33_m, h_s33_a = h_row[17], h_row[18] # Gate reflection
    h_s22_m, h_s22_a = h_row[9], h_row[10]   # RF in reflection
    
    print(f"{freq_ghz:<6.2f} | {sch_s21_m:<10.3f} {h_s32_m:<10.3f} | {sch_s21_a:<13.1f} {h_s32_a:<13.1f} | {sch_s22_m:<10.3f} {h_s33_m:<10.3f} | {sch_s11_m:<10.3f} {h_s22_m:<10.3f}")
