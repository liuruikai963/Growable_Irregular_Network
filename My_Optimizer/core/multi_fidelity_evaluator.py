# -*- coding: utf-8 -*-
"""输出网络S参数诊断与配置全频点HB评价；结果按共同目标排序。"""

import os
import sys
import copy
import math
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
    pdc_max: float = 0.0
    pae_weighted: float = 0.0
    pae_avg: float = 0.0
    pae_band_min: float = 0.0
    pout_min: float = 0.0
    pae_list: List[float] = field(default_factory=list)
    pout_list: List[float] = field(default_factory=list)
    pdc_list: List[float] = field(default_factory=list)
    pin_selected_list: List[float] = field(default_factory=list)
    pin_accepted_list: List[float] = field(default_factory=list)
    freq_list: List[float] = field(default_factory=list)
    zh2_list: List[float] = field(default_factory=list)
    zh2_valid_list: List[bool] = field(default_factory=list)
    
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
    from board_geometry import validate_geometry
    try:
        validate_geometry(graph,'out')
    except ValueError as exc:
        return False,str(exc)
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
        s31_gate_db: float = -25.0,      # S31 偏置端口射频隔离度门禁阈值 (防射频漏电)
        r_dc_gate_ohm: float = 0.30,     # 直流电阻门禁阈值
        pae_target: float = 75.0,        # 目标 PAE (%)
        pout_min_dbm: Optional[float] = None, # 饱和输出功率达标线 (dBm, 动态联动 POUT_MIN_FLOOR)
        clean_temp: bool = True
    ):
        self.enable_hb = enable_hb
        self.s11_gate_db = s11_gate_db
        self.s21_gate_db = s21_gate_db
        self.s31_gate_db = s31_gate_db
        self.r_dc_gate_ohm = r_dc_gate_ohm
        self.pae_target = pae_target
        pout_floor_cfg = config.POUT_MIN_FLOOR
        self.pout_min_dbm = pout_min_dbm if pout_min_dbm is not None else pout_floor_cfg
        self.pin_dbm = config.PIN_DBM
        target_band = getattr(config, 'TARGET_BAND', (3.2, 4.3))
        f_min, f_max = float(target_band[0]), float(target_band[1])
        span = f_max - f_min
        self.hb_freqs = config.target_freqs()
        self.f_center = round(math.sqrt(f_min * f_max), 4)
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
                vds=config.VDS_VOLTAGE,vgs=config.VGS_VOLTAGE,
                pin_start=self.pin_dbm,
                pin_stop=self.pin_dbm,
                pin_step=1.0,
                hb_order=config.HB_ORDER,
                clean_temp=clean_temp
            )
        else:
            self.hb_simulator = None

    def evaluate(self, graph: CircuitGraph, run_id: str = "mf_eval", generation: int = 1, max_gen: int = 25) -> MultiFidelityResult:
        """
        执行双保真度级联评估流程:
        [缓存命中快速直出] -> [前置几何合法性瞬杀] -> [图拓扑不变量初检] -> [Stage 1: S参数门禁] -> [Stage 2: 三频点合并HB求解]
        """
        # 0. 拓扑与参数特征缓存命中检查 (零仿真耗时秒级直出)
        from network_contract import evaluation_key
        context=repr((self.enable_hb,self.hb_freqs,self.pin_dbm,self.pout_min_dbm,
                      self.sp_simulator.translator.z_port1 if hasattr(self.sp_simulator.translator,'z_port1') else 14.0))
        sig = evaluation_key(graph,'out',context)
        if sig in self._eval_cache:
            cached=copy.deepcopy(self._eval_cache[sig]);cached.hb_solver_calls=0
            return cached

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
            raise RuntimeError(f'{run_id}: ADS S参数失败，暂停: {sp_res.error_msg}')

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
            sp_res.max_s31_band <= self.s31_gate_db and
            r_dc <= self.r_dc_gate_ohm
        )

        if not self.enable_hb:
            # 未通过门禁或未开启 HB：直接按 S 参数适应度结算，拦截进入大信号
            penalty = 0.0
            if sp_res.max_s11_band > current_s11_gate:
                penalty += (sp_res.max_s11_band - current_s11_gate) * 2.0
            if sp_res.mean_s21_band < self.s21_gate_db:
                penalty += (self.s21_gate_db - sp_res.mean_s21_band) * 15.0
            if sp_res.max_s31_band > self.s31_gate_db:
                penalty += (sp_res.max_s31_band - self.s31_gate_db) * 5.0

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

        # Full configured frequency set; each solver failure aborts the run.
        sp_netlist = self.translator.generate_sparam_netlist(graph)
        netlist_file = os.path.join(self.sp_simulator.work_dir, f"candidate_{run_id}.net")
        with open(netlist_file, "w", encoding="utf-8") as f:
            f.write(sp_netlist)

        hb_point_results=[]
        for i,freq in enumerate(self.hb_freqs):
            run=f'hbmf_{run_id}_{i}'
            net=self.hb_simulator.build_hb_netlist_for_netlist_file(netlist_file,run,rf_freq_ghz=freq)
            point = self.hb_simulator.simulate_netlist(net,run)
            if not point.success:
                raise RuntimeError(f'{run}: ADS/HB失败，暂停: {point.error_msg}')
            hb_point_results.append(point)

        mid_idx = len(hb_point_results) // 2
        center_res = hb_point_results[mid_idx]
        paes = [r.pae_at_33 if r.success else 0.0 for r in hb_point_results]
        pouts = [r.pout_at_33 if r.success else -99.0 for r in hb_point_results]
        pdcs = [r.pdc_at_33 if r.success else 0.0 for r in hb_point_results]

        # 统一梯形带宽平均；pae_avg兼容字段使用同一口径。
        from network_contract import band_average
        fs=self.hb_freqs
        weights=[(fs[1]-fs[0])/(2*(fs[-1]-fs[0]))]+[(fs[i+1]-fs[i-1])/(2*(fs[-1]-fs[0])) for i in range(1,len(fs)-1)]+[(fs[-1]-fs[-2])/(2*(fs[-1]-fs[0]))]
        pae_weighted = sum(w * p for w, p in zip(weights, paes))
        pae_avg = band_average(self.hb_freqs,paes)
        pae_band_min = min(paes)
        pout_min = min(pouts) if pouts else -99.0
        pdc_weighted = sum(w * p for w, p in zip(weights, pdcs))

        # 5 频点 2f0 谐波阻抗提取
        zh2_vals = []
        zh2_valid = []
        for r in hb_point_results:
            z2 = getattr(r, 'z_drain_h2_ohm', None) if r.success else None
            is_valid = z2 is not None and math.isfinite(float(z2))
            zh2_valid.append(is_valid)
            zh2_vals.append(float(z2) if is_valid else 50.0)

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

        points={f:dict(pae=r.pae_at_33,pout=r.pout_at_33,pdc=r.pdc_at_33,
                       gain=r.gain_at_33,pin_accepted_w=r.pin_accepted_w[0],
                       pin_dbm=r.selected_pin) for f,r in zip(self.hb_freqs,hb_point_results)}
        from network_contract import hb_metrics,hb_objective
        metrics=hb_metrics(points,isolation={'out':sp_res.max_s31_band})
        import json
        from pathlib import Path
        from target_guard import region_distance
        target=json.loads(Path(__file__).with_name('broadband_zopt_trajectory.json').read_text(encoding='utf8'))
        if tuple(float(p['freq_ghz']) for p in target['trajectory'])!=tuple(self.hb_freqs):
            raise ValueError('负载区域目标频点与HB评价不一致')
        load_distances=[]
        for p,r in zip(target['trajectory'],hb_point_results):
            z=r.z_drain_f0_ohm
            load_distances.append(dict(freq_ghz=float(p['freq_ghz']),
                distance=region_distance(z,p['region']) if z is not None else None,
                z_actual=[float(z.real),float(z.imag)] if z is not None else None))
        metrics['load_region']=dict(reference_plane='device_drain',points=load_distances,
            max_distance=max((p['distance'] for p in load_distances if p['distance'] is not None),default=None))
        objective=hb_objective(metrics)
        cv_total=sum(objective['gaps'])
        f1_val,f2_val,f3_val,f4_val=-pae_weighted,-pout_min,-pae_band_min,zh2_weighted/50.0
        hb_fitness=objective['loss']
        harmonic_trap_needed = pae_weighted < config.CO_TUNE_TARGET_PAE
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
            fitness=hb_fitness,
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
            pdc_max=max(pdcs) if pdcs else 0.0,
            pae_weighted=pae_weighted,
            pae_avg=round(pae_avg, 3),
            pae_band_min=pae_band_min,
            pout_min=pout_min,
            harmonic_trap_needed=harmonic_trap_needed,
            mismatch_profile=mismatch_profile,
            z_drain_f0_by_freq=z_f0_by_freq,
            waveform_overlap=waveform_overlap,
            out_of_band_h2_ohm=out_of_band_h2,
            h2_at_fmax_soft_ohm=round(h2_at_fmax_soft if h2_at_fmax_soft is not None else 50.0, 4),
            pae_list=paes,
            pout_list=pouts,
            pdc_list=pdcs,
            pin_selected_list=[r.selected_pin for r in hb_point_results],
            pin_accepted_list=[r.pin_accepted_w[0] for r in hb_point_results],
            freq_list=list(self.hb_freqs),
            zh2_list=zh2_vals,
            zh2_valid_list=zh2_valid
        )
        final_res.hb_solver_calls=len(self.hb_freqs)
        final_res.hb_metrics=metrics
        final_res.evaluation_key=sig
        final_res.cache_context=context
        self._eval_cache[sig] = copy.deepcopy(final_res)
        return final_res
