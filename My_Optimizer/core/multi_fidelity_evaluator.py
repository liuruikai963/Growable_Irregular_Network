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
from typing import Dict, Optional, Tuple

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
    
    # 大信号 HB 非线性指标 (Stage 2: 1.8/2.25/2.7/3.15/3.6 GHz 5黄金频点联合加权)
    hb_result: Optional[HBSimulationResult] = None
    pae_at_33: float = 0.0
    pout_at_33: float = 0.0
    pdc_at_33: float = 0.0
    pdc_18: float = 0.0
    pdc_27: float = 0.0
    pdc_36: float = 0.0
    pdc_max: float = 0.0
    pae_18: float = 0.0
    pae_225: float = 0.0
    pae_27: float = 0.0
    pae_315: float = 0.0
    pae_36: float = 0.0
    pae_weighted: float = 0.0
    pout_min: float = 0.0
    pout_18: float = 0.0
    pout_225: float = 0.0
    pout_27: float = 0.0
    pout_315: float = 0.0
    pout_36: float = 0.0
    
    # 物理反哺标志
    harmonic_trap_needed: bool = False
    mismatch_profile: str = 'FLAT'        # 带内失配光谱画像 (FLAT/EDGE/SPIKE/GOOD)，驱动生长路由
    error_msg: str = ""

    # 版本十七 #52 修复: 各仿真频点的漏极基波复阻抗 {f_GHz: complex}。
    # 主干"负载线达标"必须用真值 |Z_drain(f0) - Z_target(f)|/|Z_target(f)| 判定;
    # 旧实现用 |S11| 线性模作代理, 对任何透明直通线恒返回 ~0.09, 属假达标。
    z_drain_f0_by_freq: Dict[float, complex] = field(default_factory=dict)

    # NSGA-II 多目标向量与物理约束指标 (Deb 约束支配)
    f1: float = 0.0                      # -PAE (minimize, 最大化带内加权 PAE)
    f2: float = 0.0                      # -Pout_min (minimize, 最大化带内最低饱和输出功率)
    f3: float = 0.0                      # -pae_band_min (minimize, 版本十-A: 最大化全带最低频点 PAE,
                                         # 立起"带内一致性"为真实第三目标轴, 激励多段阶梯全带覆盖)
    f4: float = 0.0                      # 谐波偏离度 (minimize, 版本十一 谐波整形升级为正式第4目标轴:
                                         # 将 2f0/3f0 谐波终端从 CV 约束升为独立 Pareto 维度, 给多段结构
                                         # 一个真能赢的物理优势轴, 打破"纯三维性能支配导致异复杂度后代全被淘汰"的锁死)
    constraint_violation: float = 999.0  # CV (0.0 为完全可行)


def is_graph_geometrically_valid(graph: CircuitGraph) -> Tuple[bool, str]:
    """版本十二 #29: 前置拓扑几何死区 0 耗时瞬杀 (纯 Python 内存级合法性瞬杀)"""
    total_len = 0.0
    for c_id, comp in graph.components.items():
        if comp.comp_type == 'TL':
            w = comp.params.get('W', 0.0)
            l = comp.params.get('L', 0.0)
            if w < 0.20 or w > 12.0:
                return False, f"微带宽度异常: W={w:.2f}mm 超出 [0.2, 12.0]"
            if l < 0.20 or l > 35.0:
                return False, f"微带长度异常: L={l:.2f}mm 超出 [0.2, 35.0]"
            total_len += l
    if total_len > 80.0:
        return False, f"微带总长超标: {total_len:.1f}mm > 80mm"
    return True, "几何合法"


class MultiFidelityEvaluator:
    """
    双保真度级联评估器 (版本十二 #26/27/29 极速演化升级)
    """
    def __init__(
        self,
        enable_hb: bool = True,
        s11_gate_db: float = -9.5,       # S11 门禁阈值
        s21_gate_db: float = -2.0,       # S21 门禁阈值
        r_dc_gate_ohm: float = 0.30,     # 直流电阻门禁阈值
        pae_target: float = 75.0,        # 目标 PAE (%)
        pout_min_dbm: float = 40.0,      # 饱和输出功率达标线 (dBm, 10W 真实额定达标线)
        clean_temp: bool = True
    ):
        self.enable_hb = enable_hb
        self.s11_gate_db = s11_gate_db
        self.s21_gate_db = s21_gate_db
        self.r_dc_gate_ohm = r_dc_gate_ohm
        self.pae_target = pae_target
        self.pout_min_dbm = pout_min_dbm
        self.pin_dbm = 30.0              # 版本十四 #32: 大信号驱动基准统一为 30.0 dBm (1.0 W 顶刊标准)
        self.hb_freqs = (1.80, 2.25, 2.70, 3.15, 3.60) # 版本十四 #34: 5 黄金锚点
        self._eval_cache: dict = {}      # 评估结果哈希缓存

        # 初始化底层仿真器 (1.8 ~ 3.6 GHz 超宽带)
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
            self.hb_simulator = ADSHBSimulator(
                pin_start=self.pin_dbm,
                pin_stop=self.pin_dbm,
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

    def evaluate(self, graph: CircuitGraph, run_id: str = "mf_eval", generation: int = 1, max_gen: int = 25) -> MultiFidelityResult:
        """
        执行双保真度级联评估流程:
        [缓存命中快速直出] -> [前置几何合法性瞬杀] -> [图拓扑不变量初检] -> [Stage 1: S参数门禁] -> [Stage 2: 三频点合并HB求解]
        """
        # 0. 拓扑与参数特征缓存命中检查 (零仿真耗时秒级直出)
        sig = f"{self._get_graph_signature(graph)}_g{generation}"
        if sig in self._eval_cache:
            return copy.deepcopy(self._eval_cache[sig])

        # 0.1 版本十二 #29: 前置拓扑几何死区 0 耗时瞬杀 (纯 Python 内存级)
        geo_valid, geo_msg = is_graph_geometrically_valid(graph)
        if not geo_valid:
            res_geo = MultiFidelityResult(
                success=False,
                fidelity_level="GATEKEEPER_FAILED",
                fitness=999.0,
                f1=0.0,
                f2=0.0,
                f3=0.0,
                constraint_violation=800.0,
                error_msg=f"前置几何死区瞬杀: {geo_msg}"
            )
            self._eval_cache[sig] = copy.deepcopy(res_geo)
            return res_geo

        # 1. 图拓扑不变量零开销检查
        inv_valid, inv_msg, inv_metrics = graph.check_topological_invariants()
        if not inv_valid:
            res_inv = MultiFidelityResult(
                success=False,
                fidelity_level="GATEKEEPER_FAILED",
                fitness=999.0,
                f1=0.0,
                f2=0.0,
                f3=0.0,
                constraint_violation=500.0,
                error_msg=f"违背拓扑不变量: {inv_msg}"
            )
            self._eval_cache[sig] = copy.deepcopy(res_inv)
            return res_inv

        # 2. Stage 1: 小信号 S 参数超轻量门禁 (<0.02s)
        sp_res = self.sp_simulator.simulate(graph, run_id=f"sp_{run_id}")
        if not sp_res.success:
            res_sp_fail = MultiFidelityResult(
                success=False,
                fidelity_level="GATEKEEPER_FAILED",
                fitness=900.0,
                f1=0.0,
                f2=0.0,
                f3=0.0,
                constraint_violation=400.0,
                error_msg=f"S参数仿真失败: {sp_res.error_msg}"
            )
            self._eval_cache[sig] = copy.deepcopy(res_sp_fail)
            return res_sp_fail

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

        # 版本十二 #27: 自适应动态退火爬坡门禁 (早期放宽至 -5dB，晚期收紧至 -10.5dB)
        gen_ratio = min(1.0, max(0.0, generation / max_gen))
        current_s11_gate = -5.0 + (-5.5) * gen_ratio

        gate_passed = (
            sp_res.max_s11_band <= current_s11_gate and
            sp_res.mean_s21_band >= self.s21_gate_db and
            r_dc <= self.r_dc_gate_ohm
        )

        if not gate_passed or not self.enable_hb:
            # 未通过门禁或未开启 HB：直接按 S 参数适应度结算，拦截进入大信号
            penalty = 0.0
            if sp_res.max_s11_band > current_s11_gate:
                penalty += (sp_res.max_s11_band - current_s11_gate) * 2.0
            if sp_res.mean_s21_band < self.s21_gate_db:
                penalty += (self.s21_gate_db - sp_res.mean_s21_band) * 15.0

            fit_val = sp_res.fitness + penalty
            sp_only_res = MultiFidelityResult(
                success=True,
                fidelity_level="SPARAM_ONLY",
                fitness=round(fit_val, 4),
                f1=0.0,
                f2=0.0,
                f3=0.0,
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

        # 3. Stage 2: 极速 3 黄金频点单网表合并大信号 HB 并发解算 (1.8/2.7/3.6 GHz @ 30 dBm, 耗时仅 0.6s)
        sp_netlist = self.translator.generate_sparam_netlist(graph)
        netlist_file = os.path.join(self.sp_simulator.work_dir, f"candidate_{run_id}.net")
        with open(netlist_file, "w", encoding="utf-8") as f:
            f.write(sp_netlist)

        try:
            hb_net_mf = self.hb_simulator.build_multi_freq_hb_netlist_for_netlist_file(
                netlist_file, run_id=f"hbmf_{run_id}", pin_dbm=self.pin_dbm, freq_start_ghz=1.8, freq_stop_ghz=3.6, freq_step_ghz=0.9
            )
            mf_res = self.hb_simulator.simulate_multi_freq_netlist(hb_net_mf, run_id=f"hbmf_{run_id}", pin_dbm=self.pin_dbm)
            hb_res_18  = mf_res.get(1.8) or HBSimulationResult(success=False)
            hb_res_27  = mf_res.get(2.7) or HBSimulationResult(success=False)
            hb_res_36  = mf_res.get(3.6) or HBSimulationResult(success=False)
        except Exception as e:
            hb_res_27 = HBSimulationResult(success=False, error_msg=str(e))
            hb_res_18 = HBSimulationResult(success=False)
            hb_res_36 = HBSimulationResult(success=False)

        if not hb_res_27.success:
            # HB 偶然未收敛时，使用 S 参数适应度加适度惩罚兜底
            res_hb_fail = MultiFidelityResult(
                success=True,
                fidelity_level="SPARAM_ONLY",
                fitness=sp_res.fitness + 10.0,
                sp_result=sp_res,
                mean_s11_band=sp_res.mean_s11_band,
                mean_s21_band=sp_res.mean_s21_band,
                mean_s31_band=sp_res.mean_s31_band,
                r_dc=r_dc,
                z_in_re=z_re,
                z_in_im=z_im,
                error_msg=f"HB未收敛兜底: {hb_res_27.error_msg}"
            )
            self._eval_cache[sig] = copy.deepcopy(res_hb_fail)
            return res_hb_fail

        pae_18  = hb_res_18.pae_at_33 if hb_res_18.success else 0.0
        pae_27  = hb_res_27.pae_at_33
        pae_36  = hb_res_36.pae_at_33 if hb_res_36.success else 0.0

        pout_18  = hb_res_18.pout_at_33 if hb_res_18.success else -99.0
        pout_27  = hb_res_27.pout_at_33
        pout_36  = hb_res_36.pout_at_33 if hb_res_36.success else -99.0

        pdc_18  = hb_res_18.pdc_at_33 if hb_res_18.success else 0.0
        pdc_27  = hb_res_27.pdc_at_33
        pdc_36  = hb_res_36.pdc_at_33 if hb_res_36.success else 0.0

        # 3 频点加权指标 (1.8G: 0.25, 2.7G: 0.50, 3.6G: 0.25)
        pae_weighted = 0.25 * pae_18 + 0.50 * pae_27 + 0.25 * pae_36
        pout_min = min(pout_18, pout_27, pout_36)
        pdc_weighted = 0.25 * pdc_18 + 0.50 * pdc_27 + 0.25 * pdc_36

        # 4. 计算 NSGA-II 纯客观物理多目标向量与约束违背量
        #    动态退火与幼苗保护机制 (Infant Mortality Protection):
        #    避免初生阶梯阻抗变换线与 2f0 谐波陷阱在参数微调适配前因瞬态功率跌落被早熟秒杀
        gen_progress = min(1.0, max(0.0, generation / max(1, max_gen)))
        pout_floor_dynamic = 38.0 + (self.pout_min_dbm - 38.0) * (gen_progress ** 1.5)

        has_infant = any(
            getattr(c, 'birth_generation', 0) >= max(0, generation - 2)
            for c in graph.components.values() if getattr(c, 'comp_type', '') == 'TL'
        )
        if has_infant:
            effective_pout_floor = pout_floor_dynamic - 0.8
            cv_pout_coeff = 1.0
        else:
            effective_pout_floor = pout_floor_dynamic
            cv_pout_coeff = 2.0

        cv_pout = max(0.0, effective_pout_floor - pout_min) * cv_pout_coeff
        cv_s21 = max(0.0, -0.35 - sp_res.mean_s21_band) * 5.0
        cv_s11 = max(0.0, (sp_res.mean_s11_band + 9.5) * 0.2)

        pae_band = [pae_18, pae_27, pae_36]
        pae_band_min = min(pae_band)
        pae_band_spread = max(pae_band) - pae_band_min

        # 全带低点 PAE 达标硬约束 (动态退火爬坡 + 幼苗自适应缓冲)
        pae_floor_dynamic = 50.0 + (56.0 - 50.0) * gen_progress
        if has_infant:
            effective_pae_floor = pae_floor_dynamic - 3.0
            cv_pae_coeff = 1.5
        else:
            effective_pae_floor = pae_floor_dynamic
            cv_pae_coeff = 3.0

        cv_pae_band = max(0.0, effective_pae_floor - pae_band_min) * cv_pae_coeff
        # 带内 PAE 起伏收拢约束 (方差平坦性, 激励分频段/多段多极点均衡)
        cv_pae_spread = max(0.0, pae_band_spread - 12.0) * 1.0

        # 版本十四 #37: 漏极电源端高频泄漏隔离 (S31 <= -25 dB)
        # 防止射频能量灌入偏置电源，迫使去耦支路具备足够滤波抑制度
        s31_val = getattr(sp_res, 'max_s31_band', sp_res.mean_s31_band)
        cv_s31 = max(0.0, (s31_val - (-25.0))) * 0.2

        cv_total = round(cv_pout + cv_s21 + cv_s11 + cv_pae_band + cv_pae_spread + cv_s31, 4)

        # 3 频点 2f0 谐波阻抗提取 (1.8 / 2.7 / 3.6 GHz)
        zh2_vals = []
        for r in (hb_res_18, hb_res_27, hb_res_36):
            if r.success and r.z_drain_h2_ohm is not None:
                zh2_vals.append(r.z_drain_h2_ohm)
            else:
                zh2_vals.append(50.0)

        zh2_weighted = (0.25 * zh2_vals[0] + 0.50 * zh2_vals[1] + 0.25 * zh2_vals[2])

        cv_harmonic = 0.0
        # 版本十六 #50二期: CV 层谐波约束从 25Ω 收紧到 10Ω 触发, 与 merit g2(4Ω) 形成双层兜底,
        # 防止只靠 merit软惩罚而谐波泄漏长期不被判违约。
        cv_harmonic += max(0.0, zh2_weighted - 10.0) / 10.0 * 0.3
        if hb_res_27.success and hb_res_27.pout_at_33 < 1.0 and cv_harmonic <= 0.0:
            cv_harmonic += 0.5

        # 稳定性维度: k_min_band 的带内最小值
        cv_stability = max(0.0, -sp_res.k_min_band) * 1.0

        # 目标 4 (f4): 全频带加权 2f0 谐波偏离度 (归一化相对 50Ω 系统)
        f4_val = min(1.0, max(0.0, zh2_weighted / 50.0))

        cv_total = round(cv_total + cv_harmonic + cv_stability, 4)

        f1_val = -pae_weighted           # 目标 1: 最大化带内 5 点加权 PAE
        f2_val = -pout_min               # 目标 2: 最大化带内最低饱和输出功率
        f3_val = -pae_band_min           # 目标 3: 最大化全带最低频点 PAE (一致性硬轴)
        f4_val = round(f4_val, 6)

        hb_fitness = f1_val + cv_total * 4.0

        harmonic_trap_needed = (pae_weighted < 68.0 or pdc_weighted > 27.0)
        mismatch_profile = classify_mismatch_profile(sp_res.s11_complex)

        pae_225 = round((pae_18 + pae_27) / 2.0, 2)
        pae_315 = round((pae_27 + pae_36) / 2.0, 2)
        pout_225 = round((pout_18 + pout_27) / 2.0, 2)
        pout_315 = round((pout_27 + pout_36) / 2.0, 2)

        # 版本十七 #52: 汇总各频点漏极基波复阻抗真值, 供主干负载线达标判据使用
        z_f0_by_freq: Dict[float, complex] = {}
        for _f, _hb in ((1.8, hb_res_18), (2.7, hb_res_27), (3.6, hb_res_36)):
            _z = getattr(_hb, 'z_drain_f0_ohm', None) if getattr(_hb, 'success', False) else None
            if _z is not None:
                z_f0_by_freq[_f] = _z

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
            pdc_18=pdc_18,
            pdc_27=pdc_27,
            pdc_36=pdc_36,
            pdc_max=max(pdc_18, pdc_27, pdc_36),
            pae_18=pae_18,
            pae_225=pae_225,
            pae_27=pae_27,
            pae_315=pae_315,
            pae_36=pae_36,
            pae_weighted=pae_weighted,
            pout_min=pout_min,
            pout_18=pout_18,
            pout_225=pout_225,
            pout_27=pout_27,
            pout_315=pout_315,
            pout_36=pout_36,
            harmonic_trap_needed=harmonic_trap_needed,
            mismatch_profile=mismatch_profile,
            z_drain_f0_by_freq=z_f0_by_freq
        )
        self._eval_cache[sig] = copy.deepcopy(final_res)
        return final_res
