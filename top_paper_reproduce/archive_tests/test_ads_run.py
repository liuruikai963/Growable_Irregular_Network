# -*- coding: utf-8 -*-
import subprocess
import os
import sys
import re

ads_dir = r"D:\study\scientific research\ADS\ADS2020"
sim_exe = os.path.join(ads_dir, "bin", "hpeesofsim.exe")
dsdump_exe = os.path.join(ads_dir, "bin", "dsdump.exe")
net_path = r"d:\study\research\project\HFSS\Growable_Irregular_Network\top_paper_reproduce\test_run.net"
ds_path = net_path + ".ds"

# 配置 ADS 完整的环境变量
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

print("1. 正在调用 hpeesofsim.exe 运行仿真...")
proc = subprocess.Popen(
    [sim_exe, net_path],
    cwd=r"d:\study\research\project\HFSS\Growable_Irregular_Network\top_paper_reproduce",
    stdout=subprocess.PIPE,
    stderr=subprocess.PIPE,
    env=env,
    text=True
)
stdout, stderr = proc.communicate(timeout=15)
print(f"求解器退出码: {proc.returncode}")
if proc.returncode != 0:
    print("STDERR:", stderr)
    sys.exit(1)

print("2. 正在解析数据集 (dsdump)...")
ds_proc = subprocess.Popen(
    [dsdump_exe, ds_path],
    stdout=subprocess.PIPE,
    stderr=subprocess.PIPE,
    text=True
)
ds_out, _ = ds_proc.communicate(timeout=10)

lines = ds_out.splitlines()
idx = 0
results = []
while idx < len(lines):
    line = lines[idx].strip()
    m = re.match(r'^\d+:\s+([0-9.eE+-]+)$', line)
    if m:
        freq = float(m.group(1))
        s11_re, s11_im = [float(x) for x in lines[idx+1].strip('() \t').split(',')]
        s12_re, s12_im = [float(x) for x in lines[idx+2].strip('() \t').split(',')]
        s21_re, s21_im = [float(x) for x in lines[idx+3].strip('() \t').split(',')]
        s22_re, s22_im = [float(x) for x in lines[idx+4].strip('() \t').split(',')]
        s11_c = complex(s11_re, s11_im)
        s21_c = complex(s21_re, s21_im)
        s11_db = 20 * (abs(s11_c) + 1e-12)
        s21_db = 20 * (abs(s21_c) + 1e-12)
        import math
        s11_db = 20 * math.log10(abs(s11_c) + 1e-12)
        s21_db = 20 * math.log10(abs(s21_c) + 1e-12)
        results.append((freq / 1e9, s11_db, s21_db))
        idx += 7
    else:
        idx += 1

print(f"成功提取 {len(results)} 个频点的 S 参数:")
for f_ghz, s11_db, s21_db in results[:5]:
    print(f"  Freq: {f_ghz:.2f} GHz | S11: {s11_db:6.2f} dB | S21: {s21_db:6.2f} dB")
print("  ...")
for f_ghz, s11_db, s21_db in results[-2:]:
    print(f"  Freq: {f_ghz:.2f} GHz | S11: {s11_db:6.2f} dB | S21: {s21_db:6.2f} dB")
print("测试圆满成功！")