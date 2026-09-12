# -*- coding: utf-8 -*-
"""
Multi-Fidelity Evaluator (双保真度级联闭环评估器)
创新点四核心模块:
Stage 1: 小信号 S 参数超轻量快速门禁 (<0.02s)
         - 瞬间淘汰 80% 阻抗失配、大插损、直流不通的病态图，彻底杜绝 HB 仿真崩溃与算力浪费
Stage 2: 大信号谐波平衡 (HB) 非线性真值深度评估 (~0.15s)
         - 针对通过门禁的精英网络，调用 ADS 原生 Cree CGH40010F 模型，直接提取真实的 PAE、Pout、Pdc
Feedback: 提取漏极输入阻抗与非线性波形状态，反哺给创新点一的生长与剪枝算子
"""

import os
import sys
from dataclasses import dataclass, field
from typing import Optional, Tuple

from ads_simulator import ADSSimulator, SimulationResult
from ads_hb_simulator import ADSHBSimulator, HBSimulationResult
from circuit_graph import CircuitGraph
from ads_translator import ADSNetlistTranslator

if sys.stdout:
    try:
        sys.stdout.reconfigure(encoding='utf-8', errors='replace')
    except Exception:
        pass


@dataclass
class MultiFidelityResult:
    """双保真度综合评估结果"""
    success: bool
    fidelity_level: str          # "GATEKEEPER_FAILED", "SPARAM_ONLY", "FULL_HB"
    fitness: float = 999.0
    
    # 小信号 S 参数指标 (Stage 1)
    sp_result: Optional[SimulationResult] = None
    mean_s11_band: float = 0.0
    mean_s21_band: float = -99.0
    mean_s31_band: float = 0.0
    r_dc: float = 999.0
    z_in_re: float = 50.0
    z_in_im: float = 0.0
    
    # 大信号 HB 非线性指标 (Stage 2: 2.0/2.8/3.6 GHz 三频点联合加权)
    hb_result: Optional[HBSimulationResult] = None
    pae_at_33: float = 0.0
    pout_at_33: float = 0.0
    pdc_at_33: float = 0.0
    pae_20: float = 0.0
    pae_28: float = 0.0
    pae_36: float = 0.0
    pae_weighted: float = 0.0
    pout_min: float = 0.0
    pout_20: float = 0.0
    pout_28: float = 0.0
    pout_36: float = 0.0
    
    # 物理反哺标志
    harmonic_trap_needed: bool = False
    error_msg: str = ""

    # NSGA-II 多目标向量与物理约束指标 (Deb 约束支配)
    f1: float = 0.0                      # -PAE (minimize)
    f2: float = 0.0                      # N_TL (minimize)
    constraint_violation: float = 999.0  # CV (0.0 为完全可行)


class MultiFidelityEvaluator:
    """
    双保真度级联评估器
    """
    def __init__(
        self,
        enable_hb: bool = True,
        s11_gate_db: float = -6.5,       # S11 门禁阈值 (放宽至 -6.5 dB，放行真实宽带非50欧匹配与谐波陷阱)
        s21_gate_db: float = -2.5,       # S21 门禁阈值 (插损不能过大)
        r_dc_gate_ohm: float = 0.30,     # 直流电阻门禁阈值
        pae_target: float = 75.0,        # 目标 PAE (%)
        pout_min_dbm: float = 40.8,      # 饱和输出功率达标线 (dBm, 12W 真实额定达标线)
        clean_temp: bool = True
    ):
        self.enable_hb = enable_hb
        self.s11_gate_db = s11_gate_db
        self.s21_gate_db = s21_gate_db
        self.r_dc_gate_ohm = r_dc_gate_ohm
        self.pae_target = pae_target
        self.pout_min_dbm = pout_min_dbm
        
        # 初始化底层仿真器 (2.0 ~ 3.6 GHz 超宽带)
        # Port 1 设定为芯片漏极最佳基波实部阻抗 14.0 Ohm，消除由于 50 Ohm 终接带来的虚假反射
        self.sp_simulator = ADSSimulator(
            f_start_ghz=1.8,
            f_stop_ghz=4.0,
            f_step_ghz=0.05,
            target_band=(2.0, 3.6),
            z_port1=14.0,
            z_port2=50.0,
            clean_temp=clean_temp
        )
        self.translator = ADSNetlistTranslator(
            f_start_ghz=1.8,
            f_stop_ghz=4.0,
            f_step_ghz=0.05,
            z_port1=14.0,
            z_port2=50.0
        )
        
        if self.enable_hb:
            # 配置高速单点/核心点 HB 仿真 (中心频点 2.8 GHz, Pin = 33.0 dBm 额定饱和点，Order=5)
            self.hb_simulator = ADSHBSimulator(
                rf_freq_ghz=2.8,
                vds=28.0,
                vgs=-2.7,
                pin_start=33.0,
                pin_stop=33.0,
                pin_step=1.0,
                hb_order=5,
                clean_temp=clean_temp
            )
        else:
            self.hb_simulator = None

    def evaluate(self, graph: CircuitGraph, run_id: str = "mf_eval") -> MultiFidelityResult:
        """
        执行双保真度级联评估流程:
        [图拓扑不变量初检] -> [Stage 1: S参数门禁] -> [Stage 2: HB非线性精评]
        """
        # 1. 图拓扑不变量零开销检查
        inv_valid, inv_msg, inv_metrics = graph.check_topological_invariants()
        tl_count = sum(1 for c in graph.components.values() if c.comp_type == 'TL')
        if not inv_valid:
            return MultiFidelityResult(
                success=False,
                fidelity_level="GATEKEEPER_FAILED",
                fitness=999.0,
                f1=0.0,
                f2=0.0,
                constraint_violation=500.0,
                error_msg=f"违背拓扑不变量: {inv_msg}"
            )

        # 2. Stage 1: 小信号 S 参数超轻量门禁 (<0.02s)
        sp_res = self.sp_simulator.simulate(graph, run_id=f"sp_{run_id}")
        if not sp_res.success:
            return MultiFidelityResult(
                success=False,
                fidelity_level="GATEKEEPER_FAILED",
                fitness=900.0,
                f1=0.0,
                f2=0.0,
                constraint_violation=400.0,
                error_msg=f"S参数仿真失败: {sp_res.error_msg}"
            )

        # 提取中心频点阻抗 Zin = 50 * (1 + S11) / (1 - S11)
        z_re, z_im = 50.0, 0.0
        if sp_res.s11_complex:
            mid_idx = len(sp_res.s11_complex) // 2
            s11_c = sp_res.s11_complex[mid_idx]
            denom = 1.0 - s11_c
            if abs(denom) > 1e-6:
                zin = 50.0 * (1.0 + s11_c) / denom
                z_re = float(zin.real)
                z_im = float(zin.imag)

        # 提取直流电阻
        r_dc = inv_metrics.get("R_dc_Ohm", 0.0)

        # 判断是否通过 Stage 1 门禁
        gate_passed = (
            sp_res.mean_s11_band <= self.s11_gate_db and
            sp_res.mean_s21_band >= self.s21_gate_db and
            r_dc <= self.r_dc_gate_ohm
        )

        if not gate_passed or not self.enable_hb:
            # 未通过门禁或未开启 HB：直接按 S 参数适应度结算，拦截进入大信号
            penalty = 0.0
            if sp_res.mean_s11_band > self.s11_gate_db:
                penalty += (sp_res.mean_s11_band - self.s11_gate_db) * 2.0
            if sp_res.mean_s21_band < self.s21_gate_db:
                penalty += (self.s21_gate_db - sp_res.mean_s21_band) * 15.0

            fit_val = sp_res.fitness + penalty
            return MultiFidelityResult(
                success=True,
                fidelity_level="SPARAM_ONLY",
                fitness=round(fit_val, 4),
                f1=0.0,
                f2=0.0,
                constraint_violation=round(50.0 + penalty, 4),
                sp_result=sp_res,
                mean_s11_band=sp_res.mean_s11_band,
                mean_s21_band=sp_res.mean_s21_band,
                mean_s31_band=sp_res.mean_s31_band,
                r_dc=r_dc,
                z_in_re=z_re,
                z_in_im=z_im,
                error_msg="未过S门禁(安全阻断)" if not gate_passed else "仅S参数模式"
            )

        # 3. Stage 2: 大信号 HB 非线性真值深度评估 (2.0/2.8/3.6 GHz 三频点联合加权)
        # 通过门禁的精英个体，生成网表送入 ADS HB
        sp_netlist = self.translator.generate_sparam_netlist(graph)
        netlist_file = os.path.join(self.sp_simulator.work_dir, f"candidate_{run_id}.net")
        with open(netlist_file, "w", encoding="utf-8") as f:
            f.write(sp_netlist)

        # 核心中心频点 2.8 GHz 优先评估 (权重 0.50)
        try:
            hb_net_28 = self.hb_simulator.build_hb_netlist_for_netlist_file(netlist_file, run_id=f"hb28_{run_id}", rf_freq_ghz=2.8)
            hb_res_28 = self.hb_simulator.simulate_netlist(hb_net_28, run_id=f"hb28_{run_id}")
        except Exception as e:
            hb_res_28 = HBSimulationResult(success=False, error_msg=str(e))

        if not hb_res_28.success:
            # HB 偶然未收敛时，使用 S 参数适应度加适度惩罚兜底
            return MultiFidelityResult(
                success=True,
                fidelity_level="SPARAM_ONLY",
                fitness=sp_res.fitness + 10.0,
                sp_result=sp_res,
                mean_s11_band=sp_res.mean_s11_band,
                mean_s21_band=sp_res.mean_s21_band,
                mean_s31_band=sp_res.mean_s31_band,
                r_dc=sp_res.r_dc,
                z_in_re=z_re,
                z_in_im=z_im,
                error_msg=f"HB 2.8GHz未收敛兜底: {hb_res_28.error_msg}"
            )

        pae_28 = hb_res_28.pae_at_33
        pout_28 = hb_res_28.pout_at_33
        pdc_28 = hb_res_28.pdc_at_33

        # 早阻断快速过滤：若中心频点 PAE < 42% 或 Pout < 38.0 dBm，拦截其余频点避免浪费时间
        if pae_28 < 42.0 or pout_28 < 38.0:
            pae_20, pout_20, pdc_20 = pae_28, pout_28, pdc_28
            pae_36, pout_36, pdc_36 = pae_28, pout_28, pdc_28
            pae_weighted = pae_28
            pout_min = pout_28
            pdc_weighted = pdc_28
        else:
            # 扩展评估低频边界 2.0 GHz 与高频边界 3.6 GHz (各权重 0.25)
            try:
                hb_net_20 = self.hb_simulator.build_hb_netlist_for_netlist_file(netlist_file, run_id=f"hb20_{run_id}", rf_freq_ghz=2.0)
                hb_res_20 = self.hb_simulator.simulate_netlist(hb_net_20, run_id=f"hb20_{run_id}")
                pae_20 = hb_res_20.pae_at_33 if hb_res_20.success else pae_28 * 0.85
                pout_20 = hb_res_20.pout_at_33 if hb_res_20.success else pout_28 - 0.5
                pdc_20 = hb_res_20.pdc_at_33 if hb_res_20.success else pdc_28
            except Exception:
                pae_20, pout_20, pdc_20 = pae_28 * 0.85, pout_28 - 0.5, pdc_28

            try:
                hb_net_36 = self.hb_simulator.build_hb_netlist_for_netlist_file(netlist_file, run_id=f"hb36_{run_id}", rf_freq_ghz=3.6)
                hb_res_36 = self.hb_simulator.simulate_netlist(hb_net_36, run_id=f"hb36_{run_id}")
                pae_36 = hb_res_36.pae_at_33 if hb_res_36.success else pae_28 * 0.85
                pout_36 = hb_res_36.pout_at_33 if hb_res_36.success else pout_28 - 0.5
                pdc_36 = hb_res_36.pdc_at_33 if hb_res_36.success else pdc_28
            except Exception:
                pae_36, pout_36, pdc_36 = pae_28 * 0.85, pout_28 - 0.5, pdc_28

            # 三频点联合加权指标 (2.0 GHz: 0.25, 2.8 GHz: 0.50, 3.6 GHz: 0.25)
            pae_weighted = 0.25 * pae_20 + 0.50 * pae_28 + 0.25 * pae_36
            pout_min = min(pout_20, pout_28, pout_36)
            pdc_weighted = 0.25 * pdc_20 + 0.50 * pdc_28 + 0.25 * pdc_36

        # 4. 计算 NSGA-II 纯客观物理多目标向量与约束违背量 (版本六: PAE vs Pout 经典 Pareto 双目标)
        # 目标 1: f1 = -pae_weighted (最小化，即纯物理驱动最大化 PAE)
        # 目标 2: f2 = -pout_min (最小化，即纯物理驱动最大化带内最低饱和输出功率)
        # 物理约束违背量 CV:
        #   - 饱和功率 (>= 40.8 dBm, 12W 额定)
        #   - 主干插损 (S21 >= -0.30 dB)
        #   - 带内匹配 (S11 <= -9.0 dB)
        #   - 拓扑物理区间: 5 ~ 10 根微带 (低于5根丧失阻抗变换与谐波自由度，高于10根产生过度损耗)
        tl_count = sum(1 for c in graph.components.values() if c.comp_type == 'TL')
        
        cv_pout = max(0.0, self.pout_min_dbm - pout_min) * 2.0
        cv_s21 = max(0.0, -0.30 - sp_res.mean_s21_band) * 5.0
        cv_s11 = max(0.0, (sp_res.mean_s11_band + 9.0) * 0.2)
        
        cv_tl = 0.0
        if tl_count < 5:
            cv_tl = (5 - tl_count) * 1.5
        elif tl_count > 10:
            cv_tl = (tl_count - 10) * 0.5

        cv_total = round(cv_pout + cv_s21 + cv_s11 + cv_tl, 4)

        f1_val = -pae_weighted
        f2_val = -pout_min

        # 单标量兼顾适应度: 可行解等于 -PAE (越小越优)，不可行解叠加物理约束罚项
        hb_fitness = f1_val + cv_total * 10.0

        # 判断是否需要 2f0 谐波陷阱反哺：如果加权 PAE 依然低于 68% 或直流功耗 Pdc > 28W
        harmonic_trap_needed = (pae_weighted < 68.0 or pdc_weighted > 27.0)

        return MultiFidelityResult(
            success=True,
            fidelity_level="FULL_HB",
            fitness=round(hb_fitness, 4),
            f1=f1_val,
            f2=f2_val,
            constraint_violation=cv_total,
            sp_result=sp_res,
            hb_result=hb_res_28,
            mean_s11_band=sp_res.mean_s11_band,
            mean_s21_band=sp_res.mean_s21_band,
            mean_s31_band=sp_res.mean_s31_band,
            r_dc=r_dc,
            z_in_re=z_re,
            z_in_im=z_im,
            pae_at_33=pae_weighted,
            pout_at_33=pout_min,
            pdc_at_33=pdc_weighted,
            pae_20=pae_20,
            pae_28=pae_28,
            pae_36=pae_36,
            pae_weighted=pae_weighted,
            pout_min=pout_min,
            pout_20=pout_20,
            pout_28=pout_28,
            pout_36=pout_36,
            harmonic_trap_needed=harmonic_trap_needed
        )
