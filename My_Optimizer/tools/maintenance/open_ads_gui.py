# -*- coding: utf-8 -*-
"""
Python 一键操控启动 ADS 2020 GUI 界面脚本
功能:
  1. 自动检查并启动后台 ADS 许可证服务 (lmgrd);
  2. 自动设置 ADS 完整的 64 位图形界面运行环境与库路径;
  3. 一键启动 ADS 2020 图形界面并直接挂载 work/ads_workspace 工作空间;
  4. 支持在 GUI 中直接查看进化微带与理想基准的数据集.
"""
import os
import sys
import subprocess

ADS_ROOT = r"D:\study\scientific research\ADS\ADS2020"
WORKSPACE = r"D:\study\research\project\HFSS\Growable_Irregular_Network\work\ads_workspace"
ADS_BIN = os.path.join(ADS_ROOT, "bin", "ads.exe")
LICENSE_FILE = r"D:\study\scientific research\ADS\license.lic"
LMGRD = r"D:\study\scientific research\ADS\EEsof_License_Tools\bin\win32_64\lmgrd.exe"

def ensure_license():
    """确保许可证已在运行"""
    print("[1/3] 检查并确保 ADS 许可证服务处于就绪状态...")
    try:
        subprocess.Popen(
            [LMGRD, "-z", "-c", LICENSE_FILE],
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
            creationflags=subprocess.CREATE_NO_WINDOW if os.name == 'nt' else 0
        )
    except Exception as e:
        print(f"      许可证检查提示: {e}")

def launch_ads_gui():
    """启动 ADS 2020 GUI 界面并打开工作区"""
    ensure_license()
    
    print(f"[2/3] 配置 ADS 2020 运行环境...")
    env = os.environ.copy()
    env["HPEESOF_DIR"] = ADS_ROOT
    env["SIMARCH"] = "win32_64"
    env["PYTHONHOME"] = os.path.join(ADS_ROOT, "tools", "win32_64", "python")
    env["PYTHONPATH"] = os.path.join(ADS_ROOT, "tools", "win32_64", "python", "Lib")
    
    extra_paths = [
        os.path.join(ADS_ROOT, "bin"),
        os.path.join(ADS_ROOT, "lib", "win32_64"),
        os.path.join(ADS_ROOT, "circuit", "lib.win32_64"),
        os.path.join(ADS_ROOT, "adsptolemy", "lib.win32_64"),
        os.path.join(ADS_ROOT, "adsptolemy", "bin.win32_64"),
        os.path.join(ADS_ROOT, "tools", "win32_64"),
        os.path.join(ADS_ROOT, "tools", "win32_64", "python"),
    ]
    env["PATH"] = ";".join(extra_paths) + ";" + env.get("PATH", "")
    
    print(f"[3/3] 正在启动 ADS 2020 图形界面 (GUI)...")
    print(f"      正在加载工程: {WORKSPACE}")
    
    proc = subprocess.Popen(
        [ADS_BIN, WORKSPACE],
        env=env,
        cwd=WORKSPACE,
        shell=False
    )
    print("\n" + "=" * 60)
    print("  [成功] ADS 2020 图形界面已启动！")
    print("  您可以在弹出的 ADS 窗口中自由浏览原理图、版图与仿真结果。")
    print("=" * 60)

if __name__ == '__main__':
    launch_ads_gui()
