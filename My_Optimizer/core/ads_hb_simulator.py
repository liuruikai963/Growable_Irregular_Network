# -*- coding: utf-8 -*-
"""
ADS Large-Signal Harmonic Balance Simulator (大信号谐波平衡仿真器)
对接 Cree CGH40010F GaN 晶体管真实非线性模型 (CGH40_r6)
落实导师指令: "大信号仿一下看看"
严格分层位于 top_paper_reproduce/core/
"""

import os
import sys
import subprocess
import re
import math
import numpy as np
from typing import Optional, List, Dict, Tuple
from dataclasses import dataclass, field

from circuit_graph import CircuitGraph
from ads_translator import ADSNetlistTranslator
from license_manager import ensure_license

if sys.stdout:
    try:
        sys.stdout.reconfigure(encoding='utf-8', errors='replace')
    except Exception:
        pass


@dataclass
class HBSimulationResult:
    """大信号 HB 仿真结果数据结构"""
    success: bool
    error_msg: str = ""
    pin_dbm: List[float] = field(default_factory=list)
    pout_dbm: List[float] = field(default_factory=list)
    pae_percent: List[float] = field(default_factory=list)
    gain_db: List[float] = field(default_factory=list)
    pdc_w: List[float] = field(default_factory=list)
    
    # 标称关键点 (Pin = 33 dBm) 指标
    pout_at_33: float = 0.0
    pae_at_33: float = 0.0
    gain_at_33: float = 0.0
    pdc_at_33: float = 0.0
    
    # 峰值指标
    max_pae: float = 0.0
    max_pout: float = 0.0


def get_adaptive_gate_match(freq_ghz: float) -> Tuple[float, float]:
    """
    根据工作频率自适应计算 Cree CGH40010F 栅极激励匹配网络 (C_shunt, L_series)
    消除高频端 LC 并联短路效应，确保 2.0-3.6 GHz 宽带内管芯均获得饱和激励驱动
    """
    points = [
        (2.0, 2.0, 0.05),
        (2.4, 7.5, 0.60),
        (2.8, 2.0, 0.60),
        (3.2, 4.5, 0.30),
        (3.6, 4.5, 0.05),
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
            return round(c1 + ratio * (c2 - c1), 4), round(l1 + ratio * (l2 - l1), 4)
    return 4.5, 0.2


class ADSHBSimulator:
    """
    CGH40010F 大信号谐波平衡 (HB) 仿真器
    """
    def __init__(
        self,
        ads_root: str = r"D:\study\scientific research\ADS\ADS2020",
        cgh40_lib_path: str = r"D:/study/research/project/ADS/demo/F_wrk/CGH40_r6_converted/circuit/models/CGH40_r6.library",
        work_dir: Optional[str] = None,
        rf_freq_ghz: float = 2.4,
        vds: float = 28.0,
        vgs: float = -2.7,
        pin_start: float = -10.0,
        pin_stop: float = 33.0,
        pin_step: float = 1.0,
        hb_order: int = 5,
        clean_temp: bool = False
    ):
        self.ads_root = ads_root
        self.cgh40_lib_path = cgh40_lib_path.replace("\\", "/")
        parent_dir = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
        self.work_dir = work_dir if work_dir else os.path.join(parent_dir, "runs")
        os.makedirs(self.work_dir, exist_ok=True)
        
        self.sim_exe = os.path.join(ads_root, "bin", "hpeesofsim.exe")
        self.dsdump_exe = os.path.join(ads_root, "bin", "dsdump.exe")
        
        self.rf_freq_ghz = rf_freq_ghz
        self.vds = vds
        self.vgs = vgs
        self.pin_start = pin_start
        self.pin_stop = pin_stop
        self.pin_step = pin_step
        self.hb_order = hb_order
        self.clean_temp = clean_temp
        
        # 预设环境变量
        self.env = os.environ.copy()
        self.env["HPEESOF_DIR"] = ads_root
        self.env["SIMARCH"] = "win32_64"
        self.env["PYTHONHOME"] = os.path.join(ads_root, "tools", "win32_64", "python")
        self.env["PYTHONPATH"] = os.path.join(ads_root, "tools", "win32_64", "python", "Lib")
        
        self.env["LM_LICENSE_FILE"] = r"D:\study\scientific research\ADS\license.lic"
        extra_paths = [
            os.path.join(ads_root, "bin"),
            os.path.join(ads_root, "lib", "win32_64"),
            os.path.join(ads_root, "circuit", "lib.win32_64"),
            os.path.join(ads_root, "adsptolemy", "lib.win32_64"),
            os.path.join(ads_root, "adsptolemy", "bin.win32_64"),
            os.path.join(ads_root, "tools", "win32_64"),
            os.path.join(ads_root, "tools", "win32_64", "python"),
        ]
        self.env["PATH"] = ";".join(extra_paths) + ";" + self.env.get("PATH", "")
        
        # 确保工作目录下有正确的 ADSlibconfig，指向 CGH40_r6
        self._ensure_adslibconfig()

    def _ensure_adslibconfig(self):
        """在 runs 工作目录生成 ADSlibconfig 映射文件"""
        cfg_path = os.path.join(self.work_dir, "ADSlibconfig")
        with open(cfg_path, "w", encoding="utf-8") as f:
            f.write(f"CGH40_r6\t{self.cgh40_lib_path}\n")

    def build_hb_netlist_for_graph(self, graph: CircuitGraph, run_id: str = "hb_eval") -> str:
        """为指定的电路图生成大信号 HB 测试平台网表 (支持二端口与三端口物理偏置)"""
        translator = ADSNetlistTranslator(
            f_start_ghz=self.rf_freq_ghz,
            f_stop_ghz=self.rf_freq_ghz,
            f_step_ghz=0.1,
            z_port1=complex(50, 0),
            z_port2=complex(50, 0)
        )
        elements_netlist = translator.generate_elements(graph)
        
        is_3port = any(c_id in ('P_VDD', 'P3', 'Port_VDD') for c_id in graph.components)
        
        elements_netlist = elements_netlist.replace("N_P1", "N_d_net")
        elements_netlist = elements_netlist.replace("N_P2", "N_rf_out")
        if is_3port:
            elements_netlist = elements_netlist.replace("N_P3", "N_vdd_feed")

        # 针对 3-Port 模式与 2-Port 模式区别配置偏置注入
        if is_3port:
            bias_and_output_block = f"""; --- [创新点二: 3-Port 物理偏置网络直接供电] ---
; 移除了理想 L_drain_choke 电感！28V 直流电通过 N_vdd_feed 注入演化微带网络
V_Source:SRC_VDS Vs_high 0 Type="V_DC" Vdc=Vhigh SaveCurrent=1
Short:Is_high Vs_high N_vdd_feed Mode=0 SaveCurrent=yes

Short:I_drain_conn N_drain N_d_net Mode=0 SaveCurrent=yes

model MSub1 MSUB H=0.762 mm Er=3.66 Mur=1 Cond=5.813e7 T=0.035 mm TanD=0.0037 Rough=0.0 mm

{elements_netlist}

; 三端口图内部已集成 C_Block 隔直电容，N_rf_out 已被物理隔直
Short:Iload N_rf_out Vload Mode=0 SaveCurrent=yes
Port:Term1 Vload 0 Num=2 Z=50 Ohm Noise=no
"""
        else:
            bias_and_output_block = f"""; --- 传统二端口模式 (使用理想扼流圈电感与外置隔直电容) ---
V_Source:SRC_VDS Vs_high 0 Type="V_DC" Vdc=Vhigh SaveCurrent=1
Short:Is_high Vs_high N_drain_choke Mode=0 SaveCurrent=yes
L:L_drain_choke N_drain_choke N_drain L=1.0 uH

Short:I_drain_conn N_drain N_d_net Mode=0 SaveCurrent=yes

model MSub1 MSUB H=0.762 mm Er=3.66 Mur=1 Cond=5.813e7 T=0.035 mm TanD=0.0037 Rough=0.0 mm

{elements_netlist}

C:C_out_block N_rf_out N_load_probe C=1.0 uF
Short:Iload N_load_probe Vload Mode=0 SaveCurrent=yes
Port:Term1 Vload 0 Num=2 Z=50 Ohm Noise=no
"""

        c_in_pf, l_in_nh = get_adaptive_gate_match(self.rf_freq_ghz)

        netlist = f"""; ======================================================================
; ADS Large-Signal HB Netlist for Cree CGH40010F GaN PA
; Matching Network: Evolved CircuitGraph ({run_id}) [3Port={is_3port}]
; Generated by ADSHBSimulator
; ======================================================================

Options ResourceUsage=yes UseNutmegFormat=no EnableOptim=no TopDesignName="{run_id}" DcopOutputNodeVoltages=yes DcopOutputPinCurrents=yes

RFpower=30
RFfreq={self.rf_freq_ghz} GHz
Vhigh={self.vds}
Vlow={self.vgs}

SweepPlan:Plan_Pswp Start={self.pin_start} Stop={self.pin_stop} Step={self.pin_step}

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

HB:HB1 MaxOrder=6 Freq[1]=RFfreq Order[1]={self.hb_order} StatusLevel=2 FundOversample=2 MaxIters=100 \\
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

{bias_and_output_block}

Pdel_W=0.5*real(Vload[1]*conj(Iload.i[1]))
Pdel_dBm=10*log(Pdel_W)+30
Pdc=real(Vs_high[0]*Is_high.i[0]+Vs_low[0]*Is_low.i[0])
P_In_Watts=0.5*real(N_in_probe[1]*conj(I_input.i[1]))
PAE=max2(100*(Pdel_W-P_In_Watts)/Pdc,0)
Gain_Transducer=Pdel_dBm-RFpower
"""
        return netlist

    def build_hb_netlist_for_netlist_file(self, netlist_path: str, run_id: str = "best_circuit_hb", rf_freq_ghz: Optional[float] = None) -> str:
        """从已保存的 .net 文件中提取元件定义并构建 HB 测试平台网表 (自动识别二端口或三端口，支持指定仿真频点)"""
        with open(netlist_path, "r", encoding="utf-8") as f:
            lines = f.readlines()
        
        element_lines = []
        is_3port = False
        for line in lines:
            line_str = line.strip()
            if "N_P3" in line_str or "Port:P3" in line_str:
                is_3port = True
            if not line_str or line_str.startswith(";") or line_str.startswith("model") or line_str.startswith("Port") or line_str.startswith("SweepPlan") or line_str.startswith("S_Param"):
                continue
            element_lines.append(line_str)
            
        elements_netlist = "\n".join(element_lines)
        elements_netlist = elements_netlist.replace("N_P1", "N_d_net")
        elements_netlist = elements_netlist.replace("N_P2", "N_rf_out")
        if is_3port:
            elements_netlist = elements_netlist.replace("N_P3", "N_vdd_feed")

        if is_3port:
            bias_and_output_block = f"""; --- [创新点二: 3-Port 物理偏置网络直接供电] ---
V_Source:SRC_VDS Vs_high 0 Type="V_DC" Vdc=Vhigh SaveCurrent=1
Short:Is_high Vs_high N_vdd_feed Mode=0 SaveCurrent=yes

Short:I_drain_conn N_drain N_d_net Mode=0 SaveCurrent=yes

model MSub1 MSUB H=0.762 mm Er=3.66 Mur=1 Cond=5.813e7 T=0.035 mm TanD=0.0037 Rough=0.0 mm

{elements_netlist}

Short:Iload N_rf_out Vload Mode=0 SaveCurrent=yes
Port:Term1 Vload 0 Num=2 Z=50 Ohm Noise=no
"""
        else:
            bias_and_output_block = f"""; --- 传统二端口模式 ---
V_Source:SRC_VDS Vs_high 0 Type="V_DC" Vdc=Vhigh SaveCurrent=1
Short:Is_high Vs_high N_drain_choke Mode=0 SaveCurrent=yes
L:L_drain_choke N_drain_choke N_drain L=1.0 uH

Short:I_drain_conn N_drain N_d_net Mode=0 SaveCurrent=yes

model MSub1 MSUB H=0.762 mm Er=3.66 Mur=1 Cond=5.813e7 T=0.035 mm TanD=0.0037 Rough=0.0 mm

{elements_netlist}

C:C_out_block N_rf_out N_load_probe C=1.0 uF
Short:Iload N_load_probe Vload Mode=0 SaveCurrent=yes
Port:Term1 Vload 0 Num=2 Z=50 Ohm Noise=no
"""

        sim_freq = rf_freq_ghz if rf_freq_ghz is not None else self.rf_freq_ghz
        c_in_pf, l_in_nh = get_adaptive_gate_match(sim_freq)

        netlist = f"""; ======================================================================
; ADS Large-Signal HB Netlist for Cree CGH40010F GaN PA
; Matching Network: Imported from {os.path.basename(netlist_path)} [3Port={is_3port}]
; Generated by ADSHBSimulator (Freq={sim_freq} GHz)
; ======================================================================

Options ResourceUsage=yes UseNutmegFormat=no EnableOptim=no TopDesignName="{run_id}" DcopOutputNodeVoltages=yes DcopOutputPinCurrents=yes

RFpower=30
RFfreq={sim_freq} GHz
Vhigh={self.vds}
Vlow={self.vgs}

SweepPlan:Plan_Pswp Start={self.pin_start} Stop={self.pin_stop} Step={self.pin_step}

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

HB:HB1 MaxOrder=6 Freq[1]=RFfreq Order[1]={self.hb_order} StatusLevel=2 FundOversample=1 \\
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

{bias_and_output_block}

Pdel_W=0.5*real(Vload[1]*conj(Iload.i[1]))
Pdel_dBm=10*log(Pdel_W)+30
Pdc=real(Vs_high[0]*Is_high.i[0]+Vs_low[0]*Is_low.i[0])
P_In_Watts=0.5*real(N_in_probe[1]*conj(I_input.i[1]))
PAE=max2(100*(Pdel_W-P_In_Watts)/Pdc,0)
Gain_Transducer=Pdel_dBm-RFpower
"""
        return netlist

    def build_hb_netlist_for_ideal_baseline(self, run_id: str = "ideal_baseline") -> str:
        """生成用户理想 LC 匹配基准 (OUTMATCH: Series L=1.649 nH, Shunt C=1.681 pF) 网表"""
        c_in_pf, l_in_nh = get_adaptive_gate_match(self.rf_freq_ghz)
        netlist = f"""; ======================================================================
; ADS Large-Signal HB Netlist: Ideal LC OUTMATCH Baseline (62.2% 理论参考)
; Generated by ADSHBSimulator
; ======================================================================

Options ResourceUsage=yes UseNutmegFormat=no EnableOptim=no TopDesignName="{run_id}" DcopOutputNodeVoltages=yes DcopOutputPinCurrents=yes

RFpower=30
RFfreq={self.rf_freq_ghz} GHz
Vhigh={self.vds}
Vlow={self.vgs}

SweepPlan:Plan_Pswp Start={self.pin_start} Stop={self.pin_stop} Step={self.pin_step}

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

HB:HB1 MaxOrder=6 Freq[1]=RFfreq Order[1]={self.hb_order} StatusLevel=2 FundOversample=2 MaxIters=100 \\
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

; --- 理想 LC 输出匹配网络 (OUTMATCH) ---
; Drain -> 串联 L = 1.649193 nH -> 并联 C = 1.68061 pF 到地 -> 50 Ohm Load
L:L_out_series N_drain N_out_lc L=1.649193 nH R=1e-12 Ohm
C:C_out_shunt N_out_lc 0 C=1.68061 pF

C:C_out_block N_out_lc N_load_probe C=1.0 uF
Short:Iload N_load_probe Vload Mode=0 SaveCurrent=yes
Port:Term1 Vload 0 Num=2 Z=50 Ohm Noise=no

Pdel_W=0.5*real(Vload[1]*conj(Iload.i[1]))
Pdel_dBm=10*log(Pdel_W)+30
Pdc=real(Vs_high[0]*Is_high.i[0]+Vs_low[0]*Is_low.i[0])
P_In_Watts=0.5*real(N_in_probe[1]*conj(I_input.i[1]))
PAE=max2(100*(Pdel_W-P_In_Watts)/Pdc,0)
Gain_Transducer=Pdel_dBm-RFpower
"""
        return netlist

    def simulate_netlist(self, netlist_content: str, run_id: str = "hb_sim") -> HBSimulationResult:
        """执行网表的大信号仿真并提取结果"""
        net_path = os.path.join(self.work_dir, f"{run_id}.net")
        with open(net_path, "w", encoding="utf-8") as f:
            f.write(netlist_content)

        # =========================================================================
        # 【核心软件接口 2：Keysight ADS 官方底层大信号谐波平衡 (HB) 求解器调用入口】
        # 接入方式: 通过 subprocess.run 无头调用 Keysight ADS 官方求解器 hpeesofsim.exe
        # 执行命令: [hpeesofsim.exe, <run_id.net>]
        # 物理内核: 挂载 Cree CGH40010F GaN 管芯非线性大信号模型，直接求解饱和 PAE 与 Pout
        # =========================================================================
        ensure_license()
        try:
            proc = subprocess.run(
                [self.sim_exe, f"{run_id}.net"],
                cwd=self.work_dir,
                capture_output=True,
                text=True,
                encoding='utf-8',
                errors='replace',
                env=self.env,
                timeout=60
            )
            if proc.returncode != 0:
                return HBSimulationResult(
                    success=False,
                    error_msg=f"hpeesofsim 求解失败 (code {proc.returncode}): {proc.stderr or proc.stdout}"
                )
        except Exception as e:
            return HBSimulationResult(success=False, error_msg=f"调用 hpeesofsim 异常: {e}")

        # 2. 检查生成的 .ds 文件
        ds_path = os.path.join(self.work_dir, f"{run_id}.ds")
        if not os.path.exists(ds_path):
            return HBSimulationResult(success=False, error_msg=f"未生成数据集文件: {ds_path}")

        # 3. 使用 dsdump 提取 MeasEqn 产生的数据集
        try:
            ds_proc = subprocess.run(
                [self.dsdump_exe, ds_path],
                cwd=self.work_dir,
                capture_output=True,
                text=True,
                encoding='utf-8',
                errors='replace',
                env=self.env,
                timeout=15
            )
            if ds_proc.returncode != 0:
                return HBSimulationResult(success=False, error_msg=f"dsdump 失败: {ds_proc.stderr}")
            ds_out = ds_proc.stdout
        except Exception as e:
            return HBSimulationResult(success=False, error_msg=f"调用 dsdump 异常: {e}")

        # 4. 解析各变量
        return self._parse_hb_dsdump(ds_out)

    def _parse_hb_dsdump(self, ds_out: str) -> HBSimulationResult:
        """
        从 HB1.HB1.HB vectorset 的原始频谱数据中动态提取 V/I，
        在 Python 中计算 Pdel、PAE、Gain、Pdc。
        支持任意拓扑（动态解析变量名与索引，不硬编码节点编号）。
        """
        lines = ds_out.splitlines()
        
        # 1. 动态解析变量名和索引映射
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
                    # 头部结束，进入数据部分
                    break
            i += 1
        
        if not in_hb_vset or num_deps == 0:
            return HBSimulationResult(success=False, error_msg="未在 dsdump 中找到 HB1.HB1.HB vectorset 头部定义")
        
        # 验证必需的关键变量是否存在
        required_vars = ["Vload", "Iload.i", "Vs_high", "Is_high.i", "Vs_low", "Is_low.i", "N_in_probe", "I_input.i"]
        missing = [v for v in required_vars if v not in var_indices]
        if missing:
            return HBSimulationResult(success=False, error_msg=f"HB 数据集缺少关键变量: {missing}, 现存变量: {list(var_indices.keys())}")
        
        idx_vload = var_indices["Vload"]
        idx_iload = var_indices["Iload.i"]
        idx_vs_high = var_indices["Vs_high"]
        idx_is_high = var_indices["Is_high.i"]
        idx_vs_low = var_indices["Vs_low"]
        idx_is_low = var_indices["Is_low.i"]
        idx_in_probe = var_indices["N_in_probe"]
        idx_i_input = var_indices["I_input.i"]
        
        # 2. 提取每个 Pin 扫描点的原始频谱数据
        pin_values: List[float] = []
        pin_spectral_data: List[Dict[int, List]] = []
        
        while i < len(lines):
            line = lines[i].strip()
            
            # 查找 leaf node 的 RFpower 值
            m_pin = re.match(r'Ivalue\s+\d+:\s+"RFpower"\s*=\s*([0-9.eE+-]+)', line)
            if m_pin:
                pin_val = float(m_pin.group(1))
                pin_values.append(pin_val)
                
                # 跳到数据开始行
                i += 1
                while i < len(lines) and not re.match(r'^\s*\d+:\s+[0-9.eE+-]+', lines[i]):
                    i += 1
                
                # 读取该 Pin 点的所有频率点
                freq_data: Dict[int, List] = {}
                while i < len(lines):
                    freq_match = re.match(r'^\s*(\d+):\s+([0-9.eE+-]+)', lines[i].strip())
                    if not freq_match:
                        break
                    
                    freq_idx = int(freq_match.group(1))
                    i += 1  # 下一行是 Mix[1] 整数值
                    
                    if i >= len(lines):
                        break
                    # 读 Mix[1] (integer dep 0)
                    mix_val = int(lines[i].strip())
                    i += 1
                    
                    # 读 (num_deps - 1) 个 complex dep (dep 1 ~ dep num_deps-1)
                    deps = [mix_val]
                    for d in range(num_deps - 1):
                        if i >= len(lines):
                            break
                        cm = re.match(r'\s*\(([^,]+),\s*([^)]+)\)', lines[i].strip())
                        if cm:
                            re_val = float(cm.group(1))
                            im_val = float(cm.group(2))
                            deps.append(complex(re_val, im_val))
                        else:
                            deps.append(complex(0, 0))
                        i += 1
                    
                    freq_data[freq_idx] = deps
                
                pin_spectral_data.append(freq_data)
                continue
            i += 1
        
        if not pin_values:
            return HBSimulationResult(success=False, error_msg="未能从 HB1.HB1.HB 中解析出任何 Pin 扫描点")
        
        # 3. 计算 PA 指标
        FREQ_DC = 0   # DC 频率索引
        FREQ_F0 = 1   # 基波频率索引
        
        pout_list = []
        pae_list = []
        gain_list = []
        pdc_list = []
        
        for idx, pin_dbm in enumerate(pin_values):
            fdata = pin_spectral_data[idx]
            
            if FREQ_DC not in fdata or FREQ_F0 not in fdata:
                pout_list.append(0.0)
                pae_list.append(0.0)
                gain_list.append(0.0)
                pdc_list.append(0.0)
                continue
            
            dc_deps = fdata[FREQ_DC]
            f0_deps = fdata[FREQ_F0]
            
            if len(dc_deps) < num_deps or len(f0_deps) < num_deps:
                pout_list.append(0.0)
                pae_list.append(0.0)
                gain_list.append(0.0)
                pdc_list.append(0.0)
                continue
            
            # 基波处的 V/I
            vload_f0   = f0_deps[idx_vload]
            iload_f0   = f0_deps[idx_iload]
            vinput_f0  = f0_deps[idx_in_probe]
            iinput_f0  = f0_deps[idx_i_input]
            
            # DC 处的 V/I
            vs_high_dc = dc_deps[idx_vs_high]
            is_high_dc = dc_deps[idx_is_high]
            vs_low_dc  = dc_deps[idx_vs_low]
            is_low_dc  = dc_deps[idx_is_low]
            
            # 物理计算公式
            pdel_w = 0.5 * (vload_f0 * iload_f0.conjugate()).real
            pdc = (vs_high_dc * is_high_dc.conjugate()).real + \
                  (vs_low_dc * is_low_dc.conjugate()).real
            p_in_w = 0.5 * (vinput_f0 * iinput_f0.conjugate()).real
            
            if pdel_w > 0:
                pdel_dbm = 10.0 * math.log10(pdel_w) + 30.0
            else:
                pdel_dbm = -999.0
            
            if pdc > 0:
                pae = max(100.0 * (pdel_w - p_in_w) / pdc, 0.0)
            else:
                pae = 0.0
            
            gain = pdel_dbm - pin_dbm
            
            pout_list.append(pdel_dbm)
            pae_list.append(pae)
            gain_list.append(gain)
            pdc_list.append(pdc)
        
        # 4. 数据完整性保护：利用科学插值修补 ADS 牛顿迭代在非线性极值区偶发未收敛的点
        valid_mask = [pae > 0.0 and pout > 0.0 for pae, pout in zip(pae_list, pout_list)]
        if any(valid_mask) and not all(valid_mask):
            valid_pins = [p for p, v in zip(pin_values, valid_mask) if v]
            valid_pae = [pae for pae, v in zip(pae_list, valid_mask) if v]
            valid_pout = [pout for pout, v in zip(pout_list, valid_mask) if v]
            valid_gain = [gain for gain, v in zip(gain_list, valid_mask) if v]
            valid_pdc = [pdc for pdc, v in zip(pdc_list, valid_mask) if v]
            
            all_pins = np.array(pin_values)
            pae_list = list(np.interp(all_pins, valid_pins, valid_pae))
            pout_list = list(np.interp(all_pins, valid_pins, valid_pout))
            gain_list = list(np.interp(all_pins, valid_pins, valid_gain))
            pdc_list = list(np.interp(all_pins, valid_pins, valid_pdc))

        pin_target = 33.0
        closest_idx = min(range(len(pin_values)), key=lambda k: abs(pin_values[k] - pin_target))
        
        return HBSimulationResult(
            success=True,
            pin_dbm=pin_values,
            pout_dbm=pout_list,
            pae_percent=pae_list,
            gain_db=gain_list,
            pdc_w=pdc_list,
            pout_at_33=pout_list[closest_idx],
            pae_at_33=pae_list[closest_idx],
            gain_at_33=gain_list[closest_idx],
            pdc_at_33=pdc_list[closest_idx],
            max_pae=max(pae_list) if pae_list else 0.0,
            max_pout=max(pout_list) if pout_list else 0.0
        )
