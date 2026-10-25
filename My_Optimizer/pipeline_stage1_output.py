# -*- coding: utf-8 -*-
"""阶段一：单主干起步、偏置/支节/主干生长，末端一轮独立W/L真实HB微调。"""

import os
import sys
import copy
import time
import json
import math
from datetime import datetime
from typing import Dict, List, Optional, Tuple

CURRENT_DIR = os.path.dirname(os.path.abspath(__file__))
CORE_DIR = os.path.join(CURRENT_DIR, "core")
TOOLS_DIR = os.path.join(CURRENT_DIR, "tools")
EM_DIR = os.path.join(CURRENT_DIR, "em_fullwave")
for _p in (CORE_DIR, TOOLS_DIR, EM_DIR):
    if _p not in sys.path:
        sys.path.insert(0, _p)

from circuit_graph import CircuitGraph, create_3port_skeleton
from multi_fidelity_evaluator import MultiFidelityEvaluator, MultiFidelityResult
from lamarckian_tuner import lamarckian_refine
from network_contract import hb_objective, hb_better, evaluation_record
from physics_guided_operators import (
    op_grow_bias_lowpass_section,
    op_grow_decoupled_forward_q_contour,
    op_grow_forward_q_contour,
    op_mount_stepped_harmonic_stub,
    grow_bias_choke,
    grow_trunk_step,
    mount_harmonic_stub,
)
from license_manager import ensure_license
from version_manager import resolve_version_and_timestamp, inject_netlist_header, atomic_write_json
import config

if sys.stdout:
    try:
        sys.stdout.reconfigure(encoding='utf-8', errors='replace', line_buffering=True)
    except Exception:
        pass


# ============================================================
# 算法全局常量
# ============================================================
BASELINE_PAE_AVG = 58.72     # 真实双网基线 (带内加权平均 PAE)
BASELINE_PAE_MIN = 53.68     # 真实双网基线 (带内最低 PAE)
OBJ_KEYS = ("f1", "f2", "f3", "f4", "f5")


def _operating_point_text() -> str:
    """提取当前 config 的关键工作点描述，作为出图/网表元数据"""
    try:
        f_min, f_max = config.TARGET_BAND
        return (f"Pin={getattr(config, 'PIN_DBM', 30.0):.1f}dBm, "
                f"VDS={getattr(config, 'VDS_VOLTAGE', 28.0):.1f}V, "
                f"VGS={getattr(config, 'VGS_VOLTAGE', -2.7):.1f}V, "
                f"Band={f_min:.1f}-{f_max:.1f}GHz")
    except Exception:
        band = getattr(config, 'TARGET_BAND', (3.2, 4.3))
        return f"Pin=30.0dBm, VDS=28.0V, VGS=-2.7V, Band={band[0]:.1f}-{band[1]:.1f}GHz"


# 全局自适应设计目标字典
ADAPTIVE_DESIGN_TARGETS: Dict[str, float] = {}


def derive_adaptive_design_targets(traj, target_band):
    """Measured load-pull reference, not a physical efficiency bound."""
    from network_contract import band_average
    ordered=sorted(traj,key=lambda p:float(p['freq_ghz']))
    return dict(mean_pae_lp=band_average([float(p['freq_ghz']) for p in ordered],
                    [float(p['pae_percent']) for p in ordered]),
                min_pae_lp=min(float(p['pae_percent']) for p in ordered),
                pae_target=config.CO_TUNE_TARGET_PAE,pae_floor=config.HB_PAE_MIN_PERCENT,
                pout_target=config.POUT_MIN_FLOOR,
                h2_max_ohm=config.TARGET_H2_MAX_OHM,waveform_overlap=config.TARGET_WAVEFORM_OVERLAP)


def compute_aggregate_loss(cand):
    metrics=getattr(cand.result,'hb_metrics',None)
    if metrics is None:
        metrics=dict(pae_mean=cand.pae_weighted,pae_min=cand.pae_band_min,
                     pout_min=cand.result.pout_min)
    return hb_objective(metrics)['loss']


class OutputCandidate:
    """确定性自生长电路个体"""
    def __init__(self, graph: CircuitGraph, origin_action: str = "Init", lineage: str = "Det"):
        self.graph = graph
        self.origin_action = origin_action
        self.lineage = lineage
        self.result: Optional[MultiFidelityResult] = None
        self.obj: Dict[str, float] = {k: 999.0 for k in OBJ_KEYS}
        self.pae_weighted: float = 0.0
        self.pae_band_min: float = 0.0
        self.aggregate_loss: float = 999.0
        self.trunk_tl_count: int = 0
        self._evaluated = False

    @property
    def sig(self) -> str:
        return self.graph.get_topology_signature()

    def evaluate(self, evaluator: MultiFidelityEvaluator, run_id: str, gen: int):
        self.trunk_tl_count = _count_trunk_tls(self.graph)
        res = evaluator.evaluate(self.graph, run_id=run_id, generation=gen, max_gen=10)
        if not res.success or res.fidelity_level!='FULL_HB':
            raise RuntimeError(f'{run_id}: 输出候选无有效完整HB: {res.error_msg}')
        self.result = res
        self._evaluated = True

        pae_w = getattr(res, 'pae_weighted', 0.0)
        pae_avg = getattr(res, 'pae_avg', pae_w)
        pae_min = getattr(res, 'pae_band_min', 0.0)
        pout_min = getattr(res, 'pout_min', 0.0)
        waveform_overlap = getattr(res, 'waveform_overlap', 0.5)
        out_of_band_h2 = getattr(res, 'out_of_band_h2_ohm', 50.0)

        self.pae_weighted = pae_w
        self.pae_avg = pae_avg
        self.pae_band_min = pae_min
        self.obj = {
            "f1": -float(pae_w),
            "f2": -float(pae_min),
            "f3": float(waveform_overlap),
            "f4": float(out_of_band_h2),
            "f5": -float(pout_min),
        }
        self.aggregate_loss = compute_aggregate_loss(self)
        m=res.hb_metrics
        print(f"  [输出HB/理想输入] {run_id} TL={sum(c.comp_type=='TL' for c in self.graph.components.values())} "
              f"平均PAE={m['pae_mean']:.3f}% 最低PAE={m['pae_min']:.3f}% "
              f"最低Pout={m['pout_min']:.3f}dBm 实际整机S11=N/A "
              f"负载区域误差={m.get('load_region',{}).get('max_distance')}",flush=True)


def _count_trunk_tls(graph: CircuitGraph) -> int:
    cnt = 0
    for cid, c in graph.components.items():
        if c and c.comp_type in ("TL", "CSTL"):
            low = cid.lower()
            if any(k in low for k in ("main", "pre", "ser", "step", "fwd", "back", "bridge")) and not any(k in low for k in ("stub", "trap", "bias", "choke")):
                cnt += 1
    return cnt



# ============================================================
# 势能场驱动的二部电路图自适应重写引擎 (GraphGrowthEngine)
# 严格遵循六大顶层抽象准则与马尾辫工程哲学:
# 1. 动宾短语学术规范: grow_bias_choke, grow_trunk_step, mount_harmonic_stub, lamarckian_refine
# 2. 势能极小化循环: while potential > TOL and iter < MAX_ITER
# 3. 底层微波物理 100% 保真，零多余抽象
# ============================================================
class GraphGrowthEngine:
    """微波物理势能场驱动的二部电路图自适应重写引擎 (Layer I: Output Graph Synthesis)"""

    def __init__(self, evaluator: MultiFidelityEvaluator, v_str: str, v_lbl: str, timestamp: str):
        self.evaluator = evaluator
        self.v_str = v_str
        self.v_lbl = v_lbl
        self.timestamp = timestamp
        band = getattr(config, "TARGET_BAND", (1.8, 3.6))
        self.f_center = math.sqrt(band[0] * band[1])

    def eval_potential(self, cand: OutputCandidate) -> float:
        """微波物理特征残差势能范数评估 ||Φ(G)||"""
        return cand.aggregate_loss

    def evolve(self) -> Tuple[OutputCandidate, List[OutputCandidate]]:
        """执行势能驱动的自适应图重写循环"""
        history: List[OutputCandidate] = []

        print("\n" + "=" * 84)
        print("  >>> [Layer I: Output Graph Synthesis] 启动微波势能驱动二部电路图自适应重写引擎")
        print("=" * 84)

        # 1. 初始脚手架 (Scaffold): 最简 1 根单主干物理骨架 (1 主干 + 1 偏置, 2 TL)
        print("\n[Gen 0: Scaffold] 初始化无向二部图最简物理骨架...")
        g0 = create_3port_skeleton()
        cur_cand = OutputCandidate(g0, origin_action="极简初始物理骨架", lineage="Det_potential_growth")
        cur_cand.evaluate(self.evaluator, run_id=f"{self.v_str}_s0", gen=0)
        history.append(cur_cand)
        print(f"  初始骨架实测: 主干TL={cur_cand.trunk_tl_count} 总TL={g0.get_component_count()} | "
              f"Potential={cur_cand.aggregate_loss:.4f} | 平均PAE={cur_cand.pae_weighted:.2f}% (最低 {cur_cand.pae_band_min:.2f}%) | "
              f"波形重叠={getattr(cur_cand.result, 'waveform_overlap', 0.5):.4f} | "
              f"带外2f0={getattr(cur_cand.result, 'out_of_band_h2_ohm', 50.0):.1f}Ω")

        # 2. 偏置直流低通扼流子图产生式 (r_choke)
        print("\n[Gen 1: r_choke] 规则应用: grow_bias_choke() 直流低通扼流子图生长...")
        g1 = cur_cand.graph.clone()
        ok_b, msg_b = grow_bias_choke(g1, generation=1, freq_ghz=self.f_center)
        if not ok_b:
            raise RuntimeError(f"[势能门禁] 偏置低通扼流规则应用失败: {msg_b}")
        cand_b = OutputCandidate(g1, origin_action=f"偏置扼流生长[{msg_b}]", lineage="Det_potential_growth")
        cand_b.evaluate(self.evaluator, run_id=f"{self.v_str}_s1", gen=1)
        cur_cand = cand_b
        history.append(cur_cand)
        sp_res1 = cur_cand.result.sp_result
        s31_val1 = getattr(sp_res1, 'max_s31_band', -25.0) if sp_res1 else -25.0
        print(f"  偏置扼流生长完成: {msg_b} | 带内最高 S31={s31_val1:.2f}dB | Potential={cur_cand.aggregate_loss:.4f} | "
              f"平均PAE={cur_cand.pae_weighted:.2f}% (最低 {cur_cand.pae_band_min:.2f}%)")
        if s31_val1 > -20.0:
            print(f"  [警告] 偏置扼流带内最高 S31={s31_val1:.2f}dB 隔离度未达最佳门槛 (-25dB)，需拉马克微调吸收")

        # 3. 前置两阶梯主干生长产生式 (r_cascade 前置: 定位至二次谐波端面)
        print("\n[Gen 2: r_cascade] 规则应用: grow_trunk_step() 前置阶梯主干生长 (定位至二次谐波端面)...")
        g2 = cur_cand.graph.clone()
        ok_t1, msg_t1 = grow_trunk_step(g2, generation=2, freq_ghz=self.f_center)
        if not ok_t1:
            raise RuntimeError(f"[势能门禁] 黄金解耦主干生长失败: {msg_t1}")
        cand_t1 = OutputCandidate(g2, origin_action=f"解耦主干生长[{msg_t1}]", lineage="Det_potential_growth")
        cand_t1.evaluate(self.evaluator, run_id=f"{self.v_str}_s2", gen=2)
        cur_cand = cand_t1
        history.append(cur_cand)
        print(f"  前置两阶梯主干展开完成: {msg_t1} | 主干TL={cur_cand.trunk_tl_count} 总TL={g2.get_component_count()} | "
              f"Potential={cur_cand.aggregate_loss:.4f} | 平均PAE={cur_cand.pae_weighted:.2f}% (最低 {cur_cand.pae_band_min:.2f}%)")

        # 4. 全自适应谐波支节端面生长产生式 (r_graft)
        print("\n[Gen 3: r_graft] 规则应用: mount_harmonic_stub() 全频段自适应 SIR 谐波支节端面生长与导纳吸收...")
        g3 = cur_cand.graph.clone()
        ok_h, msg_h = mount_harmonic_stub(g3, generation=3, freq_ghz=self.f_center)
        if not ok_h:
            raise RuntimeError(f"[势能门禁] 谐波支节嫁接失败: {msg_h}")
        cand_h = OutputCandidate(g3, origin_action=f"谐波支节嫁接[{msg_h}]", lineage="Det_potential_growth")
        cand_h.evaluate(self.evaluator, run_id=f"{self.v_str}_s3", gen=3)
        cur_cand = cand_h
        history.append(cur_cand)
        h2_val3 = getattr(cur_cand.result, 'out_of_band_h2_ohm', 50.0)
        print(f"  谐波支节嫁接完成: {msg_h} | 带外2f0={h2_val3:.1f}Ω | 总TL={g3.get_component_count()} | "
              f"Potential={cur_cand.aggregate_loss:.4f} | 平均PAE={cur_cand.pae_weighted:.2f}% (最低 {cur_cand.pae_band_min:.2f}%)")

        # 5. 后级主干向 50Ω 闭合顺延产生式 (r_cascade 后级)
        print("\n[Gen 4: r_cascade] 规则应用: op_grow_forward_q_contour() 后级主干自由 SRFT 阶梯自适应生长闭合至 50Ω...")
        current_trunk = _count_trunk_tls(cur_cand.graph)
        best_cand_s4 = cur_cand
        g4_best = cur_cand.graph.clone()
        w_g3_first = g3.components['TL_main'].params['W']
        l_g3_first = g3.components['TL_main'].params['L']
        max_trunk_sections = getattr(config, "MAX_TRUNK_SECTIONS", 4)
        g_curr = cur_cand.graph.clone()
        for sec_idx in range(current_trunk + 1, max_trunk_sections + 1):
            ok_t2, m_t = op_grow_forward_q_contour(g_curr, generation=4, target_n_sections=sec_idx, freq_ghz=self.f_center)
            if not ok_t2:
                continue
            # 硬性静态断言守卫 (Fixed Pre-Stage Protection): 确保首节解耦微带绝对未被覆写！
            w_curr_first = g_curr.components['TL_main'].params['W']
            l_curr_first = g_curr.components['TL_main'].params['L']
            assert abs(w_curr_first - w_g3_first) < 1e-6 and abs(l_curr_first - l_g3_first) < 1e-6, (
                f"[输出断层防御触发] TL_main 尺寸被覆写！G3=(W{w_g3_first}, L{l_g3_first}) vs 当前=(W{w_curr_first}, L{l_curr_first})"
            )
            cand_trial = OutputCandidate(g_curr.clone(), origin_action=f"主干深化第{sec_idx}节[{m_t}]", lineage="Det_potential_growth")
            cand_trial.evaluate(self.evaluator, run_id=f"{self.v_str}_s4_sec{sec_idx}", gen=4)
            history.append(cand_trial)
            print(f"    - 候选阶梯 {sec_idx}: Potential={cand_trial.aggregate_loss:.4f} | 平均PAE={cand_trial.pae_weighted:.2f}% (最低 {cand_trial.pae_band_min:.2f}%)")
            if hb_better(cand_trial.result.hb_metrics,best_cand_s4.result.hb_metrics):
                best_cand_s4 = cand_trial
                g4_best = cand_trial.graph.clone()

        cur_cand = best_cand_s4
        history.append(cur_cand)
        print(f"  后级主干顺延完成: {cur_cand.origin_action} | 主干TL={cur_cand.trunk_tl_count} 总TL={g4_best.get_component_count()} | "
              f"Potential={cur_cand.aggregate_loss:.4f} | 平均PAE={cur_cand.pae_weighted:.2f}% (最低 {cur_cand.pae_band_min:.2f}%)")
        # Fixed terminal budget; reuse the selected growth candidate's exact HB.
        print("\n[Gen 5: r_tune] 全网独立W/L末端HB微调：固定1轮")
        g5,best_result,tuning_report=lamarckian_refine(
            cur_cand.graph,lambda graph,run:self.evaluator.evaluate(graph,run_id=run,generation=4,max_gen=10),
            cur_cand.result,role='out',run_id=f'{self.v_str}_terminal')
        champion=OutputCandidate(g5,origin_action='末端真实HB微调1轮',lineage=cur_cand.lineage)
        # Evaluator cache returns the accepted result; no duplicate HB solve.
        champion.evaluate(self.evaluator,run_id=f'{self.v_str}_final',gen=4)
        champion.tuning_report=tuning_report
        history.append(champion)
        print(f"  高精调谐收敛: Potential={champion.aggregate_loss:.4f} | 平均PAE={champion.pae_weighted:.2f}% (最低 {champion.pae_band_min:.2f}%) | "
              f"Pout_min={getattr(champion.result, 'pout_min', 0.0):.2f}dBm | "
              f"波形重叠={getattr(champion.result, 'waveform_overlap', 0.5):.4f} | "
              f"带外2f0={getattr(champion.result, 'out_of_band_h2_ohm', 50.0):.1f}Ω | "
              f"微带规模={sum(c.comp_type=='TL' for c in champion.graph.components.values())} 根 [主干 {champion.trunk_tl_count}]")

        print(f"\n  ★ [Layer I: Output Graph Synthesis] 优胜个体: {champion.origin_action} | "
              f"Potential={champion.aggregate_loss:.4f} | 平均PAE={champion.pae_weighted:.2f}%")
        return champion, history


def run_track_sis_interleaved(
    track_dir: str,
    evaluator: MultiFidelityEvaluator,
    v_str: str,
    v_lbl: str,
    timestamp: str
) -> Tuple[OutputCandidate, List[OutputCandidate]]:
    """向后兼容层: 封装调用 GraphGrowthEngine"""
    os.makedirs(track_dir, exist_ok=True)
    engine = GraphGrowthEngine(evaluator, v_str, v_lbl, timestamp)
    return engine.evolve()


# ============================================================
# 主执行入口: run_output_evolution
# ============================================================
def run_output_evolution(
    max_gens: int = 10,
    out_dir: Optional[str] = None,
    version: Optional[str] = None
) -> CircuitGraph:
    """
    可生长三端口输出网络自适应物理确定性自生长主入口。
    默认输出路径锁定为 results/01_output_network/，自动自增版本号与时间戳并原子化就地覆盖。
    采用全局最优基准: 阶梯阻抗单支节 SIS 阶段穿插共生自适应演化架构。
    """
    if out_dir is None:
        out_dir = os.path.join(CURRENT_DIR, "results", "01_output_network")
    os.makedirs(out_dir, exist_ok=True)
    os.makedirs(os.path.join(out_dir, "checkpoints"), exist_ok=True)

    summary_file = os.path.join(out_dir, "output_summary.json")
    v_str, v_lbl, timestamp = resolve_version_and_timestamp(summary_file, explicit_version=version or config.ALGORITHM_VERSION, default_start_version=config.ALGORITHM_VERSION)

    print("=" * 84)
    print(f"  My_Optimizer —— [Layer I: Output Graph Synthesis] 势能导向二部图自适应重写引擎")
    print(f"  版本代号: {v_str} ({v_lbl})  |  执行时间: {timestamp}")
    print(f"  工况配置: {_operating_point_text()}")
    print(f"  对标基线: 历史双网基线 (PAE_avg {BASELINE_PAE_AVG}% / PAE_min {BASELINE_PAE_MIN}%)")
    print("=" * 84)

    # 目标真值前置守卫
    from target_guard import check_target, ensure_target
    _ok, _reasons, _ = check_target()
    if not _ok:
        print("[目标守卫] 目标文件不符合规范, 触发自动重扫:")
        for _r in _reasons:
            print(f"   - {_r}")
    try:
        _traj = ensure_target()
        print(f"[目标守卫] 物理目标有效, 轨迹采样点数 = {len(_traj)}")
    except Exception as _e:
        print(f"\n[目标守卫][FATAL] {_e}")
        raise

    global ADAPTIVE_DESIGN_TARGETS
    ADAPTIVE_DESIGN_TARGETS=derive_adaptive_design_targets(_traj,config.TARGET_BAND)
    print(f"[共同目标] 平均PAE期望{config.CO_TUNE_TARGET_PAE}%（持续奖励）；"
          f"最低PAE保护{config.HB_PAE_MIN_PERCENT}%；最低Pout {config.POUT_MIN_FLOOR}dBm")
    print(f"[扫描参考] Load-pull带内积分平均PAE={ADAPTIVE_DESIGN_TARGETS['mean_pae_lp']:.3f}%（不是物理上限）")

    ensure_license()
    evaluator = MultiFidelityEvaluator(enable_hb=True)

    champion, history = run_track_sis_interleaved(out_dir, evaluator, v_str, v_lbl, timestamp)

    # 成果落盘 (就地覆盖，内嵌版本号与时间戳)
    best_graph = champion.graph
    best_res = champion.result

    raw_netlist = evaluator.translator.generate_sparam_netlist(best_graph)
    full_netlist = inject_netlist_header(
        raw_netlist,
        circuit_title="Optimal 3-Port Output Matching Network (Layer I)",
        version=v_str,
        version_lbl=v_lbl,
        timestamp=timestamp,
        extra_meta={
            "Lineage": champion.lineage,
            "Origin Action": champion.origin_action,
            "Architecture": "Potential-Driven Bipartite Circuit Graph Rewriting (Layer I)",
            "Band Mean PAE (%)": f"{champion.pae_weighted:.2f}",
            "Operating Point": _operating_point_text()
        }
    )
    netlist_path = os.path.join(out_dir, "best_3port_circuit.net")
    with open(netlist_path, "w", encoding="utf-8") as f:
        f.write(full_netlist)
    print(f"\n  [落盘] 最优三端口网表 (就地覆盖): {netlist_path}")

    pae_w = champion.pae_weighted
    pae_avg = getattr(champion, 'pae_avg', pae_w)
    pae_min = champion.pae_band_min
    summary = {
        "timestamp": timestamp,
        "state": "DONE",
        "engine": "graph_growth_engine_layer1",
        "version": v_str,
        "version_label": v_lbl,
        "architecture": "potential_driven_graph_rewriting_layer1",
        "caliber": "single_network_ideal_source_input",
        "champion_lineage": champion.lineage,
        "champion_action": champion.origin_action,
        "trunk_tl_count": champion.trunk_tl_count,
        "total_tl_count": best_graph.get_component_count(),
        "aggregate_loss": round(getattr(champion, "aggregate_loss", 999.0), 4),
        "pae_avg": round(pae_avg, 3),
        "pae_weighted": round(pae_w, 3),
        "pae_band_min": round(pae_min, 3),
        "pout_min": round(getattr(best_res, 'pout_min', 0.0), 3),
        "pdc_max": round(getattr(best_res, 'pdc_max', 0.0), 3),
        "waveform_overlap": round(getattr(best_res, 'waveform_overlap', 0.5), 5),
        "out_of_band_h2_ohm": round(getattr(best_res, 'out_of_band_h2_ohm', 50.0), 3),
        "mean_s11_band": round(getattr(best_res, 'mean_s11_band', 0.0), 3),
        "mean_s21_band": round(getattr(best_res, 'mean_s21_band', -99.0), 3),
        "mean_s31_band": round(getattr(best_res, 'mean_s31_band', 0.0), 3),
        "baseline_pae_avg": BASELINE_PAE_AVG,
        "baseline_pae_min": BASELINE_PAE_MIN,
        "exceed_base_avg": pae_w > BASELINE_PAE_AVG,
        "exceed_base_min": pae_min > BASELINE_PAE_MIN,
    }

    summary['hb_lamarckian']=champion.tuning_report
    summary['evaluation_history']=[dict(evaluation_record(c.graph,c.result,'out'),
        action=c.origin_action) for c in history]
    point_details = []
    if best_res:
        pin_def = getattr(config, 'PIN_DBM', 27.0)
        pae_list = getattr(best_res, 'pae_list', []) or []
        pout_list = getattr(best_res, 'pout_list', []) or []
        pdc_list = getattr(best_res, 'pdc_list', []) or []
        pin_list = getattr(best_res, 'pin_selected_list', None) or [pin_def] * len(pae_list)
        freq_list = getattr(best_res, 'freq_list', None) or evaluator.hb_freqs
        zh2_list = getattr(best_res, 'zh2_list', None) or [getattr(best_res, 'out_of_band_h2_ohm', 10.0)] * len(pae_list)
        for f, pae, pout, pdc, pin_val, zh2_val, accepted in zip(freq_list, pae_list, pout_list, pdc_list, pin_list, zh2_list, best_res.pin_accepted_list):
            if pout > 0:
                pout_w = 10 ** ((pout - 30.0) / 10.0)
                de = (pout_w / pdc * 100.0) if pdc > 0 else 0.0
                gain = pout - pin_val
                point_details.append({
                    "freq_ghz": round(f, 3),
                    "pin_dbm": round(pin_val, 1),
                    "pae": pae,
                    "pin_accepted_w": accepted,
                    "pae_available_percent": (pout_w-10**((pin_val-30)/10))/pdc*100,
                    "de": round(de, 2),
                    "pout_dbm": round(pout, 2),
                    "pout_w": round(pout_w, 1),
                    "gain_db": round(gain, 2),
                    "pdc_w": round(pdc, 2),
                    "zh2_ohm": round(zh2_val, 2)
                })
    summary["point_details"] = point_details

    from version_manager import finish_result
    summary['version'] = v_str
    summary['state'] = 'DONE'
    finish_result(summary, [('out', netlist_path)], [
        ('平均PAE', pae_w, '>=', config.CO_TUNE_TARGET_PAE, 'performance'),
        ('最低PAE', pae_min, '>=', config.HB_PAE_MIN_PERCENT, 'performance'),
        ('最低Pout', getattr(best_res, 'pout_min', 0.0), '>=', config.POUT_MIN_FLOOR, 'required')
    ])

    atomic_write_json(summary_file, summary)
    print(f"  [落盘] 指标摘要 (就地覆盖): {summary_file}")
    print('  '+json.dumps({k:v for k,v in summary.items() if k not in ('evaluation_history','hb_lamarckian')},ensure_ascii=False,indent=2))
    if point_details:
        print("\n  [配置全频点固定驱动HB明细]:")
        for pt in point_details:
            zh2_val = pt.get('zh2_ohm', 10.0)
            print(f"    - {pt['freq_ghz']:.3f} GHz: Pin={pt['pin_dbm']:.1f} dBm | PAE={pt['pae']:.2f}%, DE={pt['de']:.2f}%, Pout={pt['pout_dbm']:.2f} dBm ({pt['pout_w']:.1f}W), Gain={pt['gain_db']:.2f} dB, 2f0={zh2_val:.2f} Ω")
    print("=" * 84)

    # 自动化高保真出图 (就地覆盖)
    try:
        from circuit_schematic_renderer import CircuitSchematicRenderer
        renderer = CircuitSchematicRenderer(dpi=300)
        img_path = os.path.join(out_dir, "best_output_3port_structure.png")
        renderer.render_from_file(
            netlist_path,
            img_path,
            generation_info=f"{v_lbl} ({v_str}) 阶梯阻抗SIS穿插共生最优收敛个体 (生成时间: {timestamp})"
        )
        print(f"  [出图] 300 DPI 结构原理图 (就地覆盖): {img_path}")
    except Exception as e:
        print(f"  [提示] 绘图略过: {e}")

    return best_graph


if __name__ == "__main__":
    import argparse
    parser = argparse.ArgumentParser(description="可生长三端口输出网络物理确定性自生长主引擎")
    parser.add_argument("--version", default=config.ALGORITHM_VERSION, help="运行版本号（默认采用配置，不自动递增）")
    parser.add_argument("--out-dir", default=None, help="输出目录，缺省锁定为 results/01_output_network")
    args = parser.parse_args()

    run_output_evolution(out_dir=args.out_dir, version=args.version)
