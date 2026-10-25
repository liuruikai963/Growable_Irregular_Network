import ctypes
import os

ads_bin = r"D:\study\scientific research\ADS\ADS2020\bin"
os.add_dll_directory(ads_bin)
dll_path = os.path.join(ads_bin, "hpeesofsim_private51.dll")

try:
    ctypes.WinDLL(dll_path)
    print("成功加载 hpeesofsim_private51.dll!")
except Exception as e:
    print("加载失败:", e)