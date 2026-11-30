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

# 负责人确认的运行版本，不自动递增；一键脚本可显式指定本次运行标签。
import os
ALGORITHM_VERSION = os.environ.get('MY_OPT_ALGORITHM_VERSION', 'v29')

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
MIN_GAIN_REQUIRED_DB = float(os.environ.get('MY_OPT_CMA_MIN_GAIN_DB', '11.0'))  # 最低大信号增益门限 (dB)，以可用输入功率为基准
POUT_MIN_FLOOR = PIN_DBM + MIN_GAIN_REQUIRED_DB  # 额定输出功率下限（dBm）：动态联动底线（30.0 + 11.0 = 41.0 dBm）

# ======================================================================
# 2.5 输入网物理骨架初值
# ======================================================================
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
TARGET_H2_MAX_OHM = 10.0            # 带外 2f0 谐波阻抗参考目标 (Ω；教科书初值，未做谐波load-pull)
TARGET_WAVEFORM_OVERLAP = 0.185     # 时域波形归一化重叠度达标线
MAX_TRUNK_SECTIONS = 5              # 搜索预算上限，允许少于此数的网络胜出

# ======================================================================
# 5. 阶段二输入网络设计门限与基准约束 (参数化单一事实源注入 · 拒斥硬编码 · 版本二十一 #36)
# ======================================================================
IN_S11_MEAN_THRESHOLD_DB = -10.0       # 带内平均回波损耗底线 (dB, 对标 He 学长 -7.5dB)
IN_S11_WORST_THRESHOLD_DB = -7.5       # 带内最恶劣频点反射底线 (dB)
IN_S21_TARGET_DB = -0.50               # 理想输入微带主通路插损基准 (dB)
IN_S21_FLATNESS_MAX_DB = 0.50          # 带内传输起伏平坦度门限 (dB)
IN_S31_ISOLATION_MIN_DB = -20.0        # 栅偏置端口射频隔离度底线 (dB)
IN_STABILITY_K_MIN = 1.0               # 低频绝对稳定门限

# 全阶段统一工程物理唯二下限与安全上限 (版本36计划 · 拒斥加工复杂假上限)
TL_MIN_WIDTH_MM = 1.00
TL_BIAS_HIGH_Z_MIN_WIDTH_MM = 0.80
TL_MIN_LENGTH_MM = 1.00
TL_UNBOUNDED_MAX_MM = 30.00
TL_DIMENSION_RESOLUTION_MM = 1e-6  # 网表保留6位小数；不是物理最短线长
TL_SEARCH_RELATIVE_SPAN = 0.50     # 围绕各自初值±50%，属于搜索预算而非物理上限
CO_TUNE_INITIAL_RELATIVE_STEP = 0.10


# ======================================================================
# 6. 阶段三双网CMA微调设置 (参数化单一事实源注入 · 拒斥硬编码 · 版本二十一 #40)
# ======================================================================
CO_TUNE_TARGET_PAE = 65.0          # PAE 期望目标门限 (%)
CO_TUNE_CMAES_MAX_ITERS = 30       # 固定代数预算；正常完成不等于收敛
CO_TUNE_CMAES_SEED = 42
CMA_PAE_AVERAGING = os.environ.get('MY_OPT_CMA_PAE_AVERAGING', 'trapezoidal')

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
EM_HB_ORDER = 7                    # 仅阶段四；前三阶段与pull仍使用HB_ORDER
EM_MIN_CONVERGED_PASSES = 1       # 连续达标轮数；Delta S仍由EM_MAX_DELTA_S控制
EM_INTERPOLATION_TOLERANCE_PERCENT = 1.0  # 插值扫频误差容差（%）
EM_ADAPTIVE_FREQUENCY_GHZ = 16.0    # 高频精度需另行验证，不等于28 GHz网格收敛
ENABLE_CSTL = False                 # 阶段四全波流线控制开关 (遵照战略指示: 冲刺 MWTL 短文禁用 CSTL 流线，全面对齐 Chen 阶梯与倒圆角方案)
CORNER_STYLE = "filleted"           # 微带转角平滑样式: "filleted" (Chen 顶刊实物同款自适应倒圆角) | "stepped" (直角阶梯)
FILLET_RADIUS_MM = 0.30             # 倒圆角基准半径 (mm)
FILLET_RADIUS_MAIN_MAX_MM = 0.30    # 主干阶梯倒圆角半径上限 (mm, 与阶梯高差自适应)
FILLET_RADIUS_BRANCH_MAX_MM = 0.30  # 支节与偏置接头圆角上限；短边按几何限制缩小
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
SYNTH_STEP_FRACTIONS = (0.08, 0.04, 0.02)  # 无源区域综合步长；非末端HB轮数/步长
PASSIVE_GROWTH_BEAM_WIDTH = 3
PASSIVE_SMITH_SEARCH_MODE = 'verified_pruning'  # exhaustive / order_only / verified_pruning
FIXED_INTERFACE_WIDTH_MM = 1.6
FIXED_INTERFACE_LENGTH_MM = 1.6
PASSIVE_BRANCH_SPLIT_FRACTIONS = (0.25, 1.0 / 3.0, 0.5, 2.0 / 3.0, 0.75)  # 每段主干的内部位置
PASSIVE_BRANCH_WIDTH_MIN_MM = 1.0
PASSIVE_BRANCH_WIDTH_MAX_MM = 5.0
PASSIVE_BRANCH_WIDTH_POINTS = 9
PASSIVE_BIAS_WIDTHS_MM = (0.8, 1.5, 2.5, 3.0)
PASSIVE_BIAS_SECOND_WIDTHS_MM = (1.0, 2.5, 4.0, 5.0)
PASSIVE_BIAS_LENGTH_MIN_MM = 1.0
PASSIVE_BIAS_LENGTH_MAX_MM = 20.0
PASSIVE_BIAS_LENGTH_POINTS = 39
PASSIVE_BRANCH_EXTENSION_FRACTIONS = (0.25, 0.50, 0.75)
BRANCH_HARMONIC_K = 0.0  # 基波项系数为 1 时的二次谐波系数
PASSIVE_GROWTH_MAX_STEPS = 6
PASSIVE_GROWTH_MAX_SOLVER_CALLS = 4000
PASSIVE_GROWTH_LOCAL_MAX_EVALS = 27  # 每个候选局部微调的最大评价次数
PASSIVE_GROWTH_TERMINAL_RESERVE = 800
PASSIVE_GROWTH_DIVERSITY_TOLERANCE = 0.02  # Gamma 区域距离接近时保留不同拓扑
PASSIVE_RANK_DISTANCE_TOLERANCE = 0.005  # 近似相当的最大Gamma偏差内比较传输等指标
PASSIVE_RANK_MEAN_TOLERANCE = 0.005
PASSIVE_RANK_TRANSFER_TOLERANCE_DB = 0.1
PASSIVE_HARMONIC_REFERENCE_OHM = None  # 可选逐频工程参考；未验证时不启用谐波目标
PASSIVE_SPLIT_EQUIV_TOLERANCE = 1e-4  # 拆分前后复数 S 参数的允许数值差
HB_TUNE_W_STEP_MM = 0.2
HB_TUNE_L_STEP_MM = 0.4
HB_PAE_MIN_PERCENT = 55.0  # 四阶段最低PAE保护/考核线；低于此线优先减小缺口
HB_COMPARE_TOL = 1e-6  # 软件比较容差，不代表HB截断误差或物理精度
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
EM_TIMEOUT_SECONDS = 28800

def target_freqs():
    lo, hi = map(float, TARGET_BAND)
    if not 0 < lo < hi <= 5.0:
        raise ValueError("目标频带须满足 0 < f_min < f_max <= 5 GHz")
    if TARGET_FREQ_COUNT < 2:
        raise ValueError("目标频点必须覆盖两个端点")
    return tuple(round(lo + i * (hi-lo)/(TARGET_FREQ_COUNT-1), 6)
                 for i in range(TARGET_FREQ_COUNT))
