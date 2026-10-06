# -*- coding: utf-8 -*-
"""
extract_broadband_gate_z.py —— 阶段二前置工序: 栅端大信号输入阻抗实测与共轭目标轨迹生成
物理参考面: 挂载阶段一最优成果 + 包含 R_stab(3Ω)//C_stab(15pF) 稳定对的 Tee11 偏置节点
"""

import os
import sys
import subprocess
import json
import re
import numpy as np

MY_OPT_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
CORE_DIR = os.path.join(MY_OPT_DIR, "core")
for p in (MY_OPT_DIR, CORE_DIR):
    if p not in sys.path:
        sys.path.insert(0, p)

import config
from license_manager import ensure_license
from ads_hb_simulator import ADSHBSimulator

def parse_complex(token: str) -> complex:
    """解析形如 (1.172947, 2.113919) 的复数相量"""
    token = token.strip().strip("()")
    parts = token.split(",")
    if len(parts) == 2:
        return complex(float(parts[0].strip()), float(parts[1].strip()))
    raise ValueError(f"无法解析复数 token: {token}")

def extract_gate_z_trajectory():
    ensure_license()
    
    sim = ADSHBSimulator(
        rf_freq_ghz=3.75,
        vds=config.VDS_VOLTAGE,
        vgs=config.VGS_VOLTAGE,
        pin_start=config.PIN_DBM,
        pin_stop=config.PIN_DBM,
        pin_step=1.0,
        hb_order=config.HB_ORDER
    )
    work_dir = sim.work_dir
    env = sim.env
    
    # 1. 读取阶段一最优输出网络
    out_net_path = os.path.join(MY_OPT_DIR, "results", "01_output_network", "best_3port_circuit.net")
    if not os.path.exists(out_net_path):
        raise FileNotFoundError(f"未找到阶段一定稿输出网表: {out_net_path}")
        
    with open(out_net_path, "r", encoding="utf-8") as f:
        out_lines = f.readlines()
        
    netlist_components = []
    msub_line = 'model MSub1 MSUB H=0.762 mm Er=3.66 Mur=1 Cond=58130000.0 T=0.035 mm TanD=0.0037 Rough=0.0 mm'
    for line in out_lines:
        s = line.strip()
        if s.startswith("model MSub1"):
            msub_line = s
        elif s.startswith("MLIN:") or s.startswith("C:") or s.startswith("R:"):
            mapped = s.replace("N_P1", "N_drain").replace("N_P2", "N_rf_load").replace("N_P3", "N_vdd_dc")
            netlist_components.append(mapped)
            
    # 2. 计算 5 黄金频点
    f_min, f_max = config.TARGET_BAND
    span = f_max - f_min
    freqs = [
        round(f_min, 4),
        round(f_min + 0.25 * span, 4),
        round((f_min + f_max) / 2.0, 4),
        round(f_min + 0.75 * span, 4),
        round(f_max, 4),
    ]
    print(f"[Phase 2-B] 目标工况: Pin={config.PIN_DBM}dBm, Vds={config.VDS_VOLTAGE}V, Vgs={config.VGS_VOLTAGE}V")
    print(f"[Phase 2-B] 5 黄金频点: {freqs} GHz")
    
    results = {}
    
    for f_ghz in freqs:
        f_hz = f_ghz * 1e9
        run_id = f"extract_gz_{int(f_ghz*1000)}"
        
        nl = []
        nl.append(f'; ADS Netlist: 大信号栅极输入阻抗实测 (Tee11 参考面, f={f_ghz} GHz)')
        nl.append('#uselib "CGH40_r6" , "CGH40010F_r6_CGH40_r6"')
        nl.append(f'Options ResourceUsage=yes UseNutmegFormat=no EnableOptim=no TopDesignName="{run_id}"')
        nl.append(msub_line)
        
        # 晶体管模型
        nl.append('"CGH40010F_r6_CGH40_r6":X1 N_gate N_drain 0 0 tcase=25 crth=5.0')
        
        # 栅极端外围定桩: Tee11 -> 并联 RC 稳定对 -> N_gate (低热损稳定架构: 47pF 旁路)
        c_stab_val = getattr(config, 'IN_C_STAB_PF', 47.0)
        r_stab_val = getattr(config, 'IN_R_STAB_OHM', 3.0)
        nl.append(f'R:R_stab N_tee11 N_gate R={r_stab_val:.1f}')
        nl.append(f'C:C_stab N_tee11 N_gate C={c_stab_val:.1f} pF')
        
        # 栅极偏置 (Vgs=-2.7V 经 1uH 电感注入 Tee11)
        nl.append(f'V_Source:SRC_VGS Vs_low 0 Type="V_DC" Vdc={config.VGS_VOLTAGE}')
        nl.append('L:L_gate_choke Vs_low N_tee11 L=1.0 uH')
        
        # 漏极供电 (Vds=28V 注入 N_vdd_dc)
        nl.append(f'V_Source:SRC_VDS Vs_high 0 Type="V_DC" Vdc={config.VDS_VOLTAGE}')
        nl.append('Short:Is_vdd Vs_high N_vdd_dc Mode=0 SaveCurrent=yes')
        
        # 射频负载 (50Ω 负载接 N_rf_load)
        nl.append('R:R_load N_rf_load 0 R=50.0')
        
        # 阶段一输出网络微带结构植入
        nl.append('; --- 阶段一最优输出网络微带结构 ---')
        nl.extend(netlist_components)
        
        # 栅极信号源与探针
        nl.append('; --- 输入激励与 Tee11 探针 ---')
        nl.append(f'Port:PORT1 N_src 0 Num=1 Z=50 P[1]=dbmtow({config.PIN_DBM}) Freq[1]={f_hz} Noise=no')
        nl.append('C:C_in N_src N_probe C=10.0 uF')
        nl.append('Short:I_tee_probe N_probe N_tee11 Mode=0 SaveCurrent=yes')
        
        # HB 仿真控制器
        nl.append('OutputPlan:HB1_Output Type="Output" UseEquationNestLevel=yes EquationNestLevel=2')
        nl.append(f'HB:HB1 MaxOrder=6 Freq[1]={f_ghz} GHz Order[1]=5 StatusLevel=2 FundOversample=1 MaxIters=100 \\')
        nl.append('OutputPlan="HB1_Output"')
        
        net_content = "\n".join(nl) + "\n"
        net_path = os.path.join(work_dir, f"{run_id}.net")
        with open(net_path, "w", encoding="utf-8") as f:
            f.write(net_content)
            
        proc = subprocess.run(
            [sim.sim_exe, f"{run_id}.net"],
            cwd=work_dir,
            capture_output=True,
            text=True,
            encoding='utf-8',
            errors='replace',
            env=env,
            timeout=30
        )
        if proc.returncode != 0:
            print(f"[Phase 2-B] 仿真失败 ({f_ghz} GHz)!")
            return False
            
        ds_path = os.path.join(work_dir, f"{run_id}.ds")
        dump_proc = subprocess.run(
            [sim.dsdump_exe, f"{run_id}.ds"],
            cwd=work_dir,
            capture_output=True,
            text=True,
            encoding='utf-8',
            errors='replace',
            env=env,
            timeout=30
        )
        dump_text = dump_proc.stdout
        
        # 解析 dsdump 输出中基波谐波相量
        # 变量 3 是 N_tee11，变量 20 是 I_tee_probe.i
        # 在文本中查找形如 "1: 3200000000" 的基波数据块
        lines = dump_text.splitlines()
        found_block = False
        block_lines = []
        for line in lines:
            s = line.strip()
            if s.startswith("1:") and str(int(f_hz)) in s:
                found_block = True
                block_lines = []
                continue
            elif found_block and s.startswith("2:"):
                break
            elif found_block:
                block_lines.append(s)
                
        # block_lines[0] 是 Mix[1]=1
        # block_lines[1] 是 N_gate
        # block_lines[2] 是 N_drain
        # block_lines[3] 是 N_tee11
        # block_lines[20] 是 I_tee_probe.i
        v_tee_c = parse_complex(block_lines[3])
        i_tee_c = parse_complex(block_lines[20])
        z_in = v_tee_c / i_tee_c
        
        results[f_ghz] = {
            "v_tee": {"re": v_tee_c.real, "im": v_tee_c.imag},
            "i_tee": {"re": i_tee_c.real, "im": i_tee_c.imag},
            "z_in_tee": {"re": round(z_in.real, 4), "im": round(z_in.imag, 4)},
            "z_target_conj": {"re": round(z_in.real, 4), "im": round(-z_in.imag, 4)}
        }
        print(f"[{f_ghz} GHz] 实测 Z_in,tee = {z_in.real:.3f} + ({z_in.imag:+.3f}j) Ω | 靶标 Z* = {z_in.real:.3f} - ({z_in.imag:+.3f}j) Ω")

    # 3. 拟合纯 numpy 三次多项式曲线 (与阶段一完全一致，零外部冗余依赖)
    freq_arr = np.array(freqs)
    r_arr = np.array([results[f]["z_in_tee"]["re"] for f in freqs])
    x_arr = np.array([results[f]["z_in_tee"]["im"] for f in freqs])
    
    # 拟合三次多项式 R(f) = a3*f^3 + a2*f^2 + a1*f + a0
    poly_r3 = [round(c, 6) for c in np.polyfit(freq_arr, r_arr, 3).tolist()]
    poly_x3 = [round(c, 6) for c in np.polyfit(freq_arr, x_arr, 3).tolist()]
    
    out_data = {
        "metadata": {
            "title": "Broadband Gate Input Impedance Trajectory (Tee11 Reference Plane - Degree-3 Polynomial)",
            "device_model": config.DEVICE_MODEL,
            "pin_dbm": config.PIN_DBM,
            "vds": config.VDS_VOLTAGE,
            "vgs": config.VGS_VOLTAGE,
            "target_band_ghz": list(config.TARGET_BAND),
            "freq_points_ghz": freqs,
            "reference_plane": f"Tee11_with_R_stab_{r_stab_val}Ohm_parallel_C_stab_{c_stab_val}pF",
            "generating_script": "My_Optimizer/tools/extract_broadband_gate_z.py",
            "output_network_source": "results/01_output_network/best_3port_circuit.net",
            "timestamp": "2026-10-03"
        },
        "points": results,
        "cubic_fit": {
            "formula": "Z(f) = (a3*f^3 + a2*f^2 + a1*f + a0) + j*(b3*f^3 + b2*f^2 + b1*f + b0)",
            "re_coeffs_deg3": poly_r3,
            "im_coeffs_deg3": poly_x3
        }
    }
    
    # 落盘到 core/broadband_gate_z_trajectory.json 与 data/
    out_paths = [
        os.path.join(CORE_DIR, "broadband_gate_z_trajectory.json"),
        os.path.join(MY_OPT_DIR, "data", "broadband_gate_z_trajectory.json")
    ]
    for p in out_paths:
        os.makedirs(os.path.dirname(p), exist_ok=True)
        with open(p, "w", encoding="utf-8") as f:
            json.dump(out_data, f, indent=2, ensure_ascii=False)
            
    print(f"\n[Phase 2-B 完训落盘] 目标轨迹已成功写入:")
    for p in out_paths:
        print(f"  -> {p}")
        
    return True

if __name__ == '__main__':
    extract_gate_z_trajectory()
