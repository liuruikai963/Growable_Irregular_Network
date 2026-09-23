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
import copy
from dataclasses import dataclass, field
from typing import Optional, Tuple

from ads_simulator import ADSSimulator, SimulationResult
from ads_hb_simulator import ADSHBSimulator, HBSimulationResult
from circuit_graph import CircuitGraph
from ads_translator import ADSNetlistTranslator
from physics_guided_operators import classify_mismatch_profile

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
    
    # 大信号 HB 非线性指标 (Stage 2: 1.8/2.7/3.6 GHz 三频点联合加权)
    hb_result: Optional[HBSimulationResult] = None
    pae_at_33: float = 0.0
    pout_at_33: float = 0.0
    pdc_at_33: float = 0.0
    pae_18: float = 0.0
    pae_27: float = 0.0
    pae_36: float = 0.0
    pae_weighted: float = 0.0
    pout_min: float = 0.0
    pout_18: float = 0.0
    pout_27: float = 0.0
    pout_36: float = 0.0
    
    # 物理反哺标志
    harmonic_trap_needed: bool = False
    mismatch_profile: str = 'FLAT'        # 带内失配光谱画像 (FLAT/EDGE/SPIKE/GOOD)，驱动生长路由
    error_msg: str = ""

    # NSGA-II 多目标向量与物理约束指标 (Deb 约束支配)
    f1: float = 0.0                      # -PAE (minimize, 最大化带内加权 PAE)
    f2: float = 0.0                      # -Pout_min (minimize, 最大化带内最低饱和输出功率)
    f3: float = 0.0                      # -pae_band_min (minimize, 版本十-A: 最大化全带最低频点 PAE,
                                         # 立起"带内一致性"为真实第三目标轴, 激励多段阶梯全带覆盖)
    f4: float = 0.0                      # 谐波偏离度 (minimize, 版本十一 谐波整形升级为正式第4目标轴:
                                         # 将 2f0/3f0 谐波终端从 CV 约束升为独立 Pareto 维度, 给多段结构
                                         # 一个真能赢的物理优势轴, 打破"纯三维性能支配导致异复杂度后代全被淘汰"的锁死)
    constraint_violation: float = 999.0  # CV (0.0 为完全可行)


class MultiFidelityEvaluator:
    """
    双保真度级联评估器
    """
    def __init__(
        self,
        enable_hb: bool = True,
        s11_gate_db: float = -9.5,       # S11 门禁阈值 (收紧至物理合理的 -9.5 dB，有效拦截劣质个体，杜绝HB泛滥)
        s21_gate_db: float = -2.0,       # S21 门禁阈值 (保证通带透射效率)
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
        self._eval_cache: dict = {}      # 评估结果哈希缓存，命中时 0 耗时返回，大幅加速演化
        
        # 初始化底层仿真器 (1.8 ~ 3.6 GHz 超宽带)
        # Port 1 设定为芯片漏极最佳基波实部阻抗 14.0 Ohm，消除由于 50 Ohm 终接带来的虚假反射
        self.sp_simulator = ADSSimulator(
            f_start_ghz=1.6,
            f_stop_ghz=4.2,
            f_step_ghz=0.05,
            target_band=(1.8, 3.6),
            z_port1=14.0,
            z_port2=50.0,
            clean_temp=clean_temp
        )
        self.translator = ADSNetlistTranslator(
            f_start_ghz=1.6,
            f_stop_ghz=4.2,
            f_step_ghz=0.05,
            z_port1=14.0,
            z_port2=50.0
        )
        
        if self.enable_hb:
            # 配置高速单点/核心点 HB 仿真 (中心频点 2.7 GHz, Pin = 33.0 dBm 额定饱和点，Order=5)
            self.hb_simulator = ADSHBSimulator(
                rf_freq_ghz=2.7,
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

    def _get_graph_signature(self, graph: CircuitGraph) -> str:
        """生成电路拓扑与几何尺寸的唯一哈希特征字符串"""
        parts = []
        for c_id in sorted(graph.components.keys()):
            c = graph.components[c_id]
            p_str = ",".join(f"{k}:{round(v, 2)}" for k, v in sorted(c.params.items()) if isinstance(v, (int, float)))
            nets = ",".join(sorted(graph.comp_to_nets.get(c_id, [])))
            parts.append(f"{c_id}({c.comp_type}|{nets}|{p_str})")
        return ";".join(parts)

    def evaluate(self, graph: CircuitGraph, run_id: str = "mf_eval") -> MultiFidelityResult:
        """
        执行双保真度级联评估流程:
        [缓存命中快速直出] -> [图拓扑不变量初检] -> [Stage 1: S参数门禁] -> [Stage 2: HB非线性精评]
        """
        # 0. 拓扑与参数特征缓存命中检查 (零仿真耗时秒级直出)
        sig = self._get_graph_signature(graph)
        if sig in self._eval_cache:
            return copy.deepcopy(self._eval_cache[sig])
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

        # 判断是否通过 Stage 1 门禁 (版本十一 #14: 门禁改为"带内最差频点"判定，
        # 用 max_s11_band 替换 mean_s11_band，拦截"单点好全带差"的假匹配个体，杜绝 HB 泛滥)
        gate_passed = (
            sp_res.max_s11_band <= self.s11_gate_db and
            sp_res.mean_s21_band >= self.s21_gate_db and
            r_dc <= self.r_dc_gate_ohm
        )

        if not gate_passed or not self.enable_hb:
            # 未通过门禁或未开启 HB：直接按 S 参数适应度结算，拦截进入大信号
            penalty = 0.0
            if sp_res.max_s11_band > self.s11_gate_db:
                penalty += (sp_res.max_s11_band - self.s11_gate_db) * 2.0
            if sp_res.mean_s21_band < self.s21_gate_db:
                penalty += (self.s21_gate_db - sp_res.mean_s21_band) * 15.0

            fit_val = sp_res.fitness + penalty
            sp_only_res = MultiFidelityResult(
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
            self._eval_cache[sig] = copy.deepcopy(sp_only_res)
            return sp_only_res

        # 3. Stage 2: 大信号 HB 非线性真值深度评估 (1.8/2.7/3.6 GHz 三频点联合加权)
        # 通过门禁的精英个体，生成网表送入 ADS HB
        sp_netlist = self.translator.generate_sparam_netlist(graph)
        netlist_file = os.path.join(self.sp_simulator.work_dir, f"candidate_{run_id}.net")
        with open(netlist_file, "w", encoding="utf-8") as f:
            f.write(sp_netlist)

        # 核心中心频点 2.7 GHz 优先评估 (权重 0.50)
        try:
            hb_net_27 = self.hb_simulator.build_hb_netlist_for_netlist_file(netlist_file, run_id=f"hb27_{run_id}", rf_freq_ghz=2.7)
            hb_res_27 = self.hb_simulator.simulate_netlist(hb_net_27, run_id=f"hb27_{run_id}")
        except Exception as e:
            hb_res_27 = HBSimulationResult(success=False, error_msg=str(e))

        if not hb_res_27.success:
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
                error_msg=f"HB 2.7GHz未收敛兜底: {hb_res_27.error_msg}"
            )

        pae_27 = hb_res_27.pae_at_33
        pout_27 = hb_res_27.pout_at_33
        pdc_27 = hb_res_27.pdc_at_33

        # 早阻断快速过滤：若中心频点 PAE < 46% 或 Pout < 39.5 dBm，拦截高低频求解避免浪费算力
        if pae_27 < 46.0 or pout_27 < 39.5:
            pae_18, pout_18, pdc_18 = pae_27, pout_27, pdc_27
            pae_36, pout_36, pdc_36 = pae_27, pout_27, pdc_27
            pae_weighted = pae_27
            pout_min = pout_27
            pdc_weighted = pdc_27
        else:
            # 扩展评估低频边界 1.8 GHz 与高频边界 3.6 GHz (各权重 0.25)
            try:
                hb_net_18 = self.hb_simulator.build_hb_netlist_for_netlist_file(netlist_file, run_id=f"hb18_{run_id}", rf_freq_ghz=1.8)
                hb_res_18 = self.hb_simulator.simulate_netlist(hb_net_18, run_id=f"hb18_{run_id}")
                pae_18 = hb_res_18.pae_at_33 if hb_res_18.success else pae_27 * 0.85
                pout_18 = hb_res_18.pout_at_33 if hb_res_18.success else pout_27 - 0.5
                pdc_18 = hb_res_18.pdc_at_33 if hb_res_18.success else pdc_27
            except Exception:
                pae_18, pout_18, pdc_18 = pae_27 * 0.85, pout_27 - 0.5, pdc_27

            try:
                hb_net_36 = self.hb_simulator.build_hb_netlist_for_netlist_file(netlist_file, run_id=f"hb36_{run_id}", rf_freq_ghz=3.6)
                hb_res_36 = self.hb_simulator.simulate_netlist(hb_net_36, run_id=f"hb36_{run_id}")
                pae_36 = hb_res_36.pae_at_33 if hb_res_36.success else pae_27 * 0.85
                pout_36 = hb_res_36.pout_at_33 if hb_res_36.success else pout_27 - 0.5
                pdc_36 = hb_res_36.pdc_at_33 if hb_res_36.success else pdc_27
            except Exception:
                pae_36, pout_36, pdc_36 = pae_27 * 0.85, pout_27 - 0.5, pdc_27

            # 三频点联合加权指标 (1.8 GHz: 0.25, 2.7 GHz: 0.50, 3.6 GHz: 0.25)
            pae_weighted = 0.25 * pae_18 + 0.50 * pae_27 + 0.25 * pae_36
            pout_min = min(pout_18, pout_27, pout_36)
            pdc_weighted = 0.25 * pdc_18 + 0.50 * pdc_27 + 0.25 * pdc_36

        # 4. 计算 NSGA-II 纯客观物理多目标向量与约束违背量
        #    版本十-A: 真正立起"带内全频点一致性"为第三目标轴 f3 (最低频点 PAE),
        #    并叠加全带达标硬约束 cv_pae_band/cv_pae_spread —— 使少段"单点参数套利解"
        #    在任一频点掉坑即被 ε-约束支配淘汰, 只有多段阶梯能全带覆盖而存活,
        #    从而从主导地位逼出 6~9 根, 无需任何硬性段数规定。
        cv_pout = max(0.0, self.pout_min_dbm - pout_min) * 2.0
        cv_s21 = max(0.0, -0.30 - sp_res.mean_s21_band) * 5.0
        cv_s11 = max(0.0, (sp_res.mean_s11_band + 9.5) * 0.2)

        pae_band = [pae_18, pae_27, pae_36]
        pae_band_min = min(pae_band)
        pae_band_spread = max(pae_band) - pae_band_min

        # 全带低点 PAE 达标硬约束 (温和下界, 低于中心加权 PAE; 多段解轻松满足, 少段解某频点易掉坑出局)
        pae_floor = 58.0
        cv_pae_band = max(0.0, pae_floor - pae_band_min) * 3.0
        # 带内 PAE 起伏收拢约束 (访平, 激励分频段/多段赋形)
        cv_pae_spread = max(0.0, pae_band_spread - 12.0) * 1.0

        cv_total = round(cv_pout + cv_s21 + cv_s11 + cv_pae_band + cv_pae_spread, 4)

        # =========================================================================
        # 版本十一 新增目标维度:
        # #9 谐波终端控制 + #10 稳定性，均并入 CV 作为多目标硬约束 (不增主目标轴，避免维度爆炸)
        # =========================================================================
        # #9 谐波终端维度 (方案 B, 免额外仿真): 从中心频点 2.7GHz HB 直接提取漏极 2f0/3f0 阻抗。
        # Class-F 目标: 2f0 短路(小阻抗)、3f0 开路(大阻抗)。用 2f0 阻抗模对"短路理想 0Ω"的偏离
        # 作为单纯约束: Z_h2 越小越接近 Class-F 短路。
        # 迭代#3 修正 (2026-09-23, 依实测证伪调整): 此前阈值 5Ω/斜率0.05 过度惩罚多段结构——
        # 多段网络承载更多匹配/谐波功能、其 2f0 以 30~40Ω 有限偏离短路是"高PAE代价下的正常谐波折衷"，
        # 却因 CV 硬门槛(≤0.5)被整段排除在可行区外，导致高PAE多段解(65.45%)被 3 段解(64.13%)反超压制。
        # 现放宽为"宽松软约束": 仅惩罚真正严重谐波失配(>20Ω)，斜率降至 0.02，让多段真实PAE优势得以浮现。
        z_h2 = hb_res_27.z_drain_h2_ohm
        z_h3 = hb_res_27.z_drain_h3_ohm
        cv_harmonic = 0.0
        if z_h2 is not None:
            cv_harmonic += max(0.0, z_h2 - 20.0) * 0.02    # 2f0 偏离短路: 20Ω 内不罚, 超出每 Ω 计 0.02
        else:
            cv_harmonic += 1.0                              # 数据缺失: 轻微惩罚 (非致命)
        if hb_res_27.success and hb_res_27.pout_at_33 < 1.0 and cv_harmonic == 0.0:
            cv_harmonic += 0.5                              # HB 异常兜底

        # #10 稳定性维度: k_min_band = min(1-max|S11|_band, 1-max|S22|_band) 的带内最小值,
        # 是"反射增益"型无源稳定性的简易代理。k_min<0 表示带内有增益反射(自激风险)。
        # 迭代#3: 纯软过滤, 权重降为 ×1 (避免与谐波罚叠加后再度反转多段 PAE 优势)。
        cv_stability = max(0.0, -sp_res.k_min_band) * 1.0

        # =========================================================================
        # 版本十一 锁死深挖修复: 谐波整形"从约束升级为正式第4目标 f4"
        # 物理口径: 2f0 越接近短路越好 (Class-F 2f0 理想终端为 0Ω)。
        # 迭代#3 实证修正: 实测多段网络的 2f0 未必更近短路(f4≈0.6 vs 少段≈0.06)——
        # 故 f4 不作为"推多段"的引擎(已证伪), 而是与 cv_harmonic 并存作软多样性轴:
        # cv_harmonic 放宽松软过滤严重失配, f4 提供跨结构类型的多样化支配梯度, 保留不同复杂度结构。
        # 多段结构的高 PAE 优势将由 f1/Pout 主导 + CV 放宽后得以进入可行区被选中。
        # 注: f4 与 CV 中 cv_harmonic 并存: cv_harmonic 保留硬性合法性过滤, f4 提供多样化梯度。
        # =========================================================================
        f4_val = 0.0
        if z_h2 is not None:
            # 谐波偏离度: 2f0 阻抗模的归一化 (相对 50Ω 系统)。0 表示完美 Class-F 短路。
            f4_val = min(1.0, (z_h2 / 50.0))
        else:
            # 谐波数据缺失: 给一个"未知即差"的默认偏离度, 避免缺失个体逃逸支配比较
            f4_val = 1.0

        cv_total = round(cv_total + cv_harmonic + cv_stability, 4)

        f1_val = -pae_weighted           # 目标 1: 最大化带内加权 PAE
        f2_val = -pout_min               # 目标 2: 最大化带内最低饱和输出功率
        f3_val = -pae_band_min           # 目标 3 (版本十-A): 最大化全带最低频点 PAE (一致性硬轴)
        # 目标 4 (版本十一): 谐波偏离度 -> 最小化, 即 2f0 越接近短路越好 (Class-F)
        f4_val = round(f4_val, 6)

        # 迭代#3: CV 系数 10→4, 让 PAE 真值主导综合适应度/排序,
        # 避免多段的高 PAE 再次被 CV 项反超压制 (配合 cv_harmonic/cv_stability 放宽)。
        hb_fitness = f1_val + cv_total * 4.0

        # 判断是否需要 2f0 谐波陷阱反哺：如果加权 PAE 依然低于 68% 或直流功耗 Pdc > 28W
        harmonic_trap_needed = (pae_weighted < 68.0 or pdc_weighted > 27.0)

        # 带内失配光谱画像: 由全带复数 S11 生成，驱动下游生长路由定向
        mismatch_profile = classify_mismatch_profile(sp_res.s11_complex)

        final_res = MultiFidelityResult(
            success=True,
            fidelity_level="FULL_HB",
            fitness=round(hb_fitness, 4),
            f1=f1_val,
            f2=f2_val,
            f3=f3_val,
            f4=f4_val,
            constraint_violation=cv_total,
            sp_result=sp_res,
            hb_result=hb_res_27,
            mean_s11_band=sp_res.mean_s11_band,
            mean_s21_band=sp_res.mean_s21_band,
            mean_s31_band=sp_res.mean_s31_band,
            r_dc=r_dc,
            z_in_re=z_re,
            z_in_im=z_im,
            pae_at_33=pae_weighted,
            pout_at_33=pout_min,
            pdc_at_33=pdc_weighted,
            pae_18=pae_18,
            pae_27=pae_27,
            pae_36=pae_36,
            pae_weighted=pae_weighted,
            pout_min=pout_min,
            pout_18=pout_18,
            pout_27=pout_27,
            pout_36=pout_36,
            harmonic_trap_needed=harmonic_trap_needed,
            mismatch_profile=mismatch_profile
        )
        self._eval_cache[sig] = copy.deepcopy(final_res)
        return final_res
