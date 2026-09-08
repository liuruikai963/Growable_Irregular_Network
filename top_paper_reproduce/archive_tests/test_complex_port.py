# -*- coding: utf-8 -*-
import subprocess
import os

ads_dir = r"D:\study\scientific research\ADS\ADS2020"
sim_exe = os.path.join(ads_dir, "bin", "hpeesofsim.exe")
work_dir = r"d:\study\research\project\HFSS\Growable_Irregular_Network\top_paper_reproduce"

env = os.environ.copy()
env["HPEESOF_DIR"] = ads_dir
env["SIMARCH"] = "win32_64"
env["PYTHONHOME"] = os.path.join(ads_dir, "tools", "win32_64", "python")
env["PYTHONPATH"] = os.path.join(ads_dir, "tools", "win32_64", "python", "Lib")
extra_paths = [
    os.path.join(ads_dir, "bin"),
    os.path.join(ads_dir, "lib", "win32_64"),
    os.path.join(ads_dir, "circuit", "lib.win32_64"),
    os.path.join(ads_dir, "adsptolemy", "lib.win32_64"),
    os.path.join(ads_dir, "adsptolemy", "bin.win32_64"),
    os.path.join(ads_dir, "tools", "win32_64"),
    os.path.join(ads_dir, "tools", "win32_64", "python"),
]
env["PATH"] = ";".join(extra_paths) + ";" + env.get("PATH", "")

syntaxes = [
    ("polar", 'Port:P1 N_P1 0 Num=1 Z=polar(21.06, 20.98)'),
    ("complex_func", 'Port:P1 N_P1 0 Num=1 Z=complex(19.666, 7.542)'),
    ("j_expr", 'Port:P1 N_P1 0 Num=1 Z=19.666+j*7.542'),
    ("R_and_X", 'Port:P1 N_P1 0 Num=1 R=19.666 X=7.542'),
    ("Z_real", 'Port:P1 N_P1 0 Num=1 Z=19.666'),
]

for name, p1_line in syntaxes:
    net_content = f"""model MSub1 MSUB H=0.762 mm Er=3.66 Mur=1 Cond=58130000.0 T=0.035 mm TanD=0.0037 Rough=0.0 mm
{p1_line}
Port:P2 N_P2 0 Num=2 Z=50
MLIN:TL_1 N_P1 N_P2 W=1.660 mm L=5.000 mm Subst="MSub1"
SweepPlan:Plan1 Start=2.0 GHz Stop=3.0 GHz Step=0.05 GHz
S_Param:SP1 SweepPlan="Plan1"
"""
    net_file = os.path.join(work_dir, "temp_port_test.net")
    with open(net_file, "w") as f:
        f.write(net_content)
    
    proc = subprocess.Popen([sim_exe, "temp_port_test.net"], cwd=work_dir, stdout=subprocess.PIPE, stderr=subprocess.PIPE, env=env, text=True)
    out, err = proc.communicate(timeout=5)
    print(f"[{name}] Return code: {proc.returncode}")
    if proc.returncode != 0:
        err_line = [l for l in out.splitlines() if "Error" in l or "error" in l]
        print(f"   Error: {err_line}")
