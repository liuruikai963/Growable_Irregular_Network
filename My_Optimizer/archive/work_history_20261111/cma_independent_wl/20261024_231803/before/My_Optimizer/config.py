# -*- coding: utf-8 -*-
"""
My_Optimizer —— Drain–RF–VDD 三端口一体化优化集中参数配置
用户专用: 所有实验指标与算法超参数集中在此修改，改完一键运行！
"""

# ======================================================================
# 1. 核心阻抗与直流供电设置
# ======================================================================
# 针对 Cree CGH40010F / MACOM CG2H40010F 功放管
# 注: 旧版标量 Z_TARGET 已正式废除，系统统一由 Load_Pull_Engine 提取多频点轨迹 Z_TRAJECTORY_FILE

# 输出负载阻抗 (标准 50 欧姆天线或负载)
Z_LOAD = 50.0 + 0j

# 直流供电设置
VDS_VOLTAGE = 28.0        # 漏极直流供电电压 (V)
VGS_VOLTAGE = -2.7        # 栅极静态偏置电压 (V, 对应 IDQ ≈ 265mA)
R_DC_MAX = 0.30           # 供电微带线最大允许直流电阻 (Ohm)

# ADS 官方求解器与器件模型路径
ADS_ROOT = r"D:\study\scientific research\ADS\ADS2020"
CGH40_LIB_PATH = r"D:/study/research/project/ADS/demo/F_wrk/CGH40_r6_converted/circuit/models/CGH40_r6.library"

# ======================================================================
# 2. 频段与电容元件设置 (单位: GHz, pF) —— 2.6~4.0 GHz (42.4% 相对带宽，黄金全波工作区)
TARGET_BAND = (2.6, 4.0)  # 目标带内范围 (2.6 GHz - 4.0 GHz, 42.4% 相对带宽)

# 动态自适应带外监控窗口 (根据 TARGET_BAND 自动外扩 25%，拒斥手动换频计算)
_band_span = float(TARGET_BAND[1] - TARGET_BAND[0])
F_START = round(max(0.1, TARGET_BAND[0] - 0.25 * _band_span), 2)  # 自动向低频外扩监控
F_STOP = round(TARGET_BAND[1] + 0.25 * _band_span, 2)             # 自动向高频外扩监控
F_STEP = 0.05                                                    # 扫描步长 (GHz)

# ======================================================================
# 全流程统一微波电容器件库 (村田 Murata 0402 官方高频器件契约 · 物料归一化 · 修改点 #37)
# ======================================================================
CAP_VENDOR = "Murata"
CAP_PART_NUMBER = "GRM1555C1H150GA01"   # 村田 0402 15pF 50V C0G ±2% 射频电容
CAP_VALUE_PF = 15.0                     # 全流程统一标称容值 (pF)

# 阶段一输出三端口网络电容 (彻底切除 8.2pF，对齐导师 C13/C15)
C_BLOCK_PF = 15.0                       # 输出串联隔直电容 (15pF 0402 C0G)
C_BYPASS_PF = 15.0                      # 漏极偏置射频旁路接地电容 (15pF 0402 C0G)

# 阶段二输入三端口网络电容 (对齐导师工程 EFJ3: 3Ω // 15pF)
IN_C_BLOCK_PF = 15.0                    # 输入源端隔直电容 (15pF 0402 C0G)
IN_C_BYPASS_PF = 15.0                   # 栅极偏置射频旁路接地电容 (15pF 0402 C0G)
IN_C_STAB_PF = 15.0                     # 栅端稳定网络基准电容 (15pF 0402 C0G: 导师工程 C18 黄金参数)
IN_R_STAB_OHM = 3.0                     # 栅端稳定吸收电阻 (3.0Ω 0402, 配合 15pF 实现全频带绝对稳定 K>1.0)

# 宽带最佳负载阻抗轨迹文件 (由 Load_Pull_Engine 自动生成)
Z_TRAJECTORY_FILE = "broadband_zopt_trajectory.json"

# ======================================================================
# 2.2 设计目标真值契约 (版本十九 #74C) —— 目标文件的工况指纹与精度下限
#   铁律: 目标频点必须覆盖 TARGET_BAND 两端、工况必须与下列字段一致、网格步进 <= 1 Ω。
#   任一不符 => 管线前置守卫自动重扫; 重扫失败 => 硬失败, 严禁静默沿用旧目标。
# ======================================================================
DEVICE_MODEL = "CGH40010F"          # 器件大信号模型
PIN_DBM = 30.0                      # 大信号 HB 驱动功率 (CGH40010F 10W 正统饱和驱动 30.0 dBm)
TARGET_GRID_STEP_MAX_OHM = 1.0      # 目标轨迹允许的最大网格步进 (铁律第 3 条)
TARGET_GUARD_AUTORESCAN = True      # 签名不符时是否自动重扫 (False 则直接硬失败)

# 大信号 HB 恒定驱动评估基准 (单一事实源注入 · 全流程严格锁定 30.0 dBm 正统工况)
PIN_START = PIN_DBM                 # 单一恒定输入功率起始 (30.0 dBm)
PIN_STOP = PIN_DBM                  # 单一恒定输入功率终止 (30.0 dBm)
PIN_STEP = 1.0                      # 单点恒定驱动步进 (dBm)
PIN_ANCHOR_PAE = PIN_DBM            # 额定效率评估点 (30.0 dBm)
PIN_ANCHOR_POUT = PIN_DBM           # 额定饱和输出功率评估点 (30.0 dBm)
HB_ORDER = 5                        # 谐波平衡计算阶数
MAX_WORKERS = 8                     # 并发仿真线程数
MIN_GAIN_REQUIRED_DB = 10.5         # 最小增益硬门限 (dB): 工业底线 Gain >= 10.5 dB，以上自由发挥不封顶
POUT_MIN_FLOOR = PIN_DBM + MIN_GAIN_REQUIRED_DB  # 额定输出功率下限（dBm）：动态联动底线（30.0 + 10.5 = 40.5 dBm）

# ======================================================================
# 2.5 阶段二大信号 HB 仿真动态目标 (微波级联折减机制 · 破局点三)
# ======================================================================
IN_HB_GAIN_TARGET_DB = 13.5         # 整机加权增益目标 (dB, 考虑前级约 1dB 客观插损)
IN_HB_GAIN_FLOOR_DB = 11.5          # 带内最恶劣频点增益底线 (dB)
IN_HB_PAE_TARGET = 56.0             # 整机加权 PAE 目标 (%, 物理折减后健康合理区间)
IN_HB_GAIN_FLATNESS_MAX_DB = 1.0    # 带内增益起伏最大跨度 (dB)
IN_HB_POUT_FLOOR_DBM = PIN_DBM + MIN_GAIN_REQUIRED_DB  # 功率底线动态联动 (30.0 + 10.5 = 40.5 dBm)
IN_LAMBDA4_BIAS_W_MM = 0.6          # 栅偏置 λ/4 高阻线宽度 (mm)
IN_LAMBDA4_BIAS_L_MM = 15.4         # 栅偏置 λ/4 线初始长度 (mm, 对应基波中心 λg0/4)

# ======================================================================
# 3. 进化算法规模设置
# ======================================================================
POP_SIZE = 15             # 种群规模 (每代保留的电路数量) —— 版本十一 #21: 20→15
N_GENERATIONS = 25        # 进化代数 (总代数，实际收敛由提前停止+断点续训兜底) —— 版本十一 #21: 30→25
ELITE_COUNT = 3           # 精英保留数量
MUTATION_RATE = 0.85      # 变异概率

# ======================================================================
# 4. 阶段一输出网络搜索参考目标 (经验预算，不是物理上下界)
# ======================================================================
PASSIVE_IL_EST_DB = 0.35            # 微带匹配网络预估无源插入损耗 (dB, 对应 Rogers 4350B 导体与介质损耗，产生 ~0.922 效率折减)
TARGET_H2_MAX_OHM = 10.0            # 带外 2f0 谐波阻抗参考目标 (Ω；教科书初值，未做谐波load-pull)
TARGET_WAVEFORM_OVERLAP = 0.185     # 时域波形归一化重叠度达标线
MAX_TRUNK_SECTIONS = 4              # 输出主干最大阶梯探索节数上限 (锁定 4 节主干)

# ======================================================================
# 5. 阶段二输入网络设计门限与基准约束 (参数化单一事实源注入 · 拒斥硬编码 · 版本二十一 #36)
# ======================================================================
IN_S11_MEAN_THRESHOLD_DB = -10.0       # 带内平均回波损耗底线 (dB, 对标 He 学长 -7.5dB)
IN_S11_WORST_THRESHOLD_DB = -7.5       # 带内最恶劣频点反射底线 (dB)
IN_S21_TARGET_DB = -0.50               # 理想输入微带主通路插损基准 (dB)
IN_S21_FLATNESS_MAX_DB = 0.50          # 带内传输起伏平坦度门限 (dB)
IN_S31_ISOLATION_MIN_DB = -25.0        # 栅偏置端口射频隔离度底线 (dB)
IN_STABILITY_K_MIN = 1.0               # 低频绝对稳定门限
IN_PASSIVE_IL_EST_DB = 1.75            # 包含 3Ω 稳定对与级联微带的整机输入插损基准 (dB)

# 全阶段共同工艺下限与数值精度；0.35 mm 是当前设计工艺输入，待厂家确认。
TL_MIN_WIDTH_MM = 0.35
TL_DIMENSION_RESOLUTION_MM = 1e-6  # 网表保留6位小数；不是物理最短线长
TL_SEARCH_RELATIVE_SPAN = 0.50     # 围绕各自初值±50%，属于搜索预算而非物理上限
CO_TUNE_INITIAL_RELATIVE_STEP = 0.10

# 综合损失归一化缩放因子与惩罚权重
IN_SCALE_S11_MEAN = 8.0                # 平均 S11 归一化分母
IN_SCALE_S11_WORST = 4.0               # 最劣 S11 归一化分母
IN_SCALE_S21_TRANS = 0.30              # 传输插损归一化分母
IN_SCALE_S21_FLAT = 0.40               # 平坦度归一化分母
IN_SCALE_S31_ISO = 5.0                 # 隔离度归一化分母
IN_WEIGHT_REFL_WORST = 2.0             # 最差反射点惩罚权重
IN_WEIGHT_TRANS = 3.0                  # 传输插损惩罚权重
IN_WEIGHT_FLAT = 2.0                   # 平坦度起伏惩罚权重
IN_WEIGHT_ISO = 1.0                    # 偏置隔离惩罚权重
IN_WEIGHT_STAB = 100.0                 # 绝对稳定性一票否决权重

# ======================================================================
# 6. 阶段三双网合体双轨微调对标设置 (参数化单一事实源注入 · 拒斥硬编码 · 版本二十一 #40)
# ======================================================================
CO_TUNE_METHOD = "cmaes"           # 阶段三默认微调算法: "cmaes" (默认推荐 · 顶刊 CMA-ES 连续协方差协同微调) | "lamarck" | "dual_track"
CO_TUNE_ENABLE_LAMARCK = False     # 是否启用拉马克微调 (遵照决策默认禁用拉马克，全流程锁定 CMA-ES)
CO_TUNE_TARGET_PAE = 65.0          # PAE 期望目标门限 (%)
CO_TUNE_POUT_FLOOR_DBM = 39.50     # 10W 管芯最低饱和功率底线门禁 (dBm)
CO_TUNE_MIN_GAIN_DB = 8.50         # 大信号深饱和增益安全底线 (dB)
CO_TUNE_WEIGHT_GAIN = 0.50         # 双核目标函数中 Gain 权重系数
CO_TUNE_CMAES_MAX_ITERS = 30       # CMA-ES 赛道最大迭代代数
CO_TUNE_LAMARCK_ROUNDS = 6         # 物理拉马克微调最大轮次 (纯粗调架构定稿 6 轮)

# ======================================================================
# 7. 阶段四 CSTL 连续不规则微带微观转化与 HFSS 3D 全波验证设置 (参数驱动 · 拒斥硬编码)
# ======================================================================
# 基板物理参数 (单一事实源注入 · Rogers RO4350B)
SUB_ER = 3.66                       # 介质相对介电常数
SUB_H_MM = 0.762                    # 介质厚度 (mm)
COPPER_T_MM = 0.035                 # 铜箔厚度 (mm)
SUB_TAND = 0.0037                   # 介质损耗角正切
COPPER_COND = 5.813e7               # 铜电导率 (S/m)

# 扫频与网格剖分完全由当前 TARGET_BAND 动态派生，支持任意宽频工况
EM_SUBSTRATE_NAME = "Rogers4350B"   # 高频板材类型
EM_SUBSTRATE_ER = SUB_ER            # 介质相对介电常数 (3.66)
EM_SUBSTRATE_H_MM = SUB_H_MM        # 介质厚度 (0.762 mm)
EM_SUBSTRATE_T_MM = COPPER_T_MM     # 铜箔厚度 (0.035 mm)
EM_SUBSTRATE_TAND = SUB_TAND        # 介质损耗角正切 (0.0037)
EM_SUBSTRATE_MARGIN_MM = 10.0       # 板框外扩安全距离 (mm)
EM_AIRBOX_HEIGHT_MM = 15.0          # 辐射吸收空气盒子净空高度 (mm)
EM_MAX_DELTA_S = 0.02               # HFSS 自适应网格剖分收敛门限
EM_MAX_PASSES = 12                  # 自适应网格最大迭代步数
ENABLE_CSTL = False                 # 阶段四全波流线控制开关 (遵照战略指示: 冲刺 MWTL 短文禁用 CSTL 流线，全面对齐 Chen 阶梯与倒圆角方案)
CORNER_STYLE = "filleted"           # 微带转角平滑样式: "filleted" (Chen 顶刊实物同款自适应倒圆角) | "stepped" (直角阶梯)
FILLET_RADIUS_MM = 0.30             # 倒圆角基准半径 (mm)
FILLET_RADIUS_MAIN_MAX_MM = 0.30    # 主干阶梯倒圆角半径上限 (mm, 与阶梯高差自适应)
FILLET_RADIUS_BRANCH_MAX_MM = 0.12  # 偏置与调谐支节 T 型接头倒圆角上限 (mm, 严格不超过细线线宽 20%)
FILLET_CAP_COMP_DL_MM = 0.12        # 削角过余电容微缩自适应长度微补 (mm, 恢复高频相移与谐振匹配)
EM_CSTL_FOURIER_ORDER = 2           # CSTL 傅里叶平滑微观阶数 (m=2)


# 版本28：频点、扫描、数值综合及接头/版图契约
TARGET_FREQ_COUNT = 5  # 负责人最新决定：阶段评价统一使用5个频点
ADS_LICENSE_SPEC = r"27009@127.0.0.1;D:\study\scientific research\ADS\license.lic"
PULL_FINE_STEP_OHM = 0.5
PULL_REGION_PAE_DROP_PP = 2.0
SOURCE_PULL_COARSE_STEP_OHM = 4.0
SOURCE_PULL_RADIUS_OHM = 12.0
SOURCE_PULL_MAX_EXPANSIONS = 2
SYNTH_MAX_EVALS = 80
BIAS_TUNE_MAX_EVALS = 24
HB_TUNE_STEP_FRACTIONS = (0.08, 0.04, 0.02)  # 每轮遍历全部允许的 W/L，不按前几个元件截断
HB_TUNE_MIN_IMPROVEMENT = 1e-6
HB_FUND_OVERSAMPLE = 2  # pull、单网和双网 HB 使用同一数值精度设置
STUB_INITIAL_CDS_PF = 1.30  # 近似寄生补偿初值，尚非当前器件内部参数识别结果
STUB_INITIAL_LBOND_NH = 0.20
STUB_INITIAL_PARASITIC_REFERENCE = 'unverified_package_equivalent_seed'
IDEAL_SOURCE_REFERENCE = 'biased_small_signal_conjugate_seed'
IDEAL_SOURCE_HARMONICS_OHM = {k: 50+0j for k in range(2, HB_ORDER+1)}
IDEAL_LOAD_HARMONICS_OHM = {k: 50+0j for k in range(2, HB_ORDER+1)}
IDEAL_TUNER_SOURCE_PROVENANCE = ('biased device/RC S11, drain 50ohm, initial condition only; '
                                 'not nonlinear optimum')
JUNCTION_MODEL = "MTEE_ADS"
JUNCTION_CLEARANCE_MM = 0.05  # 制造/连接裕量，可按工艺修改
COPPER_MIN_CLEARANCE_MM = JUNCTION_CLEARANCE_MM  # 暂定仿真设计间距，待板厂确认
COPPER_CLEARANCE_REFERENCE = 'provisional_design_input_not_fabricator_rule'
GEOMETRY_BACKTRACK_STEPS = 12  # 搜索预算；不定义物理尺寸上限
CO_TUNE_GEOMETRY_RETRIES = 4
JUNCTION_VALIDATE_TO_GHZ = TARGET_BAND[1] * HB_ORDER
EM_VERSION = "2023.1"
EM_EXE_PATH = r"D:\study\scientific research\HFSS\AnsysEM\v231\Win64\ansysedt.exe"
EM_DEVICE_GAP_MM = 8.0  # 临时器件接口间距，非最终加工尺寸
EM_PAD_LENGTH_MM = 0.6
EM_PAD_WIDTH_MM = 0.6
EM_PAD_GAP_MM = 0.3
EM_TIMEOUT_SECONDS = 7200

def target_freqs():
    lo, hi = map(float, TARGET_BAND)
    if not 0 < lo < hi <= 5.0:
        raise ValueError("目标频带须满足 0 < f_min < f_max <= 5 GHz")
    if TARGET_FREQ_COUNT < 2:
        raise ValueError("目标频点必须覆盖两个端点")
    return tuple(round(lo + i * (hi-lo)/(TARGET_FREQ_COUNT-1), 6)
                 for i in range(TARGET_FREQ_COUNT))
