# -*- coding: utf-8 -*-
"""
ADS Load-Pull Simulator
生成特定负载阻抗 ZL = RL + jXL 的大信号 HB 网表，驱动 hpeesofsim 求解并提取非线性指标
"""
import os
import sys
import math
import re
import subprocess
from dataclasses import dataclass, field
from typing import List, Dict, Optional, Tuple
from concurrent.futures import ThreadPoolExecutor, as_completed

# 适配作为 My_Optimizer/load_pull 模块运行
LOAD_PULL_DIR = os.path.dirname(os.path.abspath(__file__))
MY_OPT_DIR = os.path.dirname(LOAD_PULL_DIR)
CORE_DIR = os.path.join(MY_OPT_DIR, "core")
PROJECT_ROOT = os.path.dirname(MY_OPT_DIR)
for p in (MY_OPT_DIR, CORE_DIR, PROJECT_ROOT):
    if p not in sys.path:
        sys.path.insert(0, p)

from license_manager import ensure_license
import config

if sys.stdout:
    try:
        sys.stdout.reconfigure(encoding='utf-8', errors='replace')
    except Exception:
        pass


@dataclass
class LoadPullPointResult:
    """单个阻抗点的大信号 HB 仿真结果"""
    r_load: float
    x_load: float
    success: bool
    error_msg: str = ""
    
    pin_list: List[float] = field(default_factory=list)
    pout_list: List[float] = field(default_factory=list)
    pae_list: List[float] = field(default_factory=list)
    gain_list: List[float] = field(default_factory=list)
    pdc_list: List[float] = field(default_factory=list)
    
    # 锚点性能指标
    pae_at_anchor_pae: float = 0.0      # Pin = 29 dBm 处的 PAE (%)
    pout_at_anchor_pae: float = 0.0     # Pin = 29 dBm 处的 Pout (dBm)
    gain_at_anchor_pae: float = 0.0     # Pin = 29 dBm 处的 Gain (dB)
    
    pae_at_anchor_pout: float = 0.0     # Pin = 33 dBm 处的 PAE (%)
    pout_at_anchor_pout: float = 0.0    # Pin = 33 dBm 处的 Pout (dBm)
    pdc_at_anchor_pout: float = 0.0     # Pin = 33 dBm 处的 Pdc (W)
    
    max_pae: float = 0.0                # 全 Pin 扫描范围内的峰值 PAE (%)
    max_pout: float = 0.0               # 全 Pin 扫描范围内的最大 Pout (dBm)


def get_adaptive_gate_match(freq_ghz: float) -> Tuple[float, float]:
    """
    根据工作频率自适应计算 Cree CGH40010F 栅极激励匹配网络 (C_shunt, L_series)
    消除高频端 LC 并联短路效应，确保 1.8-4.5 GHz 超宽带内管芯均获得饱和激励驱动
    """
    points = [
        (1.8, 2.0, 0.05),
        (2.4, 7.5, 0.60),
        (2.8, 2.0, 0.60),
        (3.2, 4.5, 0.30),
        (3.6, 3.0, 0.15),
        (4.0, 2.0, 0.10),
        (4.5, 1.5, 0.05),
    ]
    if freq_ghz <= points[0][0]:
        return points[0][1], points[0][2]
    if freq_ghz >= points[-1][0]:
        return points[-1][1], points[-1][2]
    for i in range(len(points) - 1):
        f1, c1, l1 = points[i]
        f2, c2, l2 = points[i+1]
        if f1 <= freq_ghz <= f2:
            ratio = (freq_ghz - f1) / (f2 - f1)
            return round(c1 + ratio * (c2 - c1), 3), round(l1 + ratio * (l2 - l1), 3)
    return 2.0, 0.10


class ADSLoadPullSimulator:
    """ADS 批量负载牵引求解器"""
    def __init__(self, work_dir: Optional[str] = None):
        self.work_dir = work_dir if work_dir else os.path.join(LOAD_PULL_DIR, "runs")
        os.makedirs(self.work_dir, exist_ok=True)
        
        self.sim_exe = os.path.join(config.ADS_ROOT, "bin", "hpeesofsim.exe")
        self.dsdump_exe = os.path.join(config.ADS_ROOT, "bin", "dsdump.exe")
        self.cgh40_lib = config.CGH40_LIB_PATH.replace("\\", "/")
        
        # 环境变量
        self.env = os.environ.copy()
        self.env["HPEESOF_DIR"] = config.ADS_ROOT
        self.env["SIMARCH"] = "win32_64"
        self.env["LM_LICENSE_FILE"] = r"D:\study\scientific research\ADS\license.lic"
        extra_paths = [
            os.path.join(config.ADS_ROOT, "bin"),
            os.path.join(config.ADS_ROOT, "lib", "win32_64"),
            os.path.join(config.ADS_ROOT, "circuit", "lib.win32_64"),
            os.path.join(config.ADS_ROOT, "adsptolemy", "lib.win32_64"),
            os.path.join(config.ADS_ROOT, "adsptolemy", "bin.win32_64"),
            os.path.join(config.ADS_ROOT, "tools", "win32_64"),
            os.path.join(config.ADS_ROOT, "tools", "win32_64", "python"),
        ]
        self.env["PATH"] = ";".join(extra_paths) + ";" + self.env.get("PATH", "")
        
        self._ensure_adslibconfig()

    def _ensure_adslibconfig(self):
        cfg_path = os.path.join(self.work_dir, "ADSlibconfig")
        with open(cfg_path, "w", encoding="utf-8") as f:
            f.write(f"CGH40_r6\t{self.cgh40_lib}\n")

    def build_netlist(self, r_load: float, x_load: float, run_id: str, f0_ghz: Optional[float] = None) -> str:
        """根据 RL 和 XL 生成大信号 HB 网表"""
        freq = f0_ghz if f0_ghz is not None else config.F0_GHZ
        omega = 2.0 * math.pi * freq * 1e9
        c_in_pf, l_in_nh = get_adaptive_gate_match(freq)
        
        # 确定电抗实现形式
        if abs(x_load) < 1e-4:
            load_block = f"R:R_load Vload 0 R={r_load:.4f}"
        elif x_load > 0:
            # 感性: 串联电感
            l_val_nh = (x_load / omega) * 1e9
            load_block = f"""R:R_load Vload N_mid R={r_load:.4f}
L:L_load N_mid 0 L={l_val_nh:.6f} nH R=1e-12 Ohm"""
        else:
            # 容性: 串联电容
            c_val_pf = (1.0 / (omega * abs(x_load))) * 1e12
            load_block = f"""R:R_load Vload N_mid R={r_load:.4f}
C:C_load N_mid 0 C={c_val_pf:.6f} pF"""

        netlist = f"""; ADS Load-Pull Simulation Netlist for ZL = ({r_load:.2f} + j{x_load:.2f}) Ohm @ {freq:.2f} GHz
Options ResourceUsage=yes UseNutmegFormat=no EnableOptim=no TopDesignName="{run_id}" DcopOutputNodeVoltages=yes DcopOutputPinCurrents=yes

RFpower=30
RFfreq={freq:.4f} GHz
Vhigh={config.VDS_VOLTAGE}
Vlow={config.VGS_VOLTAGE}

SweepPlan:Plan_Pswp Start={config.PIN_START} Stop={config.PIN_STOP} Step={config.PIN_STEP}

OutputPlan:HB1_Output \\
      Type="Output" \\
      UseEquationNestLevel=yes \\
      EquationNestLevel=2 \\
      EquationName[1]="Pdel_W" \\
      EquationName[2]="Pdel_dBm" \\
      EquationName[3]="Pdc" \\
      EquationName[4]="P_In_Watts" \\
      EquationName[5]="PAE" \\
      EquationName[6]="Gain_Transducer"

HB:HB1 MaxOrder=6 Freq[1]=RFfreq Order[1]={config.HB_ORDER} StatusLevel=2 FundOversample=2 MaxIters=100 \\
Restart=no UseAllSS_Freqs=yes SweepVar="RFpower" SweepPlan="Plan_Pswp" OutputPlan="HB1_Output"

#uselib "CGH40_r6" , "CGH40010F_r6_CGH40_r6"
"CGH40010F_r6_CGH40_r6":X1 N_gate N_drain 0 0 tcase=25 crth=5.0

Port:PORT1 N_rf_in 0 Num=1 Z=50 P[1]=dbmtow(RFpower) Freq[1]=RFfreq Noise=no
Short:I_input N_rf_in N_in_probe Mode=0 SaveCurrent=yes
C:C_in_block N_in_probe N_in_match C=1.0 uF

; 宽带自适应栅极激励匹配网络 (C_shunt, L_series)
C:C_in_shunt N_in_match 0 C={c_in_pf:.6f} pF
L:L_in_series N_in_match N_gate L={l_in_nh:.6f} nH R=1e-12 Ohm

V_Source:SRC_VGS Vs_low 0 Type="V_DC" Vdc=Vlow SaveCurrent=1
Short:Is_low Vs_low N_gate_choke Mode=0 SaveCurrent=yes
L:L_gate_choke N_gate_choke N_gate L=1.0 uH

V_Source:SRC_VDS Vs_high 0 Type="V_DC" Vdc=Vhigh SaveCurrent=1
Short:Is_high Vs_high N_drain_choke Mode=0 SaveCurrent=yes
L:L_drain_choke N_drain_choke N_drain L=1.0 uH

C:C_out_block N_drain N_load_probe C=1.0 uF
Short:Iload N_load_probe Vload Mode=0 SaveCurrent=yes

; --- 负载阻抗 ZL = ({r_load:.2f} + j{x_load:.2f}) ---
{load_block}

Pdel_W=0.5*real(Vload[1]*conj(Iload.i[1]))
Pdel_dBm=10*log(Pdel_W)+30
Pdc=real(Vs_high[0]*Is_high.i[0]+Vs_low[0]*Is_low.i[0])
P_In_Watts=0.5*real(N_in_probe[1]*conj(I_input.i[1]))
PAE=max2(100*(Pdel_W-P_In_Watts)/Pdc,0)
Gain_Transducer=Pdel_dBm-RFpower
"""
        return netlist

    # ==================================================================================
    # 版本十九 #74B: 谐波 load-pull —— 基波固定、独立扫描 Z(2f0)
    # ==================================================================================
    @staticmethod
    def _series_load_block(name_prefix: str, node_in: str, r: float, x: float,
                           omega: float, scale_l: float = 1.0, scale_c: float = 1.0) -> str:
        """
        生成"串联 R + (L 或 C)"对地支路, 使其在 omega (rad/s) 处呈现 Z = r + jx。

        scale_l / scale_c 用于把同一支路换算到 k 倍频 (k = f_target/f_base):
          - 串联电感: X = wL 随频率线性增大 -> 要在 k 倍频处呈现 X, 取 L = X/(k*w_base),
            即 scale_l = 1/k;
          - 串联电容: X = -1/(wC) 随频率反比减小 -> 要呈现 -|X|, 取 C = 1/(k*w_base*|X|),
            即 scale_c = 1/k。
        故 k=2 (二次谐波) 时 scale_l = scale_c = 0.5。
        """
        r_node = f"{name_prefix}_mid"
        if abs(x) < 1e-9:
            return f"R:{name_prefix}_R {node_in} 0 R={r:.4f}"
        if x > 0:
            l_nh = (x / omega) * scale_l * 1e9
            return (f"R:{name_prefix}_R {node_in} {r_node} R={r:.4f}\n"
                    f"L:{name_prefix}_L {r_node} 0 L={l_nh:.6f} nH R=1e-12 Ohm")
        c_pf = (1.0 / (omega * abs(x))) * scale_c * 1e12
        return (f"R:{name_prefix}_R {node_in} {r_node} R={r:.4f}\n"
                f"C:{name_prefix}_C {r_node} 0 C={c_pf:.6f} pF")

    @staticmethod
    def fundamental_z_at_2f0(r_f0: float, x_f0: float) -> complex:
        """
        基波负载支路在 2f0 处的实际阻抗 (用于换算漏极平面真实 Z(2f0))。
        串联实现下: 感性 -> R + j2X; 容性 -> R + jX/2。
        """
        if abs(x_f0) < 1e-9:
            return complex(r_f0, 0.0)
        return complex(r_f0, 2.0 * x_f0) if x_f0 > 0 else complex(r_f0, x_f0 / 2.0)

    def build_harmonic_lp_netlist(self, r_h: float, x_h: float, r_f0: float, x_f0: float,
                                  run_id: str, f0_ghz: Optional[float] = None) -> str:
        """
        谐波 load-pull 网表: 基波负载固定在 Z_opt(f0), 经 λ/4@f0 理想传输线隔离后
        在 N_harm 处挂载可扫描的二次谐波终端 Z(2f0) = r_h + j x_h。

        物理机制:
          - 隔离线 TLIN Z=50, E=90°, F=f0: 对 f0 呈 λ/4 -> 若支路在 f0 近似短路则主管
            看到的阻抗趋于无穷 (不加载基波); 对 2f0 呈 λ/2 -> 阻抗复现, 谐波终端原样
            呈现在主管节点上。此即"基波/谐波解耦位" d = λg(f0)/4 的电路实现 (#72 同源)。
          - HB 单音 Freq[1]=f0, MaxOrder=6 + Order[1]=5 -> 2f0 谐波分量在解算范围内。
        """
        freq = f0_ghz if f0_ghz is not None else config.F0_GHZ
        omega = 2.0 * math.pi * freq * 1e9
        c_in_pf, l_in_nh = get_adaptive_gate_match(freq)

        fund_block = self._series_load_block("fund", "Vload", r_f0, x_f0, omega)
        # k=2: 电抗元件需按 1/k 缩放, 才能在 2f0 处呈现目标 (r_h, x_h)
        harm_block = self._series_load_block("harm", "N_harm", r_h, x_h, omega,
                                            scale_l=0.5, scale_c=0.5)

        netlist = f"""; ADS Harmonic Load-Pull Netlist @ f0 = {freq:.2f} GHz
; 基波负载 Z(f0) = ({r_f0:.2f} + j{x_f0:.2f}) Ohm  (固定, 来自 #74A 校验后轨迹)
; 二次谐波终端 Z(2f0) = ({r_h:.2f} + j{x_h:.2f}) Ohm  (本次扫描点)
Options ResourceUsage=yes UseNutmegFormat=no EnableOptim=no TopDesignName="{run_id}" DcopOutputNodeVoltages=yes DcopOutputPinCurrents=yes

RFpower=30
RFfreq={freq:.4f} GHz
Vhigh={config.VDS_VOLTAGE}
Vlow={config.VGS_VOLTAGE}

SweepPlan:Plan_Pswp Start={config.PIN_START} Stop={config.PIN_STOP} Step={config.PIN_STEP}

OutputPlan:HB1_Output \\
      Type="Output" \\
      UseEquationNestLevel=yes \\
      EquationNestLevel=2 \\
      EquationName[1]="Pdel_W" \\
      EquationName[2]="Pdel_dBm" \\
      EquationName[3]="Pdc" \\
      EquationName[4]="P_In_Watts" \\
      EquationName[5]="PAE" \\
      EquationName[6]="Gain_Transducer"

HB:HB1 MaxOrder=6 Freq[1]=RFfreq Order[1]={config.HB_ORDER} StatusLevel=2 FundOversample=2 MaxIters=100 \\
Restart=no UseAllSS_Freqs=yes SweepVar="RFpower" SweepPlan="Plan_Pswp" OutputPlan="HB1_Output"

#uselib "CGH40_r6" , "CGH40010F_r6_CGH40_r6"
"CGH40010F_r6_CGH40_r6":X1 N_gate N_drain 0 0 tcase=25 crth=5.0

Port:PORT1 N_rf_in 0 Num=1 Z=50 P[1]=dbmtow(RFpower) Freq[1]=RFfreq Noise=no
Short:I_input N_rf_in N_in_probe Mode=0 SaveCurrent=yes
C:C_in_block N_in_probe N_in_match C=1.0 uF

; 宽带自适应栅极激励匹配网络 (C_shunt, L_series)
C:C_in_shunt N_in_match 0 C={c_in_pf:.6f} pF
L:L_in_series N_in_match N_gate L={l_in_nh:.6f} nH R=1e-12 Ohm

V_Source:SRC_VGS Vs_low 0 Type="V_DC" Vdc=Vlow SaveCurrent=1
Short:Is_low Vs_low N_gate_choke Mode=0 SaveCurrent=yes
L:L_gate_choke N_gate_choke N_gate L=1.0 uH

V_Source:SRC_VDS Vs_high 0 Type="V_DC" Vdc=Vhigh SaveCurrent=1
Short:Is_high Vs_high N_drain_choke Mode=0 SaveCurrent=yes
L:L_drain_choke N_drain_choke N_drain L=1.0 uH

C:C_out_block N_drain N_load_probe C=1.0 uF
Short:Iload N_load_probe Vload Mode=0 SaveCurrent=yes

; --- 基波负载 Z(f0) = ({r_f0:.2f} + j{x_f0:.2f}) Ohm ---
{fund_block}

; --- 二次谐波终端隔离线 (λ/4 @ f0 => f0 隔离 / 2f0 复现) ---
TLIN:TL_harm_iso N_load_probe N_harm Z=50.0 E=90.0 F={freq:.4f} GHz

; --- 二次谐波终端 Z(2f0) = ({r_h:.2f} + j{x_h:.2f}) Ohm ---
{harm_block}

Pdel_W=0.5*real(Vload[1]*conj(Iload.i[1]))
Pdel_dBm=10*log(Pdel_W)+30
Pdc=real(Vs_high[0]*Is_high.i[0]+Vs_low[0]*Is_low.i[0])
P_In_Watts=0.5*real(N_in_probe[1]*conj(I_input.i[1]))
PAE=max2(100*(Pdel_W-P_In_Watts)/Pdc,0)
Gain_Transducer=Pdel_dBm-RFpower
"""
        return netlist

    def simulate_harmonic_point(self, r_h: float, x_h: float, r_f0: float, x_f0: float,
                                idx: int = 0, f0_ghz: Optional[float] = None) -> LoadPullPointResult:
        """
        扫描一个二次谐波终端点 (基波负载固定为 Z_opt(f0))。
        返回结果的 r_load/x_load 字段承载的是谐波终端坐标, 便于复用同一套扫描统计。
        """
        freq = f0_ghz if f0_ghz is not None else config.F0_GHZ
        run_id = f"hlp_{idx}_{abs(int(r_h*100))}_{abs(int(x_h*100))}_{int(freq*100)}"
        net_content = self.build_harmonic_lp_netlist(r_h, x_h, r_f0, x_f0, run_id, f0_ghz=freq)
        net_path = os.path.join(self.work_dir, f"{run_id}.net")
        with open(net_path, "w", encoding="utf-8") as f:
            f.write(net_content)

        ensure_license()
        try:
            proc = subprocess.run(
                [self.sim_exe, f"{run_id}.net"],
                cwd=self.work_dir,
                capture_output=True,
                text=True,
                encoding="utf-8",
                errors="replace",
                env=self.env,
                timeout=40
            )
            if proc.returncode != 0:
                return LoadPullPointResult(r_load=r_h, x_load=x_h, success=False,
                                           error_msg=f"hpeesofsim 失败 (code {proc.returncode})")
        except Exception as e:
            return LoadPullPointResult(r_load=r_h, x_load=x_h, success=False, error_msg=str(e))

        ds_path = os.path.join(self.work_dir, f"{run_id}.ds")
        if not os.path.exists(ds_path):
            return LoadPullPointResult(r_load=r_h, x_load=x_h, success=False, error_msg="未找到 ds 文件")

        try:
            ds_proc = subprocess.run(
                [self.dsdump_exe, ds_path],
                cwd=self.work_dir,
                capture_output=True,
                text=True,
                encoding="utf-8",
                errors="replace",
                env=self.env,
                timeout=10
            )
            ds_out = ds_proc.stdout
        except Exception as e:
            return LoadPullPointResult(r_load=r_h, x_load=x_h, success=False, error_msg=str(e))

        res = self._parse_dsdump(ds_out, r_h, x_h)

        try:
            if os.path.exists(net_path): os.remove(net_path)
            if os.path.exists(ds_path): os.remove(ds_path)
        except Exception:
            pass

        return res

    def simulate_point(self, r_load: float, x_load: float, idx: int = 0, f0_ghz: Optional[float] = None) -> LoadPullPointResult:
        """执行单个阻抗点的大信号仿真"""
        freq = f0_ghz if f0_ghz is not None else config.F0_GHZ
        run_id = f"lp_{idx}_{abs(int(r_load*100))}_{abs(int(x_load*100))}_{int(freq*100)}"
        net_content = self.build_netlist(r_load, x_load, run_id, f0_ghz=freq)
        net_path = os.path.join(self.work_dir, f"{run_id}.net")
        with open(net_path, "w", encoding="utf-8") as f:
            f.write(net_content)

        ensure_license()
        try:
            proc = subprocess.run(
                [self.sim_exe, f"{run_id}.net"],
                cwd=self.work_dir,
                capture_output=True,
                text=True,
                encoding="utf-8",
                errors="replace",
                env=self.env,
                timeout=40
            )
            if proc.returncode != 0:
                return LoadPullPointResult(r_load=r_load, x_load=x_load, success=False,
                                           error_msg=f"hpeesofsim 失败 (code {proc.returncode})")
        except Exception as e:
            return LoadPullPointResult(r_load=r_load, x_load=x_load, success=False, error_msg=str(e))

        ds_path = os.path.join(self.work_dir, f"{run_id}.ds")
        if not os.path.exists(ds_path):
            return LoadPullPointResult(r_load=r_load, x_load=x_load, success=False, error_msg="未找到 ds 文件")

        try:
            ds_proc = subprocess.run(
                [self.dsdump_exe, ds_path],
                cwd=self.work_dir,
                capture_output=True,
                text=True,
                encoding="utf-8",
                errors="replace",
                env=self.env,
                timeout=10
            )
            ds_out = ds_proc.stdout
        except Exception as e:
            return LoadPullPointResult(r_load=r_load, x_load=x_load, success=False, error_msg=str(e))

        res = self._parse_dsdump(ds_out, r_load, x_load)
        
        # 清理临时文件以节省硬盘
        try:
            if os.path.exists(net_path): os.remove(net_path)
            if os.path.exists(ds_path): os.remove(ds_path)
        except Exception:
            pass

        return res

    def _parse_dsdump(self, ds_out: str, r_load: float, x_load: float) -> LoadPullPointResult:
        """从 dsdump 的 HB1.HB1.HB vectorset 中提取完整频域复数 V/I 并准确计算非线性指标"""
        lines = ds_out.splitlines()
        var_indices: Dict[str, int] = {}
        num_deps = 0
        in_hb_vset = False

        i = 0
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

        if not in_hb_vset or num_deps == 0:
            return LoadPullPointResult(r_load=r_load, x_load=x_load, success=False, error_msg="未在 dsdump 中找到 HB1.HB1.HB vectorset")

        required_vars = ["Vload", "Iload.i", "Vs_high", "Is_high.i", "Vs_low", "Is_low.i", "N_in_probe", "I_input.i"]
        missing = [v for v in required_vars if v not in var_indices]
        if missing:
            return LoadPullPointResult(r_load=r_load, x_load=x_load, success=False, error_msg=f"缺少变量: {missing}")

        idx_vload = var_indices["Vload"]
        idx_iload = var_indices["Iload.i"]
        idx_vs_high = var_indices["Vs_high"]
        idx_is_high = var_indices["Is_high.i"]
        idx_vs_low = var_indices["Vs_low"]
        idx_is_low = var_indices["Is_low.i"]
        idx_in_probe = var_indices["N_in_probe"]
        idx_i_input = var_indices["I_input.i"]

        pin_values: List[float] = []
        pin_spectral_data: List[Dict[int, List]] = []

        while i < len(lines):
            line = lines[i].strip()
            m_pin = re.match(r'Ivalue\s+\d+:\s+"RFpower"\s*=\s*([0-9.eE+-]+)', line)
            if m_pin:
                pin_val = float(m_pin.group(1))
                pin_values.append(pin_val)

                i += 1
                while i < len(lines) and not re.match(r'^\s*\d+:\s+[0-9.eE+-]+', lines[i]):
                    i += 1

                freq_data: Dict[int, List] = {}
                while i < len(lines):
                    freq_match = re.match(r'^\s*(\d+):\s+([0-9.eE+-]+)', lines[i].strip())
                    if not freq_match:
                        break

                    freq_idx = int(freq_match.group(1))
                    i += 1
                    if i >= len(lines):
                        break
                    mix_val = int(lines[i].strip())
                    i += 1

                    deps = [mix_val]
                    for d in range(num_deps - 1):
                        if i >= len(lines):
                            break
                        cm = re.match(r'\s*\(([^,]+),\s*([^)]+)\)', lines[i].strip())
                        if cm:
                            deps.append(complex(float(cm.group(1)), float(cm.group(2))))
                        else:
                            deps.append(complex(0, 0))
                        i += 1

                    freq_data[freq_idx] = deps
                pin_spectral_data.append(freq_data)
                continue
            i += 1

        if not pin_values:
            return LoadPullPointResult(r_load=r_load, x_load=x_load, success=False, error_msg="未解析到 Pin 扫描数据")

        FREQ_DC = 0
        FREQ_F0 = 1

        pout_list = []
        pae_list = []
        gain_list = []
        pdc_list = []

        for idx, pin_dbm in enumerate(pin_values):
            fdata = pin_spectral_data[idx]
            if FREQ_DC not in fdata or FREQ_F0 not in fdata:
                pout_list.append(-999.0)
                pae_list.append(0.0)
                gain_list.append(-999.0)
                pdc_list.append(0.0)
                continue

            dc_deps = fdata[FREQ_DC]
            f0_deps = fdata[FREQ_F0]

            vload_f0   = f0_deps[idx_vload]
            iload_f0   = f0_deps[idx_iload]
            vinput_f0  = f0_deps[idx_in_probe]
            iinput_f0  = f0_deps[idx_i_input]

            vs_high_dc = dc_deps[idx_vs_high]
            is_high_dc = dc_deps[idx_is_high]
            vs_low_dc  = dc_deps[idx_vs_low]
            is_low_dc  = dc_deps[idx_is_low]

            pdel_w = 0.5 * (vload_f0 * iload_f0.conjugate()).real
            pdc = (vs_high_dc * is_high_dc.conjugate()).real + (vs_low_dc * is_low_dc.conjugate()).real
            p_in_w = 0.5 * (vinput_f0 * iinput_f0.conjugate()).real

            pdel_dbm = 10.0 * math.log10(pdel_w) + 30.0 if pdel_w > 0 else -999.0
            pae = max(100.0 * (pdel_w - p_in_w) / pdc, 0.0) if pdc > 0 else 0.0
            gain = pdel_dbm - pin_dbm

            pout_list.append(pdel_dbm)
            pae_list.append(pae)
            gain_list.append(gain)
            pdc_list.append(pdc)

        def get_val(pin_target: float, val_list: List[float], default: float = 0.0) -> float:
            c_idx = min(range(len(pin_values)), key=lambda k: abs(pin_values[k] - pin_target))
            return val_list[c_idx] if c_idx < len(val_list) else default

        return LoadPullPointResult(
            r_load=r_load,
            x_load=x_load,
            success=True,
            pin_list=pin_values,
            pout_list=pout_list,
            pae_list=pae_list,
            gain_list=gain_list,
            pdc_list=pdc_list,
            pae_at_anchor_pae=get_val(config.PIN_ANCHOR_PAE, pae_list),
            pout_at_anchor_pae=get_val(config.PIN_ANCHOR_PAE, pout_list),
            gain_at_anchor_pae=get_val(config.PIN_ANCHOR_PAE, gain_list),
            pae_at_anchor_pout=get_val(config.PIN_ANCHOR_POUT, pae_list),
            pout_at_anchor_pout=get_val(config.PIN_ANCHOR_POUT, pout_list),
            pdc_at_anchor_pout=get_val(config.PIN_ANCHOR_POUT, pdc_list),
            max_pae=max(pae_list) if pae_list else 0.0,
            max_pout=max(pout_list) if pout_list else 0.0
        )
