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
from typing import Dict, Optional, Tuple, List, Any

from ads_simulator import ADSSimulator, SimulationResult
from ads_hb_simulator import ADSHBSimulator, HBSimulationResult
from circuit_graph import CircuitGraph
from ads_translator import ADSNetlistTranslator
from physics_guided_operators import classify_mismatch_profile
import config

if sys.stdout:
    try:
        sys.stdout.reconfigure(encoding='utf-8', errors='replace')
    except Exception:
        pass


# 动态频段门控: 谐波压制约束基于当前 config.TARGET_BAND 动态判定
def _get_band_f_max() -> float:
    return float(getattr(config, "TARGET_BAND", (3.2, 4.3))[1])


def h2_constraint_allowed(f0_ghz: float, f_max_ghz: Optional[float] = None) -> bool:
    """
    该基波频点是否允许对其 2f0 施加"压制/短路"约束。
    规则: 仅当 2f0 落在基波带之外 (2f0 > f_max) 才施加。
    """
    f_max = f_max_ghz if f_max_ghz is not None else _get_band_f_max()
    return 2.0 * f0_ghz > f_max + 1e-9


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
    pdc_225: float = 0.0
    pdc_27: float = 0.0
    pdc_315: float = 0.0
    pdc_36: float = 0.0
    pdc_max: float = 0.0
    pae_18: float = 0.0
    pae_225: float = 0.0
    pae_27: float = 0.0
    pae_315: float = 0.0
    pae_36: float = 0.0
    pae_weighted: float = 0.0
    pae_avg: float = 0.0
    pae_band_min: float = 0.0
    pout_min: float = 0.0
    pout_18: float = 0.0
    pout_225: float = 0.0
    pout_27: float = 0.0
    pout_315: float = 0.0
    pout_36: float = 0.0
    pae_list: List[float] = field(default_factory=list)
    pout_list: List[float] = field(default_factory=list)
    pdc_list: List[float] = field(default_factory=list)
    freq_list: List[float] = field(default_factory=list)
    
    # 物理反哺标志
    harmonic_trap_needed: bool = False
    mismatch_profile: str = 'FLAT'        # 带内失配光谱画像 (FLAT/EDGE/SPIKE/GOOD)，驱动生长路由
    error_msg: str = ""

    # 版本十七 #52 修复: 各仿真频点的漏极基波复阻抗 {f_GHz: complex}。
    # 主干"负载线达标"必须用真值 |Z_drain(f0) - Z_target(f)|/|Z_target(f)| 判定;
    # 旧实现用 |S11| 线性模作代理, 对任何透明直通线恒返回 ~0.09, 属假达标。
    z_drain_f0_by_freq: Dict[float, complex] = field(default_factory=dict)

    # 版本十八 #67: 漏极 V/I 时域波形归一化重叠面积 (3 点加权 0.25/0.50/0.25)。
    # 直接反映"波形整形是否真的发生", 替代已废的 Ropt 偏差生长引导信号。
    waveform_overlap: float = 0.5

    # 版本十八 #61: 带外 2f0 谐波抑制深度 (5.4 GHz 权重 0.60 + 7.2 GHz 权重 0.40)。
    # 频段门控: 1.8 GHz 的 2f0=3.6 GHz 落在基波带边界, 让位基波 (权重 0), 不参与统计。
    out_of_band_h2_ohm: float = 50.0

    # 版本十九 #71: 撞入基波带的那个 2f0 (本项目为 1.8GHz 的 3.6GHz) 的观测量。
    # 按 R2 降级为**电抗性软目标** (连续模式), 只记录不惩罚 —— 用于论文对照与趋势观察。
    h2_at_fmax_soft_ohm: float = 50.0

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
        pout_min_dbm: Optional[float] = None, # 饱和输出功率达标线 (dBm, 动态联动 POUT_MIN_FLOOR)
        clean_temp: bool = True
    ):
        self.enable_hb = enable_hb
        self.s11_gate_db = s11_gate_db
        self.s21_gate_db = s21_gate_db
        self.r_dc_gate_ohm = r_dc_gate_ohm
        self.pae_target = pae_target
        pout_floor_cfg = getattr(config, 'POUT_MIN_FLOOR', getattr(config, 'PIN_DBM', 27.0) + getattr(config, 'MIN_GAIN_REQUIRED_DB', 10.5))
        self.pout_min_dbm = pout_min_dbm if pout_min_dbm is not None else pout_floor_cfg
        self.pin_dbm = getattr(config, 'PIN_DBM', 27.0)
        target_band = getattr(config, 'TARGET_BAND', (3.2, 4.3))
        f_min, f_max = float(target_band[0]), float(target_band[1])
        span = f_max - f_min
        self.hb_freqs = (
            round(f_min, 4),
            round(f_min + 0.25 * span, 4),
            round((f_min + f_max) / 2.0, 4),
            round(f_min + 0.75 * span, 4),
            round(f_max, 4),
        )
        self.f_center = (f_min + f_max) / 2.0
        self._eval_cache: dict = {}      # 评估结果哈希缓存

        f_start = getattr(config, 'F_START', round(f_min - 0.2 * span, 2))
        f_stop = getattr(config, 'F_STOP', round(f_max + 0.2 * span, 2))
        f_step = getattr(config, 'F_STEP', 0.05)

        # 初始化底层仿真器 (动态频段参数驱动)
        self.sp_simulator = ADSSimulator(
            f_start_ghz=f_start,
            f_stop_ghz=f_stop,
            f_step_ghz=f_step,
            target_band=target_band,
            z_port1=14.0,
            z_port2=50.0,
            clean_temp=clean_temp
        )
        self.translator = ADSNetlistTranslator(
            f_start_ghz=f_start,
            f_stop_ghz=f_stop,
            f_step_ghz=f_step,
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

        f_start_hb = self.hb_freqs[0]
        f_stop_hb = self.hb_freqs[-1]
        f_step_hb = round((f_stop_hb - f_start_hb) / (len(self.hb_freqs) - 1), 4)

        try:
            hb_net_mf = self.hb_simulator.build_multi_freq_hb_netlist_for_netlist_file(
                netlist_file, run_id=f"hbmf_{run_id}", pin_dbm=self.pin_dbm,
                freq_start_ghz=f_start_hb, freq_stop_ghz=f_stop_hb, freq_step_ghz=f_step_hb
            )
            mf_res = self.hb_simulator.simulate_multi_freq_netlist(
                hb_net_mf, run_id=f"hbmf_{run_id}", pin_dbm=self.pin_dbm, freq_list=self.hb_freqs
            )
            hb_point_results = []
            for f in self.hb_freqs:
                matched = None
                for k, v in mf_res.items():
                    if abs(k - f) < 0.02:
                        matched = v
                        break
                hb_point_results.append(matched if (matched and matched.success) else HBSimulationResult(success=False))
        except Exception as e:
            hb_point_results = [HBSimulationResult(success=False, error_msg=str(e))] * len(self.hb_freqs)

        mid_idx = len(hb_point_results) // 2
        center_res = hb_point_results[mid_idx]
        if not center_res.success:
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
                error_msg=f"HB未收敛兜底: {center_res.error_msg}"
            )
            self._eval_cache[sig] = copy.deepcopy(res_hb_fail)
            return res_hb_fail

        paes = [r.pae_at_33 if r.success else 0.0 for r in hb_point_results]
        pouts = [r.pout_at_33 if r.success else -99.0 for r in hb_point_results]
        pdcs = [r.pdc_at_33 if r.success else 0.0 for r in hb_point_results]

        pae_18 = paes[0] if len(paes) > 0 else 0.0
        pae_225 = paes[1] if len(paes) > 1 else 0.0
        pae_27 = paes[2] if len(paes) > 2 else 0.0
        pae_315 = paes[3] if len(paes) > 3 else 0.0
        pae_36 = paes[4] if len(paes) > 4 else 0.0

        pout_18 = pouts[0] if len(pouts) > 0 else -99.0
        pout_225 = pouts[1] if len(pouts) > 1 else -99.0
        pout_27 = pouts[2] if len(pouts) > 2 else -99.0
        pout_315 = pouts[3] if len(pouts) > 3 else -99.0
        pout_36 = pouts[4] if len(pouts) > 4 else -99.0

        pdc_18 = pdcs[0] if len(pdcs) > 0 else 0.0
        pdc_225 = pdcs[1] if len(pdcs) > 1 else 0.0
        pdc_27 = pdcs[2] if len(pdcs) > 2 else 0.0
        pdc_315 = pdcs[3] if len(pdcs) > 3 else 0.0
        pdc_36 = pdcs[4] if len(pdcs) > 4 else 0.0

        # 5 频点加权与算术平均指标 (优化过程保持加权驱动，汇报统计提供客观平均)
        weights = [0.15, 0.20, 0.30, 0.20, 0.15]
        pae_weighted = sum(w * p for w, p in zip(weights, paes))
        pae_avg = sum(paes) / len(paes) if paes else 0.0
        pout_min = min(pouts)
        pdc_weighted = sum(w * p for w, p in zip(weights, pdcs))

        # 4. 计算 NSGA-II 纯客观物理多目标向量与约束违背量
        #    动态退火与幼苗保护机制 (Infant Mortality Protection):
        #    避免初生阶梯阻抗变换线与 2f0 谐波陷阱在参数微调适配前因瞬态功率跌落被早熟秒杀
        gen_progress = min(1.0, max(0.0, generation / max(1, max_gen)))
        pout_base = self.pout_min_dbm - 2.5
        pout_floor_dynamic = pout_base + 2.5 * (gen_progress ** 1.5)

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

        pae_band = paes
        pae_band_min = min(pae_band)
        pae_band_spread = max(pae_band) - pae_band_min

        # 全带低点 PAE 达标硬约束 (动态退火爬坡 + 幼苗自适应缓冲，底线 45.0%)
        pae_floor_dynamic = 42.0 + (45.0 - 42.0) * gen_progress
        if has_infant:
            effective_pae_floor = pae_floor_dynamic - 3.0
            cv_pae_coeff = 1.5
        else:
            effective_pae_floor = pae_floor_dynamic
            cv_pae_coeff = 3.0

        cv_pae_band = max(0.0, effective_pae_floor - pae_band_min) * cv_pae_coeff
        # 带内 PAE 起伏收拢约束 (放宽至 20.0%, 拒绝削峰填谷伪平坦)
        cv_pae_spread = max(0.0, pae_band_spread - 20.0) * 1.0

        # 版本十四 #37: 漏极电源端高频泄漏隔离 (S31 <= -25 dB)
        # 防止射频能量灌入偏置电源，迫使去耦支路具备足够滤波抑制度
        s31_val = getattr(sp_res, 'max_s31_band', sp_res.mean_s31_band)
        cv_s31 = max(0.0, (s31_val - (-25.0))) * 0.2

        cv_total = round(cv_pout + cv_s21 + cv_s11 + cv_pae_band + cv_pae_spread + cv_s31, 4)

        # 5 频点 2f0 谐波阻抗提取
        zh2_vals = []
        for r in hb_point_results:
            if r.success and r.z_drain_h2_ohm is not None:
                zh2_vals.append(r.z_drain_h2_ohm)
            else:
                zh2_vals.append(50.0)

        zh2_weighted = sum(w * z for w, z in zip(weights, zh2_vals))

        # 漏极 V/I 波形重叠面积
        ov_vals = []
        for r in hb_point_results:
            ov = getattr(r, 'waveform_overlap', None) if getattr(r, 'success', False) else None
            ov_vals.append(ov if ov is not None else 0.5)
        waveform_overlap = round(sum(w * ov for w, ov in zip(weights, ov_vals)), 6)

        # 带外 2f0 抑制深度 (动态频段门控)
        f_max_band = self.hb_freqs[-1]
        out_of_band_pts = []
        for f, r in zip(self.hb_freqs, hb_point_results):
            if 2.0 * f > f_max_band:
                zh2 = getattr(r, 'z_drain_h2_ohm', None) if r.success else None
                out_of_band_pts.append(zh2 if zh2 is not None else 50.0)

        if out_of_band_pts:
            out_of_band_h2 = round(sum(out_of_band_pts) / len(out_of_band_pts), 4)
        else:
            out_of_band_h2 = 50.0
        h2_at_fmax_soft = getattr(hb_point_results[0], 'z_drain_h2_ohm', 50.0) if hb_point_results[0].success else 50.0

        # ============================================================
        # 版本十九: 谐波约束从"单点短路硬档位"改为"分布压制达标 + 波形整形协同"。
        # 人工经验: 低频 2f0 由偏置多节扼流器/主干低通分布压制(接受~10Ω, 非<4Ω),
        # 不靠单根支节硬短路(那会崩基波负载线)。故:
        #   1) 带外 2f0 目标放宽到 <10Ω (不再逼到 <4Ω 的死路档位);
        #   2) 波形重叠作为独立协同判据: 谐波压制必须换来波形整形(重叠↓), 而非压崩基波;
        #   3) 波形重叠恶化超过阈值即记违约, 防止"压谐波=牺牲基波"的伪优化。
        # ============================================================
        H2_VIABLE_OHM = 10.0          # 带外 2f0 分布压制达标线 (Ω)
        WAVEFORM_VIABLE = 0.185       # 波形重叠上限 (超过即视为波形整形失败/基波被压崩)
        cv_harmonic = 0.0
        if out_of_band_h2 > H2_VIABLE_OHM:
            # 达标线之上按残留深度稀疏惩罚 (从 20Ω 起每超 10Ω 记 0.15)
            cv_harmonic += min(1.5, (out_of_band_h2 - H2_VIABLE_OHM) / 10.0) * 0.15
        # 波形重叠协同违约: 重叠过大说明 v/i 同相度差 → 效率上限被结构锁死
        if waveform_overlap > WAVEFORM_VIABLE:
            cv_harmonic += (waveform_overlap - WAVEFORM_VIABLE) * 2.0
        if center_res.success and center_res.pout_at_33 < 1.0 and cv_harmonic <= 0.0:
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

        # 汇总各频点漏极基波复阻抗真值, 供主干负载线达标判据使用 (动态适配任意频段)
        z_f0_by_freq: Dict[float, complex] = {}
        for _f, _hb in zip(self.hb_freqs, hb_point_results):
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
            hb_result=center_res,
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
            pdc_225=pdc_225,
            pdc_27=pdc_27,
            pdc_315=pdc_315,
            pdc_36=pdc_36,
            pdc_max=max(pdc_18, pdc_225, pdc_27, pdc_315, pdc_36),
            pae_18=pae_18,
            pae_225=pae_225,
            pae_27=pae_27,
            pae_315=pae_315,
            pae_36=pae_36,
            pae_weighted=pae_weighted,
            pae_avg=round(pae_avg, 3),
            pae_band_min=pae_band_min,
            pout_min=pout_min,
            pout_18=pout_18,
            pout_225=pout_225,
            pout_27=pout_27,
            pout_315=pout_315,
            pout_36=pout_36,
            harmonic_trap_needed=harmonic_trap_needed,
            mismatch_profile=mismatch_profile,
            z_drain_f0_by_freq=z_f0_by_freq,
            waveform_overlap=waveform_overlap,
            out_of_band_h2_ohm=out_of_band_h2,
            h2_at_fmax_soft_ohm=round(h2_at_fmax_soft if h2_at_fmax_soft is not None else 50.0, 4),
            pae_list=paes,
            pout_list=pouts,
            pdc_list=pdcs,
            freq_list=list(self.hb_freqs)
        )
        self._eval_cache[sig] = copy.deepcopy(final_res)
        return final_res
