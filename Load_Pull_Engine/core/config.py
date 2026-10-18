# -*- coding: utf-8 -*-
"""
Load_Pull_Engine Configuration
参数化集中配置文件：统一管理晶体管模型、偏置、工作频段、功率扫描与阻抗网格定义
"""
import os

# 1. 晶体管模型与 ADS 库路径
ADS_ROOT = r"D:\study\scientific research\ADS\ADS2020"
CGH40_LIB_PATH = r"D:/study/research/project/ADS/demo/F_wrk/CGH40_r6_converted/circuit/models/CGH40_r6.library"
DEVICE_MODEL = "CGH40010F"      # 器件大信号模型标识 (写入目标元数据签名)

# 2. 静态偏置与射频参数 (动态同步 My_Optimizer/config.py 单一事实源)
import sys, importlib.util
try:
    _proj = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
    _my_opt_cfg = os.path.join(_proj, "My_Optimizer", "config.py")
    if os.path.exists(_my_opt_cfg):
        _spec = importlib.util.spec_from_file_location("my_opt_config_source", _my_opt_cfg)
        _opt_config = importlib.util.module_from_spec(_spec)
        _spec.loader.exec_module(_opt_config)
        VDS_VOLTAGE = getattr(_opt_config, "VDS_VOLTAGE", 28.0)
        VGS_VOLTAGE = getattr(_opt_config, "VGS_VOLTAGE", -2.70)
        TARGET_BAND = getattr(_opt_config, "TARGET_BAND", (1.8, 3.6))
        PIN_DBM = getattr(_opt_config, "PIN_DBM", 30.0)
        DEVICE_MODEL = getattr(_opt_config, "DEVICE_MODEL", "CGH40010F")
    else:
        VDS_VOLTAGE = 28.0
        VGS_VOLTAGE = -2.70
        TARGET_BAND = (1.8, 3.6)
        PIN_DBM = 30.0
        DEVICE_MODEL = "CGH40010F"
except Exception:
    VDS_VOLTAGE = 28.0
    VGS_VOLTAGE = -2.70
    TARGET_BAND = (1.8, 3.6)
    PIN_DBM = 30.0
    DEVICE_MODEL = "CGH40010F"

F0_GHZ = (TARGET_BAND[0] + TARGET_BAND[1]) / 2.0           # 核心中心频率 (GHz)
HB_ORDER = 5            # 谐波平衡计算阶数

# 3. 输入功率设置 (全流程严格锁定 30.0 dBm 恒定大信号基准)
PIN_START = PIN_DBM        # 恒定驱动起始功率 (30.0 dBm)
PIN_STOP = PIN_DBM         # 恒定驱动终止功率 (30.0 dBm)
PIN_STEP = 1.0             # 功率步进 (dBm)

# 4. 关键评估功率点 (提取等高线锚点)
PIN_ANCHOR_PAE = PIN_DBM   # 额定效率评估点 (30.0 dBm)
PIN_ANCHOR_POUT = PIN_DBM  # 额定饱和输出功率评估点 (30.0 dBm)

# 5. 阻抗网格扫描范围 (覆盖 GaN 功放核心高能阻抗区)
# 实部 R: 8 ~ 34 Ohm (步进 2 Ohm)
# 虚部 X: -12 ~ +22 Ohm (步进 2 Ohm)
R_MIN = 8.0
R_MAX = 34.0
R_STEP = 2.0

X_MIN = -12.0
X_MAX = 22.0
X_STEP = 2.0

# 6. 对标历史阻抗参考点
Z_TARGET_REF = complex(19.666, 7.542)

# 7. 并行加速进程数 (利用多核 CPU 加速 ADS hpeesofsim 求解)
MAX_WORKERS = 4
