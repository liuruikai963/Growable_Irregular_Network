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
    op_grow_forward_q_contour,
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



GROWTH_ACTIONS = ('branch', 'trunk')


def _output_physical_residuals(cand, load_trajectory, grid_step_ohm):
    from physical_growth_dispatch import normalized_region_deficit
    metrics = cand.result.hb_metrics
    sp_result = getattr(cand.result, 'sp_result', None)
    s31_max_db = None
    if sp_result is not None and getattr(sp_result, 'success', False):
        frequencies = list(getattr(sp_result, 'freqs_ghz', ()) or ())
        samples = list(getattr(sp_result, 's31_db', ()) or ())
        f_min, f_max = map(float, config.TARGET_BAND)
        try:
            pairs = [(float(f), float(v)) for f, v in zip(frequencies, samples)]
        except (TypeError, ValueError):
            pairs = []
        if len(frequencies) == len(samples) and all(
                math.isfinite(f) and math.isfinite(v) for f, v in pairs):
            in_band = [(f, v) for f, v in pairs if f_min - 1e-4 <= f <= f_max + 1e-4]
            if (len(in_band) >= 2 and abs(in_band[0][0] - f_min) <= 1e-4
                    and abs(in_band[-1][0] - f_max) <= 1e-4):
                s31_max_db = max(v for _, v in in_band)
    if s31_max_db is None:
        s31_max_db = metrics.get('isolation', {}).get('out')
    try:
        s31_max_db = float(s31_max_db)
    except (TypeError, ValueError):
        s31_max_db = math.nan
    if not math.isfinite(s31_max_db):
        raise ValueError('阶段一偏置判决缺少有效的带内最差S31，不能判定偏置是否需要生长')
    s31_limit_db = float(config.IN_S31_ISOLATION_MIN_DB)
    # S31[dB] is a power-wave transfer metric: this ratio compares worst-band
    # RF leakage against the configured isolation budget without changing it.
    leakage_budget_ratio = 10.0 ** ((s31_max_db - s31_limit_db) / 10.0)
    bias_leakage_excess = max(0.0, leakage_budget_ratio - 1.0)

    frequencies = list(getattr(cand.result, 'freq_list', ()) or ())
    z2_values = list(getattr(cand.result, 'zh2_list', ()) or ())
    z2_valid = list(getattr(cand.result, 'zh2_valid_list', ()) or ())
    out_of_band = [i for i, f in enumerate(frequencies)
                   if 2.0 * float(f) > float(config.TARGET_BAND[1])]
    if (out_of_band and len(z2_values) == len(frequencies) and
            len(z2_valid) == len(frequencies) and all(z2_valid[i] for i in out_of_band)):
        h2_max = max(float(z2_values[i]) for i in out_of_band)
        h2_deficit = max(0.0, h2_max / float(config.TARGET_H2_MAX_OHM) - 1.0)
    else:
        h2_max = h2_deficit = None

    overlap = float(cand.result.waveform_overlap)
    overlap_limit = float(config.TARGET_WAVEFORM_OVERLAP)
    if not math.isfinite(overlap) or overlap_limit <= 0:
        raise ValueError('阶段一缺少有效HB波形重叠度或配置门限')
    overlap_deficit = max(0.0, overlap / overlap_limit - 1.0)

    load_response = metrics.get('load_region', {}).get('points', [])
    match = normalized_region_deficit(load_response, load_trajectory, grid_step_ohm)
    return dict(delta_bias_leakage_ratio=bias_leakage_excess,
                bias_leakage_budget_ratio=leakage_budget_ratio,
                isolation_max_s31_db=s31_max_db,
                isolation_limit_s31_db=s31_limit_db,
                delta_harmonic_ratio=h2_deficit,
                h2_max_observed_ohm=h2_max,
                h2_reference='engineering_limit_only; no measured harmonic load-pull',
                delta_waveform_overlap_ratio=overlap_deficit,
                waveform_overlap=overlap,
                waveform_overlap_limit=overlap_limit,
                delta_load_region_gamma=match['max_normalized_excess'],
                load_region=match)


def output_growth_decision(cand, attempted_sections=(), attempted_actions=(),
                           load_trajectory=None, grid_step_ohm=None):
    """Choose existing output operators from measured physical deficits.

    The residual vector selects operator eligibility/order; existing operators
    retain their original geometry/SRFT equations and HB still ranks candidates.
    """
    graph = cand.graph
    if any(c.comp_type == 'TL' and len(graph.comp_to_nets[cid]) != 2
           for cid,c in graph.components.items()):
        raise ValueError('生长判决拒绝微带端点不完整的图')
    valid, reason, _ = graph.check_topological_invariants()
    if not valid:
        raise ValueError(f'生长判决拒绝无效图: {reason}')
    dc_path = graph.get_dc_path_components()
    bias = [cid for cid in dc_path if graph.components[cid].comp_type == 'TL'
            and any(k in cid.lower() for k in ('bias', 'vdd', 'choke'))]
    b = int(bool(bias))
    mount = 'N_decouple_stub_mount'
    trunk_at_mount = [cid for cid in graph.net_to_comps.get(mount, [])
                      if graph.components[cid].comp_type == 'TL'
                      and not any(k in cid.lower() for k in ('bias','sis','stub','trap','harm'))]
    o = int(len(trunk_at_mount) == 2)
    roots = [cid for cid in graph.components if 'sis_root' in cid.lower()]
    pads = [cid for cid in graph.components if 'sis_pad' in cid.lower()]
    h = int(bool(roots or pads))
    if h:
        if len(roots) != 1 or len(pads) != 1:
            raise ValueError('阶梯开路支路不完整，禁止重复挂载或继续主干生长')
        root_nets = set(graph.comp_to_nets[roots[0]])
        pad_nets = set(graph.comp_to_nets[pads[0]])
        ends = pad_nets - root_nets
        if (mount not in root_nets or len(root_nets & pad_nets) != 1 or len(ends) != 1
                or len(graph.net_to_comps[next(iter(ends))]) != 1):
            raise ValueError('阶梯支路接点或开路端不符合构建契约')
    if h and not o:
        raise ValueError('谐波支路缺少解耦偏移节点，禁止继续生长')
    # b records the mandatory seed bias line; S31 remains a diagnostic/HB tie-breaker,
    # while subsequent dispatch is limited to branch and trunk construction.
    activation = [b, o, h]
    if load_trajectory is None:
        from target_guard import ensure_target
        load_trajectory = ensure_target(verbose=False)
    if grid_step_ohm is None:
        grid_step_ohm = config.PULL_FINE_STEP_OHM
    residuals = _output_physical_residuals(cand, load_trajectory, grid_step_ohm)
    n = _count_trunk_tls(graph)
    next_n = next((k for k in range(n+1, config.MAX_TRUNK_SECTIONS+1)
                   if k not in attempted_sections), None)
    # H2 is an engineering screen; measured HB overlap provides an additional
    # waveform diagnostic. Actual benefit is still decided by full-band HB.
    harmonic_needed = ((residuals['delta_harmonic_ratio'] is not None
                        and residuals['delta_harmonic_ratio'] > 0)
                       or residuals['delta_waveform_overlap_ratio'] > 0)
    match_needed = residuals['delta_load_region_gamma'] > 0
    offset_eligible = (harmonic_needed and not o and n == 1 and mount not in graph.nets
                       and 'offset' not in attempted_actions)
    stub_eligible = (harmonic_needed and bool(o) and not h and 'stub' not in attempted_actions)
    branch_operator = 'offset' if offset_eligible else 'stub' if stub_eligible else None
    eligible = [int(branch_operator is not None), int(match_needed and next_n is not None)]
    action = next((name for name, enabled in zip(GROWTH_ACTIONS, eligible) if enabled), None)
    if action:
        stop_reason = None
    elif match_needed and next_n is None:
        stop_reason = 'mainline_match_search_budget_exhausted'
    elif harmonic_needed and branch_operator is None:
        stop_reason = 'harmonic_deficit_without_eligible_structure'
    elif residuals['delta_bias_leakage_ratio'] > 0:
        stop_reason = 'bias_isolation_excess_after_mandatory_seed'
    elif residuals['delta_harmonic_ratio'] is None:
        stop_reason = 'no_measured_out_of_band_harmonic_response'
    else:
        stop_reason = 'measured_physical_residuals_satisfied'
    return dict(action=action, construction_state=dict(b=b,o=o,h=h),
                activation=activation, eligible=eligible, branch_operator=branch_operator,
                next_trunk_sections=next_n,
                residuals=residuals, stop_reason=stop_reason)


class GraphGrowthEngine:
    """图状态激活算子，物理公式生成尺寸，真实HB选择候选。"""

    def __init__(self, evaluator: MultiFidelityEvaluator, v_str: str, v_lbl: str, timestamp: str):
        self.evaluator = evaluator
        self.v_str = v_str
        self.v_lbl = v_lbl
        self.timestamp = timestamp
        band = getattr(config, "TARGET_BAND", (1.8, 3.6))
        self.f_center = math.sqrt(band[0] * band[1])
        from target_guard import ensure_target
        self.load_trajectory = ensure_target(verbose=False)
        self.grid_step_ohm = float(config.PULL_FINE_STEP_OHM)
        self.run_tag = ''.join(ch for ch in timestamp if ch.isdigit())

    def evolve(self) -> Tuple[OutputCandidate, List[OutputCandidate]]:
        """按子图依赖激活生长算子，保留原主干搜索与末端HB预算。"""
        history: List[OutputCandidate] = []

        print("\n" + "=" * 84)
        print("  >>> [Layer I: Output Graph Synthesis] 启动图状态判决与物理尺寸驱动生长引擎")
        print("=" * 84)

        # 1. Single-trunk seed, then one-shot complete bias-ladder construction.
        print("\n[Gen 0: Scaffold] 初始化单主干种子，并由偏置算子一次构建完整阶梯偏置...")
        g0 = create_3port_skeleton(include_bias=False)
        dc_feed_missing = not bool(g0.get_dc_path_components())
        if not dc_feed_missing:
            raise ValueError('单主干种子已存在馈电路径，拒绝重复接入偏置')
        bias_ok, bias_message = grow_bias_choke(g0, generation=0, freq_ghz=self.f_center)
        if not bias_ok:
            raise RuntimeError(f'阶段一启动偏置算子失败: {bias_message}')
        cur_cand = OutputCandidate(g0, origin_action="单主干种子+偏置算子启动接入", lineage="Det_potential_growth")
        cur_cand.evaluate(self.evaluator, run_id=f"{self.v_str}_{self.run_tag}_s0", gen=0)
        history.append(cur_cand)
        best_growth = cur_cand
        s31_max = float(getattr(getattr(cur_cand.result, 'sp_result', None), 'max_s31_band', math.nan))
        s31_limit = float(config.IN_S31_ISOLATION_MIN_DB)
        gate_passed = math.isfinite(s31_max) and s31_max <= s31_limit
        self.bias_startup_gate = dict(status='PASS' if gate_passed else 'FAIL',
            max_s31_db=s31_max if math.isfinite(s31_max) else None,
            threshold_db=s31_limit, passed=gate_passed, sections=2)
        self.growth_trace = [dict(action='bias_bootstrap', operator='grow_bias_choke', mandatory=True,
                                  trigger='missing_dc_feed_path', dc_feed_missing=dc_feed_missing,
                                  operator_success=True, operator_message=bias_message,
                                  isolation_gate=self.bias_startup_gate)]
        if not gate_passed:
            failure = dict(timestamp=self.timestamp, state='FAILED_BIAS_ISOLATION', version=self.v_str,
                stage=1, execution_complete=False, solver_valid=False,
                bias_startup_gate=self.bias_startup_gate, operator_message=bias_message)
            atomic_write_json(os.path.join(CURRENT_DIR, 'results', '01_output_network', 'output_summary.json'), failure)
            raise RuntimeError(f"BIAS_ISOLATION_FAIL: stage=1; max_s31_db={s31_max}; limit_db={s31_limit}")
        print(f"  初始骨架实测: 主干TL={cur_cand.trunk_tl_count} 总TL={g0.get_component_count()} | "
              f"Potential={cur_cand.aggregate_loss:.4f} | 平均PAE={cur_cand.pae_weighted:.2f}% (最低 {cur_cand.pae_band_min:.2f}%) | "
              f"波形重叠={getattr(cur_cand.result, 'waveform_overlap', 0.5):.4f} | "
              f"带外2f0={getattr(cur_cand.result, 'out_of_band_h2_ohm', 50.0):.1f}Ω")

        # Recompute physical deficits and graph eligibility after every evaluated rewrite.
        attempted_sections = set()
        attempted_actions = set()
        operators = dict(offset=grow_trunk_step, stub=mount_harmonic_stub,
                         trunk=op_grow_forward_q_contour)
        labels = dict(offset='支路前置偏移', stub='谐波支节嫁接', trunk='主干深化')
        generations = dict(offset=2,stub=3,trunk=4)
        while True:
            decision = output_growth_decision(cur_cand, attempted_sections, attempted_actions,
                                              self.load_trajectory, self.grid_step_ohm)
            self.growth_trace.append(decision)
            action = decision['action']
            print('[生长判决] '+json.dumps(decision,ensure_ascii=False),flush=True)
            if action is None:
                break
            operator_action = decision['branch_operator'] if action == 'branch' else action
            decision['operator_action'] = operator_action
            gen = generations[operator_action]
            kwargs = dict(generation=gen,freq_ghz=self.f_center)
            section = decision['next_trunk_sections']
            attempted_actions.add(operator_action)
            if operator_action == 'trunk':
                attempted_sections.add(section)
                # Offset construction intentionally redefines the pre-stage; protect the
                # dimensions of the current graph immediately before each SRFT extension.
                pre_dimensions = tuple(cur_cand.graph.components['TL_main'].params[p] for p in ('W','L'))
                kwargs['target_n_sections'] = section
                kwargs['run_prefix'] = f'{self.run_tag}_s4_sec{section}'
            elif operator_action == 'stub':
                kwargs['run_prefix'] = f'{self.run_tag}_s3'
            proposal = cur_cand.graph.clone()
            ok, message = operators[operator_action](proposal, **kwargs)
            decision['operator_success'] = bool(ok)
            decision['operator_message'] = message
            if not ok:
                if operator_action == 'trunk':
                    continue  # discard partial mutation; try remaining section budgets
                raise RuntimeError(f'生长算子 {operator_action} 失败: {message}')
            if operator_action == 'trunk':
                actual = tuple(proposal.components['TL_main'].params[p] for p in ('W','L'))
                if pre_dimensions is not None and any(abs(a-b) >= 1e-6 for a,b in zip(actual,pre_dimensions)):
                    raise RuntimeError('主干SRFT覆写前置段尺寸')
                if _count_trunk_tls(proposal) != section:
                    raise RuntimeError('主干算子未生成所请求阶数')
            origin = (f'主干深化第{section}节[{message}]' if operator_action == 'trunk'
                      else f'{labels[operator_action]}[{message}]')
            trial = OutputCandidate(proposal,origin_action=origin,lineage='Det_potential_growth')
            run = f'{self.v_str}_{self.run_tag}_s4_sec{section}' if operator_action == 'trunk' else f'{self.v_str}_{self.run_tag}_s{gen}'
            trial.evaluate(self.evaluator,run_id=run,gen=gen)
            history.append(trial)
            cur_cand = trial
            decision['evaluation'] = evaluation_record(trial.graph,trial.result,'out')
            if hb_better(trial.result.hb_metrics,best_growth.result.hb_metrics):
                best_growth = trial
            decision['retained_best'] = best_growth is trial
        cur_cand = best_growth
        if cur_cand is None:
            raise RuntimeError('无完成前置构建的有效HB候选')
        history.append(cur_cand)
        # Fixed terminal budget; reuse the selected growth candidate's exact HB.
        print("\n[Gen 5: r_tune] 全网独立W/L末端HB微调：固定1轮")
        g5,best_result,tuning_report=lamarckian_refine(
            cur_cand.graph,lambda graph,run:self.evaluator.evaluate(graph,run_id=run,generation=4,max_gen=10),
            cur_cand.result,role='out',run_id=f'{self.v_str}_{self.run_tag}_terminal')
        champion=OutputCandidate(g5,origin_action='末端真实HB微调1轮',lineage=cur_cand.lineage)
        # Evaluator cache returns the accepted result; no duplicate HB solve.
        champion.evaluate(self.evaluator,run_id=f'{self.v_str}_{self.run_tag}_final',gen=4)
        champion.tuning_report=tuning_report
        champion.bias_startup_gate=self.bias_startup_gate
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
    champion, history = engine.evolve()
    champion.growth_trace = engine.growth_trace
    return champion, history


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
    默认输出路径为 results/01_output_network/，沿用配置版本号并原子化保存摘要。
    采用全局最优基准: 阶梯阻抗单支节 SIS 阶段穿插共生自适应演化架构。
    """
    if out_dir is None:
        out_dir = os.path.join(CURRENT_DIR, "results", "01_output_network")
    os.makedirs(out_dir, exist_ok=True)
    os.makedirs(os.path.join(out_dir, "checkpoints"), exist_ok=True)

    summary_file = os.path.join(out_dir, "output_summary.json")
    v_str, v_lbl, timestamp = resolve_version_and_timestamp(summary_file, explicit_version=version or config.ALGORITHM_VERSION, default_start_version=config.ALGORITHM_VERSION)

    print("=" * 84)
    print(f"  My_Optimizer —— [Layer I: Output Graph Synthesis] 图状态判决与物理尺寸驱动生长引擎")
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
    # Keep this run's ADS artifacts so the stage rerun can be audited against its baseline.
    evaluator = MultiFidelityEvaluator(enable_hb=True, clean_temp=False)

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
            "Architecture": "Measured-Deficit-Guided Graph Growth (Layer I)",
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
        "architecture": "one_shot_bias_ladder_then_measured_branch_trunk_growth",
        "bias_startup_gate": champion.bias_startup_gate,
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

    summary['growth_dispatch'] = dict(policy='measured_physical_deficit_priority',
        action_order=list(GROWTH_ACTIONS),
        residual_vector=['delta_bias_leakage_ratio','delta_harmonic_ratio',
                         'delta_waveform_overlap_ratio','delta_load_region_gamma'],
        gamma_tolerance='half-cell target R/X grid mapped to Gamma; H2 limit is an engineering reference',
        trace=champion.growth_trace,
        stop_reason=champion.growth_trace[-1]['stop_reason'])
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
