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
import time
import shutil
import numpy as np
import config
from typing import Optional, List, Dict, Tuple, Sequence
from dataclasses import dataclass, field

from circuit_graph import CircuitGraph
from ads_translator import ADSNetlistTranslator
from license_manager import ensure_license, ads_environment, check_solver_license, ADSLicenseError
from ideal_tuner import source_drive_netlist

if sys.stdout:
    try:
        sys.stdout.reconfigure(encoding='utf-8', errors='replace')
    except Exception:
        pass

# Raw spectrum count used for waveform reconstruction: DC plus configured harmonics.
HB_MAX_ORDER = config.HB_ORDER + 1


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
    pin_accepted_w: List[float] = field(default_factory=list)
    pae_accepted_percent: List[float] = field(default_factory=list)
    
    # 旧字段名保留供调用端兼容，实际锚点由配置/原始数据集的 Pin 指定。
    pout_at_33: float = 0.0
    pae_at_33: float = 0.0
    gain_at_33: float = 0.0
    pdc_at_33: float = 0.0
    selected_pin: float = field(default_factory=lambda: float(config.PIN_DBM))
    
    # 峰值指标
    max_pae: float = 0.0
    max_pout: float = 0.0

    # 版本十一 #9 谐波终端维度: 漏极 2f₀/3f₀ 谐波阻抗 (Ohm)，从 HB 频谱直接提取，
    # 无需额外扫描 (方案 B)。用于驱动网络向 Class-F 谐波短路/开路终端演化。
    # 若数据集缺漏极电压谐波，置 None 表示该个体该项不可得，CV 按缺省宽容处理。
    z_drain_h2_ohm: Optional[float] = None     # 漏极在 2f₀ 的复阻抗模 (Ω)
    z_drain_h3_ohm: Optional[float] = None     # 漏极在 3f₀ 的复阻抗模 (Ω)

    # 版本十七 #52 修复: 漏极基波负载线真值。原主干达标判据用 |S11| 反演作代理 (S11=-20dB 时
    # 恒返回 0.09 < 0.20), 任何"透明直通线"都能骗过达标, 导致主干 1 节即判成熟。
    # 此处直接从 HB 频谱取 Z_drain(f0) = V_drain(f0)/I_drain(f0), 与 Ropt(f) 逐点比较才见真负载线。
    z_drain_f0_ohm: Optional[complex] = None   # 漏极基波复阻抗 (Ω)

    # 版本十八 #67: 漏极 V/I 时域波形归一化重叠面积 (波形整形的直接物理量, 替代 Ropt 代理)。
    # 由 HB 频谱各次谐波相量重建 v_d(t)/i_d(t) 后数值积分得到, 见 reconstruct_waveform_overlap()。
    waveform_overlap: Optional[float] = None


def reconstruct_waveform_overlap(
    v_phasors: List[complex],
    i_phasors: List[complex],
    n_samples: int = 512
) -> Optional[float]:
    """由漏极电压/电流谐波相量重建时域波形, 返回归一化重叠面积 (版本十八 #67)。

        overlap = mean_t(|v_d(t)·i_d(t)|) / (max|v_d| · max|i_d|)

    物理意义: 瞬时乘积 v_d(t)·i_d(t) 即管芯瞬时耗散功率密度。重叠面积越大 => v 与 i 越"同相" =>
    直流耗散占比越高 => 效率越低。理想 Class-A 同相重叠大, Class-B/Class-F/连续模式趋于反相重叠小,
    故该量对"波形整形是否真的发生"给出连续梯度, 比单点谐波阻抗阈值更能反映支节/偏置的真实价值。

    ADS HB 的 V[k]/I[k] 为峰值相量 (与 0.5·Re(V·I*) 功率公式一致), 故
        v(t) = Re(V[0]) + Σ_{k>=1} Re(V[k]·e^{jkωt}),   i(t) 同理。
    某频点谐波相量缺失时返回 None (调用方按缺省宽容处理, 不判违约)。
    """
    if not v_phasors or not i_phasors:
        return None
    kmax = min(len(v_phasors), len(i_phasors))
    if kmax < 2:
        return None
    t = np.linspace(0.0, 2.0 * math.pi, n_samples, endpoint=False)
    v = np.full_like(t, float(np.real(v_phasors[0])))
    i = np.full_like(t, float(np.real(i_phasors[0])))
    for k in range(1, kmax):
        e = np.exp(1j * k * t)
        v += np.real(v_phasors[k] * e)
        i += np.real(i_phasors[k] * e)
    vmax = float(np.max(np.abs(v)))
    imax = float(np.max(np.abs(i)))
    if vmax < 1e-9 or imax < 1e-9:
        return None
    return float(np.mean(np.abs(v * i)) / (vmax * imax))


class ADSHBSimulator:
    """
    CGH40010F 大信号谐波平衡 (HB) 仿真器
    """
    def __init__(
        self,
        ads_root: str = r"D:\study\scientific research\ADS\ADS2020",
        cgh40_lib_path: str = r"D:/study/research/project/ADS/demo/F_wrk/CGH40_r6_converted/circuit/models/CGH40_r6.library",
        work_dir: Optional[str] = None,
        rf_freq_ghz: Optional[float] = None,
        vds: float = config.VDS_VOLTAGE,
        vgs: float = config.VGS_VOLTAGE,
        pin_start: Optional[float] = None,
        pin_stop: Optional[float] = None,
        pin_step: Optional[float] = None,
        hb_order: int = config.HB_ORDER,
        clean_temp: bool = True,
        retry_license: bool = True
    ):
        self.ads_root = ads_root
        self.cgh40_lib_path = cgh40_lib_path.replace("\\", "/")
        parent_dir = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
        self.work_dir = work_dir or os.environ.get('MY_OPT_ADS_WORK_DIR') or os.path.join(parent_dir, "runs")
        os.makedirs(self.work_dir, exist_ok=True)
        
        self.sim_exe = os.path.join(ads_root, "bin", "hpeesofsim.exe")
        self.dsdump_exe = os.path.join(ads_root, "bin", "dsdump.exe")
        
        try:
            import config
            cfg_p_start = getattr(config, 'PIN_START', getattr(config, 'PIN_DBM', 30.0))
            cfg_p_stop = getattr(config, 'PIN_STOP', getattr(config, 'PIN_DBM', 30.0))
            cfg_p_step = getattr(config, 'PIN_STEP', 1.0)
        except Exception:
            cfg_p_start = 30.0
            cfg_p_stop = 30.0
            cfg_p_step = 1.0

        if rf_freq_ghz is None:
            try:
                import config
                tb = getattr(config, 'TARGET_BAND', (3.2, 4.3))
                self.rf_freq_ghz = round(math.sqrt(float(tb[0]) * float(tb[1])), 4)
            except Exception:
                self.rf_freq_ghz = 3.71
        else:
            self.rf_freq_ghz = rf_freq_ghz
        self.vds = vds
        self.vgs = vgs
        self.pin_start = pin_start if pin_start is not None else cfg_p_start
        self.pin_stop = pin_stop if pin_stop is not None else cfg_p_stop
        self.pin_step = pin_step if pin_step is not None else cfg_p_step
        self.hb_order = hb_order
        self.clean_temp = clean_temp
        self.retry_license = retry_license
        
        self.env = ads_environment()

        
        # 确保工作目录下有正确的 ADSlibconfig，指向 CGH40_r6
        self._ensure_adslibconfig()

    def _ensure_adslibconfig(self):
        """在 runs 工作目录生成 ADSlibconfig 映射文件"""
        cfg_path = os.path.join(self.work_dir, "ADSlibconfig")
        with open(cfg_path, "w", encoding="utf-8") as f:
            f.write(f"CGH40_r6\t{self.cgh40_lib_path}\n")

    def _cleanup_temp_files(self, run_id: str, results=()):
        """仅清理合格临时结果；失败/性能缺口原件保留用于复核。"""
        for result in results:
            if (not result.success or not result.pae_percent or not result.pout_dbm
                    or not all(math.isfinite(x) for x in result.pae_percent+result.pout_dbm)
                    or min(result.pae_percent)<config.HB_PAE_MIN_PERCENT
                    or min(result.pout_dbm)<config.POUT_MIN_FLOOR):
                return
        if not self.clean_temp:
            return
        protect_keywords = ("winner", "best", "optimal", "champion", "final", "hold")
        if any(k in run_id.lower() for k in protect_keywords):
            return

        net_path = os.path.join(self.work_dir, f"{run_id}.net")
        ds_path = os.path.join(self.work_dir, f"{run_id}.ds")
        log_path = os.path.join(self.work_dir, f"{run_id}.log")
        data_dir = os.path.join(self.work_dir, f"{run_id}_data")

        for f_path in (net_path, ds_path, log_path,
                       os.path.join(self.work_dir,run_id+".stdout.txt"),
                       os.path.join(self.work_dir,run_id+".stderr.txt")):
            if os.path.exists(f_path):
                try:
                    os.remove(f_path)
                except Exception:
                    pass
        if os.path.isdir(data_dir):
            try:
                shutil.rmtree(data_dir, ignore_errors=True)
            except Exception:
                pass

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

model MSub1 MSUB H={config.SUB_H_MM} mm Er={config.SUB_ER} Mur=1 Cond={config.COPPER_COND} T={config.COPPER_T_MM} mm TanD={config.SUB_TAND} Rough=0.0 mm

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

model MSub1 MSUB H={config.SUB_H_MM} mm Er={config.SUB_ER} Mur=1 Cond={config.COPPER_COND} T={config.COPPER_T_MM} mm TanD={config.SUB_TAND} Rough=0.0 mm

{elements_netlist}

Short:Output_Link N_rf_out N_load_probe Mode=0
Short:Iload N_load_probe Vload Mode=0 SaveCurrent=yes
Port:Term1 Vload 0 Num=2 Z=50 Ohm Noise=no
"""

        source_drive = source_drive_netlist(self.rf_freq_ghz)

        netlist = f"""; ======================================================================
; ADS Large-Signal HB Netlist for Cree CGH40010F GaN PA
; Matching Network: Evolved CircuitGraph ({run_id}) [3Port={is_3port}]
; Generated by ADSHBSimulator
; ======================================================================

Options ResourceUsage=yes UseNutmegFormat=no EnableOptim=no TopDesignName="{run_id}" DcopOutputNodeVoltages=yes DcopOutputPinCurrents=yes

RFpower={self.pin_start}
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

HB:HB1 MaxOrder={self.hb_order+1} Freq[1]=RFfreq Order[1]={self.hb_order} StatusLevel=2 FundOversample={config.HB_FUND_OVERSAMPLE} MaxIters=100 \\
Restart=no UseAllSS_Freqs=yes SweepVar="RFpower" SweepPlan="Plan_Pswp" OutputPlan="HB1_Output"

#uselib "CGH40_r6" , "CGH40010F_r6_CGH40_r6"
"CGH40010F_r6_CGH40_r6":X1 N_gate N_drain 0 0 tcase=25 crth=5.0

{source_drive}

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

model MSub1 MSUB H={config.SUB_H_MM} mm Er={config.SUB_ER} Mur=1 Cond={config.COPPER_COND} T={config.COPPER_T_MM} mm TanD={config.SUB_TAND} Rough=0.0 mm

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

model MSub1 MSUB H={config.SUB_H_MM} mm Er={config.SUB_ER} Mur=1 Cond={config.COPPER_COND} T={config.COPPER_T_MM} mm TanD={config.SUB_TAND} Rough=0.0 mm

{elements_netlist}

Short:Output_Link N_rf_out N_load_probe Mode=0
Short:Iload N_load_probe Vload Mode=0 SaveCurrent=yes
Port:Term1 Vload 0 Num=2 Z=50 Ohm Noise=no
"""

        sim_freq = rf_freq_ghz if rf_freq_ghz is not None else self.rf_freq_ghz
        source_drive = source_drive_netlist(sim_freq)

        netlist = f"""; ======================================================================
; ADS Large-Signal HB Netlist for Cree CGH40010F GaN PA
; Matching Network: Imported from {os.path.basename(netlist_path)} [3Port={is_3port}]
; Generated by ADSHBSimulator (Freq={sim_freq} GHz)
; ======================================================================

Options ResourceUsage=yes UseNutmegFormat=no EnableOptim=no TopDesignName="{run_id}" DcopOutputNodeVoltages=yes DcopOutputPinCurrents=yes

RFpower={self.pin_start}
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

HB:HB1 MaxOrder={self.hb_order+1} Freq[1]=RFfreq Order[1]={self.hb_order} StatusLevel=2 FundOversample={config.HB_FUND_OVERSAMPLE} \\
Restart=no UseAllSS_Freqs=yes SweepVar="RFpower" SweepPlan="Plan_Pswp" OutputPlan="HB1_Output"

#uselib "CGH40_r6" , "CGH40010F_r6_CGH40_r6"
"CGH40010F_r6_CGH40_r6":X1 N_gate N_drain 0 0 tcase=25 crth=5.0

{source_drive}

{bias_and_output_block}

Pdel_W=0.5*real(Vload[1]*conj(Iload.i[1]))
Pdel_dBm=10*log(Pdel_W)+30
Pdc=real(Vs_high[0]*Is_high.i[0]+Vs_low[0]*Is_low.i[0])
P_In_Watts=0.5*real(N_in_probe[1]*conj(I_input.i[1]))
PAE=max2(100*(Pdel_W-P_In_Watts)/Pdc,0)
Gain_Transducer=Pdel_dBm-RFpower
"""
        return netlist

    # =========================================================================
    # 版本十一 #8-B 阶段三: 双网合体真实大信号 HB 网表生成器
    # =========================================================================
    # 用途: 把"阶段二真实输入二端口微带网络"与"阶段一真实输出三端口网络"
    #       经由 CGH40010F 管芯链路拼接到同一大信号 HB 测试平台, 得到"真实输入 +
    #       真实输出同时在场"的最终联合 PAE/Pout (消除理想 LC 输入的 PAE 虚高)。
    #
    # 物理拓扑 (与传统人工"先输出后输入、最后合体"一致):
    #   PORT1(源50Ω) → [隔直C] → 真实输入网络 P1(源侧) → …微带… → P2(栅侧) → 管芯栅极 N_gate
    #                                                              └─ 输入偏置 TL_bias 远端 → VGS+旁路地
    #   管芯 CGH40010F N_gate → N_drain
    #   管芯漏极 → 真实输出三端口 P1 ╴ C_Bypass → 负载;  P3(VDD) → 28V 供电
    #
    # 与单输出网测试台的区别: 输入侧使用真实微带网络替换临时理想调谐器，保留自带 λ/4
    # 栅偏置谐波终端支路, VGS 直流经该偏置线远端注入。
    # =========================================================================
    @staticmethod
    def _read_elements(path: str) -> List[str]:
        lines = []
        with open(path, "r", encoding="utf-8", errors="replace") as f:
            for raw in f:
                s = raw.strip()
                if (not s or s.startswith(";") or s.startswith("model")
                        or s.startswith("Port") or s.startswith("SweepPlan")
                        or s.startswith("S_Param")):
                    continue
                lines.append(s)
        return lines

    @staticmethod
    def _transform_network_elements(elements: List[str], role: str) -> List[str]:
        """
        按角色 ('in' 或 'out') 转换网络元件定义:
        1. 元件实例名添加统一角色前缀 (IN_ 或 OUT_), 避免同名元件冲突;
        2. 外部端口严格映射至管芯与激励/负载节点:
           - in : N_P1 -> N_in_mat, N_P2 -> N_gate, TL_bias 的 0 -> N_gbias_far
           - out: N_P1 -> N_drain, N_P2 -> N_rf_out, N_P3 -> N_vdd_feed
        3. 【彻底防短路铁律】内部中间节点(如 net_N_step_X, net_N_open_X, net_N_main_rf 等)
           必须统一加上角色命名空间前缀 (IN_ / OUT_), 杜绝双网内部节点同名碰撞造成的 28V 直流短路倒灌!
        4. 其余参数 (W=..., L=..., C=..., Subst=... 及单位 mm, pF, Ohm 等) 原样保留。
        """
        prefix='IN' if role=='in' else 'OUT'
        mapping=({'N_P1':'N_in_mat','N_P2':'N_gate','N_P3':'N_gbias_far'} if role=='in'
                 else {'N_P1':'N_drain','N_P2':'N_rf_out','N_P3':'N_vdd_feed'})
        transformed=[]
        for line in elements:
            toks=line.split()
            if not toks or ':' not in toks[0]: continue
            typ,name=toks[0].split(':',1)
            count=4 if typ in ('MSCROSS','MCROSO') else 3 if typ.startswith('MTEE') else 2
            nodes=[mapping.get(n, '0' if n=='0' else prefix+'_'+n) for n in toks[1:count+1]]
            transformed.append(' '.join([typ+':'+prefix+'_'+name]+nodes+toks[count+1:]))
        return transformed

    def build_dual_network_hb_netlist(
        self,
        input_net_path: str,
        output_net_path: str,
        run_id: str = "dual_net_hb",
        rf_freq_ghz: Optional[float] = None,
    ) -> str:
        """从已保存的输入二端口网表 + 输出三端口网表构建完整"真实双网合体"大信号 HB 平台"""
        in_elems = self._transform_network_elements(self._read_elements(input_net_path), role="in")
        out_elems = self._transform_network_elements(self._read_elements(output_net_path), role="out")

        in_elem_str = "\n".join(in_elems)
        out_elem_str = "\n".join(out_elems)

        sim_freq = rf_freq_ghz if rf_freq_ghz is not None else self.rf_freq_ghz
        netlist = f"""; ======================================================================
; ADS Large-Signal HB Netlist — 双网合体 (真实输入 + 真实输出 联合大信号平台)
; Input  : {os.path.basename(input_net_path)}  (Source → Gate 二端口 + 栅偏置 λ/4)
; Output : {os.path.basename(output_net_path)} (Drain–RF–VDD 三端口 + 偏置/谐波一体化)
; Generated by ADSHBSimulator.build_dual_network_hb_netlist (Freq={sim_freq} GHz)
; ======================================================================

Options ResourceUsage=yes UseNutmegFormat=no EnableOptim=no TopDesignName="{run_id}" DcopOutputNodeVoltages=yes DcopOutputPinCurrents=yes

RFpower={self.pin_start}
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

HB:HB1 MaxOrder={self.hb_order+1} Freq[1]=RFfreq Order[1]={self.hb_order} StatusLevel=2 FundOversample={config.HB_FUND_OVERSAMPLE} MaxIters=100 \\
Restart=no UseAllSS_Freqs=yes SweepVar="RFpower" SweepPlan="Plan_Pswp" OutputPlan="HB1_Output"

#uselib "CGH40_r6" , "CGH40010F_r6_CGH40_r6"
"CGH40010F_r6_CGH40_r6":X1 N_gate N_drain 0 0 tcase=25 crth=5.0

; ─── 真实输入网络 (源→栅, 用真实微带替换理想自适应 LC) ───
Port:PORT1 N_rf_in 0 Num=1 Z=50 P[1]=dbmtow(RFpower) Freq[1]=RFfreq Noise=no
Short:I_input N_rf_in N_in_probe Mode=0 SaveCurrent=yes
Short:Input_Link N_in_probe N_in_mat Mode=0

{in_elem_str}

; 输入栅偏置: 真实输入网内 λ/4 高阻线远端 N_gbias_far 注入 VGS + 射频旁路(还原物理偏置)
; 输入网内已包含栅偏置旁路电容
V_Source:SRC_VGS Vs_low 0 Type="V_DC" Vdc=Vlow SaveCurrent=1
Short:Is_low Vs_low N_gbias_far Mode=0 SaveCurrent=yes

; ─── 真实输出三端口网络 (漏极–射频–VDD 一体化) ───
; 注: 输出网络内部 N_P1 已跳线为管芯漏极 N_drain (共点), N_P3→N_vdd_feed 供 28V
V_Source:SRC_VDS Vs_high 0 Type="V_DC" Vdc=Vhigh SaveCurrent=1
Short:Is_high Vs_high N_vdd_feed Mode=0 SaveCurrent=yes

model MSub1 MSUB H={config.SUB_H_MM} mm Er={config.SUB_ER} Mur=1 Cond={config.COPPER_COND} T={config.COPPER_T_MM} mm TanD={config.SUB_TAND} Rough=0.0 mm

{out_elem_str}

Short:Output_Link N_rf_out N_load_probe Mode=0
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

    def build_multi_freq_dual_network_hb_netlist(
        self,
        input_net_path: str,
        output_net_path: str,
        run_id: str = "mfreq_dual_hb",
        pin_dbm: float = 30.0
    ) -> str:
        """
        生成双网合体多频点 (1.8/2.25/2.7/3.15/3.6 GHz) 单次并发大信号 HB 网表。
        版本十四 #34: 升级为 5 黄金锚点并发解算 (Pin=30.0 dBm)
        """
        in_elems = self._transform_network_elements(self._read_elements(input_net_path), role="in")
        out_elems = self._transform_network_elements(self._read_elements(output_net_path), role="out")

        in_elem_str = "\n".join(in_elems)
        out_elem_str = "\n".join(out_elems)

        netlist = f"""; ======================================================================
; ADS Multi-Frequency Concurrent HB Netlist — 双网合体 5 黄金频点极速求解 (1.8/2.25/2.7/3.15/3.6 GHz)
; Input  : {os.path.basename(input_net_path)}
; Output : {os.path.basename(output_net_path)}
; Generated by ADSHBSimulator.build_multi_freq_dual_network_hb_netlist (Pin={pin_dbm} dBm)
; ======================================================================

Options ResourceUsage=yes UseNutmegFormat=no EnableOptim=no TopDesignName="{run_id}" DcopOutputNodeVoltages=yes DcopOutputPinCurrents=yes

RFpower={pin_dbm}
RFfreq=2.7 GHz
Vhigh={self.vds}
Vlow={self.vgs}

SweepPlan:Plan_Freq Start=1.8e9 Stop=3.6e9 Step=0.45e9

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

HB:HB1 MaxOrder={self.hb_order+1} Freq[1]=RFfreq Order[1]={self.hb_order} StatusLevel=2 FundOversample={config.HB_FUND_OVERSAMPLE} MaxIters=100 \\
Restart=no UseAllSS_Freqs=yes SweepVar="RFfreq" SweepPlan="Plan_Freq" OutputPlan="HB1_Output"

#uselib "CGH40_r6" , "CGH40010F_r6_CGH40_r6"
"CGH40010F_r6_CGH40_r6":X1 N_gate N_drain 0 0 tcase=25 crth=5.0

; ─── 真实输入网络 (源→栅) ───
Port:PORT1 N_rf_in 0 Num=1 Z=50 P[1]=dbmtow(RFpower) Freq[1]=RFfreq Noise=no
Short:I_input N_rf_in N_in_probe Mode=0 SaveCurrent=yes
Short:Input_Link N_in_probe N_in_mat Mode=0

{in_elem_str}

; 输入栅偏置: 真实输入网内 λ/4 高阻线远端 N_gbias_far 注入 VGS + 射频旁路
; 输入网内已包含栅偏置旁路电容
V_Source:SRC_VGS Vs_low 0 Type="V_DC" Vdc=Vlow SaveCurrent=1
Short:Is_low Vs_low N_gbias_far Mode=0 SaveCurrent=yes

; ─── 真实输出三端口网络 (漏极–射频–VDD 一体化) ───
V_Source:SRC_VDS Vs_high 0 Type="V_DC" Vdc=Vhigh SaveCurrent=1
Short:Is_high Vs_high N_vdd_feed Mode=0 SaveCurrent=yes

model MSub1 MSUB H={config.SUB_H_MM} mm Er={config.SUB_ER} Mur=1 Cond={config.COPPER_COND} T={config.COPPER_T_MM} mm TanD={config.SUB_TAND} Rough=0.0 mm

{out_elem_str}

Short:Output_Link N_rf_out N_load_probe Mode=0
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

    def build_hb_netlist_for_ideal_baseline(self, run_id: str = "ideal_baseline") -> str:
        """生成用户理想 LC 匹配基准 (OUTMATCH: Series L=1.649 nH, Shunt C=1.681 pF) 网表"""
        source_drive = source_drive_netlist(self.rf_freq_ghz)
        netlist = f"""; ======================================================================
; ADS Large-Signal HB Netlist: Ideal LC OUTMATCH Baseline (62.2% 理论参考)
; Generated by ADSHBSimulator
; ======================================================================

Options ResourceUsage=yes UseNutmegFormat=no EnableOptim=no TopDesignName="{run_id}" DcopOutputNodeVoltages=yes DcopOutputPinCurrents=yes

RFpower={self.pin_start}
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

HB:HB1 MaxOrder={self.hb_order+1} Freq[1]=RFfreq Order[1]={self.hb_order} StatusLevel=2 FundOversample={config.HB_FUND_OVERSAMPLE} MaxIters=100 \\
Restart=no UseAllSS_Freqs=yes SweepVar="RFpower" SweepPlan="Plan_Pswp" OutputPlan="HB1_Output"

#uselib "CGH40_r6" , "CGH40010F_r6_CGH40_r6"
"CGH40010F_r6_CGH40_r6":X1 N_gate N_drain 0 0 tcase=25 crth=5.0

{source_drive}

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
        stale=os.path.join(self.work_dir,f"{run_id}.ds")
        if os.path.isfile(stale): os.remove(stale)
        try:
            for attempt in range(4):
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
                if proc.returncode == 120 or 'license' in (proc.stderr or proc.stdout).lower():
                    if self.retry_license and attempt < 3:
                        try:
                            from license_manager import restart_license_daemon
                            restart_license_daemon()
                        except Exception:
                            pass
                        time.sleep(1.5)
                        continue
                break
            from pathlib import Path
            Path(self.work_dir,run_id+'.stdout.txt').write_text(proc.stdout,encoding='utf8')
            Path(self.work_dir,run_id+'.stderr.txt').write_text(proc.stderr,encoding='utf8')
            check_solver_license(proc.returncode, proc.stdout, proc.stderr)
            if proc.returncode != 0:
                return HBSimulationResult(
                    success=False,
                    error_msg=f"hpeesofsim 求解失败 (code {proc.returncode}): {proc.stderr or proc.stdout}"
                )
        except Exception as e:
            if isinstance(e, ADSLicenseError): raise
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
            if isinstance(e, ADSLicenseError): raise
            return HBSimulationResult(success=False, error_msg=f"调用 dsdump 异常: {e}")

        # 4. 解析各变量
        return self._parse_hb_dsdump(ds_out, run_id=run_id)

    def _parse_hb_dsdump(self, ds_out: str, run_id: str = "temp") -> HBSimulationResult:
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
        
        # 版本十一 #9 谐波终端维度: 漏极节点电压/电流闭环探针 (2f₀/3f₀ 谐波阻抗)。
        # I_drain_conn 已在三端口/二端口 netlist 中以 Short 探针定义并 SaveCurrent，电压节点 N_drain 由 ADS 自动保存；
        # 二者若在 dsdump 中缺任一，则该项标记 None (评估层按缺省宽容，不强致失败)。
        idx_vdrain = var_indices.get("N_drain")
        idx_idrain = var_indices.get("I_drain_conn.i") if idx_vdrain is not None else None
        harmonic_extractable = (idx_vdrain is not None) and (idx_idrain is not None)
        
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
                            return HBSimulationResult(success=False,error_msg=f'HB 数据集包含无效或无法解析的频谱值: {lines[i].strip()}')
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
        FREQ_F2 = 2   # 二次谐波 2f₀ 频率索引 (版本十一 #9)
        FREQ_F3 = 3   # 三次谐波 3f₀ 频率索引 (版本十一 #9)
        
        pout_list = []
        pae_list = []
        gain_list = []
        pdc_list = []
        pin_accepted_list = []
        pae_accepted_list = []
        z_h2_list = []   # 版本十一 #9: 各 Pin 点漏极 2f₀ 阻抗 (None 表示该点不可得)
        z_h3_list = []   # 版本十一 #9: 各 Pin 点漏极 3f₀ 阻抗
        z_f0_list = []   # 版本十七 #52: 各 Pin 点漏极基波阻抗 (负载线真值)
        ov_list = []     # 版本十八 #67: 各 Pin 点漏极 V/I 波形重叠面积
        
        for idx, pin_dbm in enumerate(pin_values):
            fdata = pin_spectral_data[idx]
            
            if FREQ_DC not in fdata or FREQ_F0 not in fdata:
                return HBSimulationResult(success=False,error_msg=f'HB 缺少 Pin={pin_dbm} dBm 的 DC/基波数据')
            
            dc_deps = fdata[FREQ_DC]
            f0_deps = fdata[FREQ_F0]
            
            if len(dc_deps) < num_deps or len(f0_deps) < num_deps:
                return HBSimulationResult(success=False,error_msg=f'HB Pin={pin_dbm} dBm 频谱被截断')
            
            # 基波处的 V/I
            vload_f0   = f0_deps[idx_vload]
            iload_f0   = f0_deps[idx_iload]
            vinput_f0  = f0_deps[idx_in_probe]
            iinput_f0  = f0_deps[idx_i_input]

            # 版本十一 #9 谐波终端维度: 在 Pin 扫描点提取漏极 2f₀/3f₀ 谐波阻抗 Z_L= V_d/k f / I_d/k f。
            # 阻抗单位复欧姆，取模方便与 Class-F 谐波目标 (2f₀ 短路→小阻抗, 3f₀ 开路→大阻抗) 比较。
            z_h2_cur = None
            z_h3_cur = None
            z_f0_cur = None
            if harmonic_extractable:
                f0_d = fdata.get(FREQ_F0)
                f2_deps = fdata.get(FREQ_F2)
                f3_deps = fdata.get(FREQ_F3)
                if f0_d is not None and len(f0_d) > idx_vdrain and len(f0_d) > idx_idrain:
                    id1 = f0_d[idx_idrain]
                    if abs(id1) > 1e-12:
                        z_f0_cur = f0_d[idx_vdrain] / id1
                if f2_deps is not None and len(f2_deps) > idx_vdrain and len(f2_deps) > idx_idrain:
                    vd2 = f2_deps[idx_vdrain]
                    id2 = f2_deps[idx_idrain]
                    if abs(id2) > 1e-12:
                        z_h2_cur = abs(vd2 / id2)
                if f3_deps is not None and len(f3_deps) > idx_vdrain and len(f3_deps) > idx_idrain:
                    vd3 = f3_deps[idx_vdrain]
                    id3 = f3_deps[idx_idrain]
                    if abs(id3) > 1e-12:
                        z_h3_cur = abs(vd3 / id3)

            # 版本十八 #67: 该 Pin 点的漏极 V/I 波形重叠面积 (DC + 1..5 次谐波)
            ov_cur = None
            if harmonic_extractable:
                v_ph, i_ph = [], []
                for k in range(0, HB_MAX_ORDER):
                    fd = fdata.get(k)
                    if fd is None or len(fd) <= max(idx_vdrain, idx_idrain):
                        break
                    v_ph.append(fd[idx_vdrain])
                    i_ph.append(fd[idx_idrain])
                ov_cur = reconstruct_waveform_overlap(v_ph, i_ph)
            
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
            
            if not all(math.isfinite(v) for v in (pdel_w,pdc,p_in_w)) or pdc<=0 or pdel_w<=0:
                return HBSimulationResult(success=False,error_msg='HB功率非有限或DC/输出功率非正，不能形成有效PA指标')
            pin_avail_w = 10.0 ** ((pin_dbm - 30.0) / 10.0)
            pae_accepted = 100.0 * (pdel_w - p_in_w) / pdc
            pae = 100.0 * (pdel_w - pin_avail_w) / pdc
            
            gain = pdel_dbm - pin_dbm
            
            pout_list.append(pdel_dbm)
            pae_list.append(pae)
            gain_list.append(gain)
            pdc_list.append(pdc)
            pin_accepted_list.append(p_in_w)
            pae_accepted_list.append(pae_accepted)
            z_h2_list.append(z_h2_cur)
            z_h3_list.append(z_h3_cur)
            z_f0_list.append(z_f0_cur)
            ov_list.append(ov_cur)
        
        try:
            import config
            pin_target = getattr(config, "PIN_DBM", 30.0)
        except Exception:
            pin_target = 30.0
        closest_idx = min(range(len(pin_values)), key=lambda k: abs(pin_values[k] - pin_target))
        if abs(pin_values[closest_idx]-pin_target)>1e-6:
            return HBSimulationResult(success=False,error_msg=f'HB缺少配置驱动功率{pin_target} dBm；实际{pin_values}')

        # 取 Pin=config.PIN_DBM (标称 30.0 dBm) 标称点的漏极谐波阻抗 (若该点不可得则按邻点非 None 首值兜底)
        z_h2_at33 = z_h2_list[closest_idx] if closest_idx < len(z_h2_list) else None
        if z_h2_at33 is None:
            z_h2_at33 = next((z for z in z_h2_list if z is not None), None)
        z_h3_at33 = z_h3_list[closest_idx] if closest_idx < len(z_h3_list) else None
        if z_h3_at33 is None:
            z_h3_at33 = next((z for z in z_h3_list if z is not None), None)

        z_f0_at33 = z_f0_list[closest_idx] if closest_idx < len(z_f0_list) else None
        if z_f0_at33 is None:
            z_f0_at33 = next((z for z in z_f0_list if z is not None), None)

        ov_at33 = ov_list[closest_idx] if closest_idx < len(ov_list) else None
        if ov_at33 is None:
            ov_at33 = next((o for o in ov_list if o is not None), None)

        res = HBSimulationResult(
            success=True,
            pin_dbm=pin_values,
            pout_dbm=pout_list,
            pae_percent=pae_list,
            gain_db=gain_list,
            pdc_w=pdc_list,
            pin_accepted_w=pin_accepted_list,
            pae_accepted_percent=pae_accepted_list,
            pout_at_33=pout_list[closest_idx],
            pae_at_33=pae_list[closest_idx],
            gain_at_33=gain_list[closest_idx],
            pdc_at_33=pdc_list[closest_idx],
            selected_pin=pin_values[closest_idx],
            max_pae=max(pae_list) if pae_list else 0.0,
            max_pout=max(pout_list) if pout_list else 0.0,
            z_drain_h2_ohm=z_h2_at33,
            z_drain_h3_ohm=z_h3_at33,
            z_drain_f0_ohm=z_f0_at33,
            waveform_overlap=ov_at33
        )
        self._cleanup_temp_files(run_id,(res,))
        return res

    # =========================================================================
    # 【版本十二 #26: ADS 三频点单网表合并并发求解器】
    # 在单个网表中通过 SweepVar="RFfreq" 一次性求解 1.8G/2.7G/3.6G，提速 2.8 倍
    # =========================================================================

    def build_multi_freq_hb_netlist_for_netlist_file(
        self,
        netlist_path: str,
        run_id: str = "mfreq_hb",
        pin_dbm: float = config.PIN_DBM,
        freq_start_ghz: float = 1.8,
        freq_stop_ghz: float = 3.6,
        freq_step_ghz: float = 0.45,
        pin_window: Optional[Tuple[float, float, float]] = None
    ) -> str:
        """
        构建多频点固定功率 HB，使用与 load-pull 完全相同的理想源调谐边界。
        源基波轨迹仅为有偏置器件小信号共轭初值，不声明大信号最优。
        """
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

model MSub1 MSUB H={config.SUB_H_MM} mm Er={config.SUB_ER} Mur=1 Cond={config.COPPER_COND} T={config.COPPER_T_MM} mm TanD={config.SUB_TAND} Rough=0.0 mm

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

model MSub1 MSUB H={config.SUB_H_MM} mm Er={config.SUB_ER} Mur=1 Cond={config.COPPER_COND} T={config.COPPER_T_MM} mm TanD={config.SUB_TAND} Rough=0.0 mm

{elements_netlist}

Short:Output_Link N_rf_out N_load_probe Mode=0
Short:Iload N_load_probe Vload Mode=0 SaveCurrent=yes
Port:Term1 Vload 0 Num=2 Z=50 Ohm Noise=no
"""

        f_mid = (freq_start_ghz + freq_stop_ghz) / 2.0
        from ideal_tuner import source_impedance
        source_impedance(freq_start_ghz)
        source_impedance(freq_stop_ghz)
        source_drive = source_drive_netlist()
        if pin_window is not None:
            p_start, p_stop, p_step = pin_window
        else:
            # 严格单一恒定大信号基准: 100% 绑定 config.PIN_START 与 config.PIN_STOP (30.0 dBm)
            try:
                import config
                p_start = getattr(config, "PIN_START", getattr(config, "PIN_DBM", 30.0))
                p_stop = getattr(config, "PIN_STOP", getattr(config, "PIN_DBM", 30.0))
                p_step = getattr(config, "PIN_STEP", 1.0)
            except Exception:
                p_start = 30.0
                p_stop = 30.0
                p_step = 1.0

        netlist = f"""; ======================================================================
; ADS Large-Signal Multi-Freq HB Netlist with shared ideal source tuner
; Matching Network: Imported from {os.path.basename(netlist_path)} [3Port={is_3port}]
; Sweeping RFfreq: {freq_start_ghz} GHz -> {freq_stop_ghz} GHz (Step {freq_step_ghz} GHz)
; CW Pin Sweep Window: [{p_start:.1f} dBm, {p_stop:.1f} dBm] (Step {p_step:.1f} dBm)
; ======================================================================

Options ResourceUsage=yes UseNutmegFormat=no EnableOptim=no TopDesignName="{run_id}" DcopOutputNodeVoltages=yes DcopOutputPinCurrents=yes

RFpower={pin_dbm}
RFfreq={f_mid:.3f} GHz
Vhigh={self.vds}
Vlow={self.vgs}

SweepPlan:Plan_Power Start={p_start} Stop={p_stop} Step={p_step}
SweepPlan:Plan_Freq Start={freq_start_ghz * 1e9} Stop={freq_stop_ghz * 1e9} Step={freq_step_ghz * 1e9}

HB:HB1 MaxOrder={self.hb_order+1} Freq[1]=RFfreq Order[1]={self.hb_order} StatusLevel=2 FundOversample={config.HB_FUND_OVERSAMPLE} MaxIters=100 \\
SweepVar="RFpower" SweepPlan="Plan_Power"

ParamSweep:Sweep_Freq SimInstanceName="HB1" SweepVar="RFfreq" SweepPlan="Plan_Freq"

#uselib "CGH40_r6" , "CGH40010F_r6_CGH40_r6"
"CGH40010F_r6_CGH40_r6":X1 N_gate N_drain 0 0 tcase=25 crth=5.0

{source_drive}

{bias_and_output_block}
"""
        return netlist

    def simulate_multi_freq_netlist(
        self,
        netlist_content: str,
        run_id: str = "mfreq_sim",
        pin_dbm: Optional[float] = None,
        freq_list: Optional[Sequence[float]] = None
    ) -> Dict[float, HBSimulationResult]:
        """执行单网表多频点并发大信号 HB 仿真，返回 {freq_ghz: HBSimulationResult}"""
        if pin_dbm is None:
            try:
                import config
                pin_dbm = getattr(config, "PIN_DBM", 30.0)
            except Exception:
                pin_dbm = 30.0
        net_path = os.path.join(self.work_dir, f"{run_id}.net")
        with open(net_path, "w", encoding="utf-8") as f:
            f.write(netlist_content)

        def _make_err_dict(msg: str):
            flist = freq_list if freq_list else (1.8, 2.25, 2.7, 3.15, 3.6)
            return {f: HBSimulationResult(success=False, error_msg=msg) for f in flist}

        ensure_license()
        stale=os.path.join(self.work_dir,f"{run_id}.ds")
        if os.path.isfile(stale): os.remove(stale)
        for attempt in range(4):
            try:
                proc = subprocess.run(
                    [self.sim_exe, f"{run_id}.net"],
                    cwd=self.work_dir,
                    capture_output=True,
                    text=True,
                    encoding='utf-8',
                    errors='replace',
                    env=self.env,
                    timeout=45
                )
                if proc.returncode == 120 or 'license' in (proc.stderr or proc.stdout).lower():
                    if self.retry_license and attempt < 3:
                        try:
                            from license_manager import restart_license_daemon
                            restart_license_daemon()
                        except Exception:
                            pass
                        time.sleep(1.5)
                        continue
                from pathlib import Path
                Path(self.work_dir,run_id+'.stdout.txt').write_text(proc.stdout,encoding='utf8')
                Path(self.work_dir,run_id+'.stderr.txt').write_text(proc.stderr,encoding='utf8')
                check_solver_license(proc.returncode, proc.stdout, proc.stderr)
                if proc.returncode != 0:
                    err = f"hpeesofsim 求解失败 (code {proc.returncode}): {proc.stderr or proc.stdout}"
                    return _make_err_dict(err)
                break
            except Exception as e:
                if isinstance(e, ADSLicenseError): raise
                if attempt < 3:
                    time.sleep(1.0)
                    continue
                err = f"调用 hpeesofsim 异常: {e}"
                return _make_err_dict(err)

        ds_path = os.path.join(self.work_dir, f"{run_id}.ds")
        if not os.path.exists(ds_path):
            err = f"未生成数据集文件: {ds_path}"
            return _make_err_dict(err)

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
                err = f"dsdump 失败: {ds_proc.stderr}"
                return _make_err_dict(err)
            ds_out = ds_proc.stdout
        except Exception as e:
            if isinstance(e, ADSLicenseError): raise
            err = f"调用 dsdump 异常: {e}"
            return _make_err_dict(err)

        return self._parse_multi_freq_hb_dsdump(ds_out, pin_dbm=pin_dbm, run_id=run_id, freq_list=freq_list)

    def _parse_multi_freq_hb_dsdump(
        self,
        ds_out: str,
        pin_dbm: float = 30.0,
        run_id: Optional[str] = None,
        freq_list: Optional[Sequence[float]] = None
    ) -> Dict[float, HBSimulationResult]:
        """解析多频HB；各频点只选择配置指定的唯一可用输入功率点。"""
        lines = ds_out.splitlines()
        var_indices: Dict[str, int] = {}
        in_hb = False
        num_deps = 0

        for line in lines:
            if "* Vectorset name:" in line and "HB1.HB1.HB" in line:
                in_hb = True
            elif in_hb:
                m_ndeps = re.match(r'\*\s*Dependent number of variables:\s*(\d+)', line)
                if m_ndeps:
                    num_deps = int(m_ndeps.group(1))
                m_var = re.match(r'^\s*(\d+):\s+"([^"]+)"', line)
                if m_var:
                    var_indices[m_var.group(2)] = int(m_var.group(1))
                if "----------" in line:
                    break

        def _make_err_dict(msg: str):
            flist = freq_list if freq_list else (1.8, 2.25, 2.7, 3.15, 3.6)
            return {f: HBSimulationResult(success=False, error_msg=msg) for f in flist}

        if not in_hb or num_deps == 0:
            err = "未在 dsdump 中找到 HB1.HB1.HB vectorset 头部定义"
            return _make_err_dict(err)

        required_vars = ["Vload", "Iload.i", "Vs_high", "Is_high.i", "Vs_low", "Is_low.i", "N_in_probe", "I_input.i"]
        missing = [v for v in required_vars if v not in var_indices]
        if missing:
            err = f"HB 数据集缺少关键变量: {missing}"
            return _make_err_dict(err)

        idx_vload = var_indices["Vload"]
        idx_iload = var_indices["Iload.i"]
        idx_vs_high = var_indices["Vs_high"]
        idx_is_high = var_indices["Is_high.i"]
        idx_vs_low = var_indices["Vs_low"]
        idx_is_low = var_indices["Is_low.i"]
        idx_in_probe = var_indices["N_in_probe"]
        idx_i_input = var_indices["I_input.i"]
        idx_vdrain = var_indices.get("N_drain")
        idx_idrain = var_indices.get("I_drain_conn.i") if idx_vdrain is not None else None

        records_by_freq: Dict[float, List[dict]] = {}
        i = 0
        while i < len(lines):
            line = lines[i].strip()
            is_leaf = line.startswith('* Leaf node name:')
            is_flat_freq = ('Ivalue' in line and '"RFfreq"' in line)
            
            if is_leaf or is_flat_freq:
                freq_val = None
                pwr_val = pin_dbm
                
                # 寻找当前块的 RFfreq 与 RFpower
                while i < len(lines) and not re.match(r'^\s*0:\s+0', lines[i].strip()):
                    m_f = re.search(r'"RFfreq"\s*=\s*([0-9.eE+-]+)', lines[i])
                    if m_f:
                        freq_val = round(float(m_f.group(1)) / 1e9, 4)
                    m_p = re.search(r'"RFpower"\s*=\s*([0-9.eE+-]+)', lines[i])
                    if m_p:
                        pwr_val = float(m_p.group(1))
                    i += 1

                harm_data = {}
                while i < len(lines):
                    harm_match = re.match(r'^\s*(\d+):\s+[0-9.eE+-]+', lines[i].strip())
                    if not harm_match:
                        if lines[i].strip().startswith('* Leaf node') or lines[i].strip().startswith('----------'):
                            break
                        i += 1
                        continue
                    harm_idx = int(harm_match.group(1))
                    i += 1
                    if i >= len(lines): break
                    mix_val = int(lines[i].strip())
                    i += 1
                    deps = [mix_val]
                    for d in range(num_deps - 1):
                        if i >= len(lines): break
                        cm = re.match(r'\s*\(([^,]+),\s*([^)]+)\)', lines[i].strip())
                        if cm:
                            deps.append(complex(float(cm.group(1)), float(cm.group(2))))
                        else:
                            deps.append(complex(0, 0))
                        i += 1
                    harm_data[harm_idx] = deps
                    if harm_idx >= HB_MAX_ORDER:
                        break

                FREQ_DC = 0
                FREQ_F0 = 1
                FREQ_F2 = 2
                FREQ_F3 = 3

                if freq_val is not None and FREQ_F0 in harm_data:
                    vload_fund = harm_data[FREQ_F0][idx_vload]
                    iload_fund = harm_data[FREQ_F0][idx_iload]
                    vs_high_dc = harm_data[FREQ_DC][idx_vs_high]
                    is_high_dc = harm_data[FREQ_DC][idx_is_high]
                    vs_low_dc  = harm_data[FREQ_DC][idx_vs_low]
                    is_low_dc  = harm_data[FREQ_DC][idx_is_low]
                    vin_fund   = harm_data[FREQ_F0][idx_in_probe]
                    iin_fund   = harm_data[FREQ_F0][idx_i_input]

                    pdel_w = 0.5 * float((vload_fund * np.conj(iload_fund)).real)
                    pdel_dbm = 10.0 * math.log10(max(pdel_w, 1e-12)) + 30.0 if pdel_w > 0 else -999.0
                    pdc_w = float((vs_high_dc * is_high_dc + vs_low_dc * is_low_dc).real)
                    pin_w = 0.5 * float((vin_fund * np.conj(iin_fund)).real)
                    if not all(math.isfinite(v) for v in (pdel_w,pdc_w,pin_w)) or pdc_w<=0 or pdel_w<=0:
                        return {f:HBSimulationResult(success=False,error_msg='HB功率无效') for f in freq_list}
                    pin_avail_w = 10.0 ** ((pwr_val - 30.0) / 10.0)
                    pae_accepted = 100.0 * (pdel_w - pin_w) / pdc_w
                    pae = 100.0 * (pdel_w - pin_avail_w) / pdc_w
                    gain = pdel_dbm - pwr_val

                    z_h2 = None
                    z_h3 = None
                    z_f0 = None
                    if idx_vdrain is not None and idx_idrain is not None:
                        if FREQ_F0 in harm_data:
                            vd1 = harm_data[FREQ_F0][idx_vdrain]
                            id1 = harm_data[FREQ_F0][idx_idrain]
                            if abs(id1) > 1e-12:
                                z_f0 = vd1 / id1
                        if FREQ_F2 in harm_data:
                            vd2 = harm_data[FREQ_F2][idx_vdrain]
                            id2 = harm_data[FREQ_F2][idx_idrain]
                            if abs(id2) > 1e-12:
                                z_h2 = abs(vd2 / id2)
                        if FREQ_F3 in harm_data:
                            vd3 = harm_data[FREQ_F3][idx_vdrain]
                            id3 = harm_data[FREQ_F3][idx_idrain]
                            if abs(id3) > 1e-12:
                                z_h3 = abs(vd3 / id3)

                    overlap = None
                    if idx_vdrain is not None and idx_idrain is not None:
                        v_ph, i_ph = [], []
                        for k in range(0, HB_MAX_ORDER):
                            fd = harm_data.get(k)
                            if fd is None or len(fd) <= max(idx_vdrain, idx_idrain):
                                break
                            v_ph.append(fd[idx_vdrain])
                            i_ph.append(fd[idx_idrain])
                        overlap = reconstruct_waveform_overlap(v_ph, i_ph)

                    rec = {
                        "pin": pwr_val,
                        "pout": pdel_dbm,
                        "pae": pae,
                        "gain": gain,
                        "pdc": pdc_w,
                        "pin_accepted": pin_w,
                        "pae_accepted": pae_accepted,
                        "z_h2": z_h2,
                        "z_h3": z_h3,
                        "z_f0": z_f0,
                        "overlap": overlap
                    }
                    if freq_val not in records_by_freq:
                        records_by_freq[freq_val] = []
                    records_by_freq[freq_val].append(rec)
                continue
            i += 1

        # 配置驱动的统一功率锚点，不跨功率择优
        results_by_freq: Dict[float, HBSimulationResult] = {}
        for freq_ghz, recs in records_by_freq.items():
            recs_sorted = sorted(recs, key=lambda x: x["pin"])
            anchors=[r for r in recs_sorted if abs(r['pin']-config.PIN_DBM)<1e-6]
            if len(anchors)!=1:
                results_by_freq[freq_ghz]=HBSimulationResult(success=False,error_msg='缺少唯一配置驱动点')
                continue
            best_rec=anchors[0]

            results_by_freq[freq_ghz] = HBSimulationResult(
                success=True,
                pin_dbm=[r["pin"] for r in recs_sorted],
                pout_dbm=[r["pout"] for r in recs_sorted],
                pae_percent=[r["pae"] for r in recs_sorted],
                gain_db=[r["gain"] for r in recs_sorted],
                pdc_w=[r["pdc"] for r in recs_sorted],
                pin_accepted_w=[r["pin_accepted"] for r in recs_sorted],
                pae_accepted_percent=[r["pae_accepted"] for r in recs_sorted],
                pout_at_33=best_rec["pout"],
                pae_at_33=best_rec["pae"],
                gain_at_33=best_rec["gain"],
                pdc_at_33=best_rec["pdc"],
                selected_pin=best_rec["pin"],
                max_pae=best_rec["pae"],
                max_pout=best_rec["pout"],
                z_drain_h2_ohm=best_rec["z_h2"],
                z_drain_h3_ohm=best_rec["z_h3"],
                z_drain_f0_ohm=best_rec["z_f0"],
                waveform_overlap=best_rec["overlap"]
            )

        if run_id:
            self._cleanup_temp_files(run_id,results_by_freq.values())
        return results_by_freq

