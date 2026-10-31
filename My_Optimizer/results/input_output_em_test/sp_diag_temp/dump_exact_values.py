import sys, subprocess, math, re
from pathlib import Path

root = Path('d:/study/research/project/HFSS/Growable_Irregular_Network/My_Optimizer')
sys.path.insert(0, str(root))
sys.path.insert(0, str(root / 'core'))
import config
from ads_hb_simulator import ADSHBSimulator

diag_dir = root / 'results/input_output_em_test/hb_diag_sweep'
sim = ADSHBSimulator(ads_root=config.ADS_ROOT, cgh40_lib_path=config.CGH40_LIB_PATH)

def print_exact_breakdown(ds_name):
    p = diag_dir / ds_name
    dump = subprocess.run([sim.dsdump_exe, str(p)], capture_output=True, text=True, env=sim.env)
    lines = dump.stdout.splitlines()
    
    var_indices = {}
    i = 0
    in_hb_vset = False
    num_deps = 0
    while i < len(lines):
        line = lines[i].strip()
        if line.startswith('* Vectorset name:'):
            if '"HB1.HB1.HB"' in line:
                in_hb_vset = True
            else:
                in_hb_vset = False
        
        if in_hb_vset:
            m_ndeps = re.match(r'\*\s*Dependent number of variables:\s*(\d+)', line)
            if m_ndeps:
                num_deps = int(m_ndeps.group(1))
            
            m_var = re.match(r'^\s*(\d+):\s+"([^"]+)"', line)
            if m_var:
                idx = int(m_var.group(1))
                name = m_var.group(2)
                var_indices[name] = idx
            
            if line.startswith('----------'):
                break
        i += 1

    idx_vload = var_indices["Vload"]
    idx_iload = var_indices["Iload.i"]
    idx_vs_high = var_indices["Vs_high"]
    idx_is_high = var_indices["Is_high.i"]
    idx_vs_low = var_indices["Vs_low"]
    idx_is_low = var_indices["Is_low.i"]
    idx_in_probe = var_indices["N_in_probe"]
    idx_i_input = var_indices["I_input.i"]
    
    pin_values = []
    pin_spectral_data = []
    
    while i < len(lines):
        line = lines[i].strip()
        m_pin = re.match(r'Ivalue\s+\d+:\s+"RFpower"\s*=\s*([0-9.eE+-]+)', line)
        if m_pin:
            pin_val = float(m_pin.group(1))
            pin_values.append(pin_val)
            
            i += 1
            while i < len(lines) and not re.match(r'^\s*\d+:\s+[0-9.eE+-]+', lines[i]):
                i += 1
            
            freq_data = {}
            while i < len(lines):
                freq_match = re.match(r'^\s*(\d+):\s+([0-9.eE+-]+)', lines[i].strip())
                if not freq_match:
                    break
                
                freq_idx = int(freq_match.group(1))
                i += 1
                if i >= len(lines): break
                mix_val = int(lines[i].strip())
                i += 1
                
                deps = [mix_val]
                for d in range(num_deps - 1):
                    if i >= len(lines): break
                    cm = re.match(r'\s*\(([^,]+),\s*([^)]+)\)', lines[i].strip())
                    if cm:
                        deps.append(complex(float(cm.group(1)), float(cm.group(2))))
                    else:
                        deps.append(complex(0, 0))
                    i += 1
                freq_data[freq_idx] = deps
            pin_spectral_data.append(freq_data)
        i += 1
        
    last_idx = len(pin_values) - 1
    pin_30 = pin_values[last_idx]
    fdata = pin_spectral_data[last_idx]
    
    dc_deps = fdata[0]
    f0_deps = fdata[1]
    
    vload_f0 = f0_deps[idx_vload]
    iload_f0 = f0_deps[idx_iload]
    vinput_f0 = f0_deps[idx_in_probe]
    iinput_f0 = f0_deps[idx_i_input]
    
    vs_high_dc = dc_deps[idx_vs_high]
    is_high_dc = dc_deps[idx_is_high]
    vs_low_dc  = dc_deps[idx_vs_low]
    is_low_dc  = dc_deps[idx_is_low]
    
    pdel_w = 0.5 * (vload_f0 * iload_f0.conjugate()).real
    pdel_dbm = 10.0 * math.log10(pdel_w) + 30.0
    pdc_high = (vs_high_dc * is_high_dc.conjugate()).real
    pdc_low = (vs_low_dc * is_low_dc.conjugate()).real
    pdc = pdc_high + pdc_low
    p_in_w = 0.5 * (vinput_f0 * iinput_f0.conjugate()).real
    pae = 100.0 * (pdel_w - p_in_w) / pdc
    gain = pdel_dbm - pin_30
    
    import time
    mtime = time.strftime('%Y-%m-%d %H:%M:%S', time.localtime((diag_dir / ds_name).stat().st_mtime))
    
    print(f"============================================================")
    print(f"数据集文件名: {ds_name}")
    print(f"完整本地路径: {str((diag_dir / ds_name).resolve())}")
    print(f"文件生成时间: {mtime}")
    print(f"对应网表文件: {str((diag_dir / ds_name.replace('.ds', '.net')).resolve())}")
    print(f"功率点      : Pin = {pin_30:.1f} dBm (共 {len(pin_values)} 点, 步进 2 dB, {pin_values[0]:.1f} -> {pin_values[-1]:.1f} dBm)")
    print(f"谐波阶数    : Order[1]={len(fdata) - 1} (包含谐波频点数: {len(fdata)})")
    print(f"基波输出电压 Vload(f0)   : {vload_f0.real:+.8e} {vload_f0.imag:+.8e}j V (|V|={abs(vload_f0):.6f} V)")
    print(f"基波输出电流 Iload.i(f0) : {iload_f0.real:+.8e} {iload_f0.imag:+.8e}j A (|I|={abs(iload_f0):.6f} A)")
    print(f"基波输出功率 Pdel_W      : 0.5 * Re(V * I*) = {pdel_w:.8f} W")
    print(f"饱和输出功率 Pout_dBm    : 10*log10(Pdel_W)+30 = {pdel_dbm:.6f} dBm")
    print(f"饱和增益 Gain            : {gain:.6f} dB")
    print(f"漏极供电 Vs_high(DC)    : {vs_high_dc.real:+.6f} V, Is_high.i(DC) = {is_high_dc.real:+.6f} A -> Pdc_high = {pdc_high:.6f} W")
    print(f"栅极供电 Vs_low(DC)     : {vs_low_dc.real:+.6f} V, Is_low.i(DC)  = {is_low_dc.real:+.6f} A -> Pdc_low  = {pdc_low:.6f} W")
    print(f"直流总功耗 Pdc           : {pdc:.8f} W")
    print(f"输入吸收功率 P_In_Watts  : 0.5 * Re(Vin * Iin*) = {p_in_w:.8f} W")
    print(f"功率附加效率 PAE         : 100 * ({pdel_w:.6f} - {p_in_w:.6f}) / {pdc:.6f} = {pae:.6f} %\n")

print_exact_breakdown('test_all_3.650000.ds')
print_exact_breakdown('test_all_4.000000.ds')
print_exact_breakdown('check_3.30.ds')
print_exact_breakdown('test_all_3.300000.ds')
