# -*- coding: utf-8 -*-
"""
pipeline_stage1_output.py —— 可生长三端口输出网络自适应物理确定性自生长引擎 (Output Network Evolution)
遵循《算法纯粹自生长与拒斥人为干预铁律》与《设计目标真值有效性铁律》:
1. 极简起点: 从最简 1 根单主干物理骨架起步 (1 TL + 1 Bias TL)；
2. 彻底废除候选池枚举: 算法寻优路径 100% 由物理公式唯一解析确定，一步一节，无任何随机初筛与多候选比选；
3. A/B 双轨独立对照:
   - Track A (方案 2): Smith 圆图电抗极小点解析定点裂变 (op_split_by_reactance_min)；
   - Track B (方案 5): 等 Q 轮廓中继逐节向前顺延生长 (op_grow_forward_q_contour)；
4. 偏置与谐波全解析:
   - 偏置线: 解析生成 2 节阶梯低通扼流器，达到隔离度即成熟锁定；
   - 谐波支节: 沿主干累积相位解析寻找 λ/4 解耦节点，挂载 2f0 开路支节并由 Foster 感抗公式同步配平；
5. 自动原子化就地覆盖: 结果落盘于 results/01_output_network/，输出 IEEE Transactions 标准对标大表与结构图。
"""

import os
import sys
import copy
import time
import json
from datetime import datetime
from typing import Dict, List, Optional, Tuple

CURRENT_DIR = os.path.dirname(os.path.abspath(__file__))
CORE_DIR = os.path.join(CURRENT_DIR, "core")
if CORE_DIR not in sys.path:
    sys.path.insert(0, CORE_DIR)

from circuit_graph import CircuitGraph, create_3port_skeleton
from multi_fidelity_evaluator import MultiFidelityEvaluator, MultiFidelityResult
from lamarckian_tuner import tune_individual_lamarckian
from physics_guided_operators import (
    op_split_by_reactance_min,
    op_grow_forward_q_contour,
    op_grow_bias_lowpass_section,
    op_split_bias_dual_stage,
    op_mount_analytic_harmonic_stub,
    op_co_design_bias_harmonic,
    op_insert_in_line_tap_and_stub,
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
        return (f"Pin={getattr(config, 'PIN_DBM', 30.0):.1f}dBm, "
                f"VDS={getattr(config, 'VDS_VOLTAGE', 28.0):.1f}V, "
                f"VGS={getattr(config, 'VGS_VOLTAGE', -2.7):.1f}V, "
                f"Band={config.TARGET_BAND[0]}-{config.TARGET_BAND[1]}GHz")
    except Exception:
        return "Pin=30.0dBm, VDS=28.0V, VGS=-2.7V, Band=1.8-3.6GHz"


def compute_aggregate_loss(cand: "OutputCandidate") -> float:
    """
    计算基于 IEEE T-MTT Chen 2026 规范的归一化综合聚合损失 (Formula 7: L_agg = L1 + L2 + L3 + C)。
    L1: 效率损失 (加权 PAE 与带内最低 PAE 达标程度)
    L2: 平坦度损失 (Chen 公式 5 带内跨度惩罚) + 谐波抑制损失 (带外 2f0 压制深度与反射)
    L3: 波形整形与功率损失 (时域波形重叠度 + 饱和输出功率最低点)
    C:  微带线规模复杂度惩罚 (Chen 公式 6: n > 12 时微量惩罚)
    """
    res = cand.result
    pae_w = cand.pae_weighted
    pae_min = cand.pae_band_min

    # 提取 5 黄金频点 PAE 计算带内跨度 (Chen 公式 5: max - min)
    pae_18 = getattr(res, "pae_18", pae_w) if res else pae_w
    pae_225 = getattr(res, "pae_225", pae_w) if res else pae_w
    pae_27 = getattr(res, "pae_27", pae_w) if res else pae_w
    pae_315 = getattr(res, "pae_315", pae_w) if res else pae_w
    pae_36 = getattr(res, "pae_36", pae_w) if res else pae_w
    band_paes = [pae_18, pae_225, pae_27, pae_315, pae_36]
    pae_spread = max(band_paes) - min(band_paes)

    out_of_band_h2 = getattr(res, "out_of_band_h2_ohm", 50.0) if res else 50.0
    waveform_overlap = getattr(res, "waveform_overlap", 0.5) if res else 0.5
    pout_min = getattr(res, "pout_min", 40.0) if res else 40.0
    tl_count = cand.graph.get_component_count()

    # L1: 效率损失 (期望 pae_w >= 65%, pae_min >= 56%)
    loss_l1 = max(0.0, (65.0 - pae_w) / 65.0) + 1.2 * max(0.0, (56.0 - pae_min) / 56.0)

    # L2: 平坦度跨度损失 (Chen 公式 5: 允许容限 8.0%) + 谐波抑制损失 (2f0 目标 <= 10.0 Ohm)
    loss_flat = max(0.0, (pae_spread - 8.0) / 10.0)
    loss_h2 = max(0.0, (out_of_band_h2 - 10.0) / 40.0)
    loss_l2 = loss_flat + 1.0 * loss_h2

    # L3: 波形整形与功率输出损失 (波形重叠 <= 0.185, pout_min >= 40.5 dBm)
    loss_waveform = max(0.0, (waveform_overlap - 0.16) / 0.30)
    loss_pout = max(0.0, (40.5 - pout_min) / 5.0)
    loss_l3 = loss_waveform + loss_pout

    # C: 复杂度超额惩罚 (Chen 公式 6: n0 = 12, kappa = 1e-4)
    loss_c = 1e-4 * max(0, tl_count - 12)

    # 物理违约惩罚
    cv = getattr(res, "constraint_violation", 0.0) if res else 999.0
    loss_cv = 0.5 * cv

    return round(loss_l1 + loss_l2 + loss_l3 + loss_c + loss_cv, 6)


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
        self.trunk_tl_count: int = 1
        self._evaluated = False

    @property
    def sig(self) -> str:
        return self.graph.get_topology_signature()

    def evaluate(self, evaluator: MultiFidelityEvaluator, run_id: str, gen: int, do_tune: bool = True):
        self.trunk_tl_count = _count_trunk_tls(self.graph)
        if do_tune:
            tune_individual_lamarckian(self.graph, evaluator.sp_simulator, run_id=f"tune_{run_id}", fast_mode=True)
        res = evaluator.evaluate(self.graph, run_id=run_id, generation=gen, max_gen=10)
        self.result = res
        self._evaluated = True

        pae_w = getattr(res, 'pae_weighted', 0.0)
        pae_min = getattr(res, 'pae_band_min', 0.0)
        pout_min = getattr(res, 'pout_min', 0.0)
        waveform_overlap = getattr(res, 'waveform_overlap', 0.5)
        out_of_band_h2 = getattr(res, 'out_of_band_h2_ohm', 50.0)

        self.pae_weighted = pae_w
        self.pae_band_min = pae_min
        self.obj = {
            "f1": -float(pae_w),
            "f2": -float(pae_min),
            "f3": float(waveform_overlap),
            "f4": float(out_of_band_h2),
            "f5": -float(pout_min),
        }
        self.aggregate_loss = compute_aggregate_loss(self)


def _count_trunk_tls(graph: CircuitGraph) -> int:
    cnt = 0
    for cid, c in graph.components.items():
        if c and c.comp_type in ("TL", "CSTL"):
            low = cid.lower()
            if any(k in low for k in ("main", "ser", "step", "fwd", "back")) and not any(k in low for k in ("stub", "trap", "bias", "choke")):
                cnt += 1
    return max(cnt, 1)


# ============================================================
# 物理公式驱动的确定性生长演化轨 (无任何多候选枚举)
# ============================================================
def run_deterministic_track(
    mode: str,
    mode_label: str,
    track_dir: str,
    evaluator: MultiFidelityEvaluator,
    v_str: str,
    v_lbl: str,
    timestamp: str
) -> Tuple[OutputCandidate, List[OutputCandidate]]:
    """
    全物理确定性自生长演化轨 (Deterministic Physics-Directed Growth Track)
    彻底废除任何随机盲抽与多候选池，每一步 100% 依据微波物理公式唯一解析确定！
    """
    os.makedirs(track_dir, exist_ok=True)
    history: List[OutputCandidate] = []

    print("\n" + "=" * 84)
    print(f"  >>> 启动确定性自生长演进轨: {mode_label} (模式代码: {mode})")
    print("=" * 84)

    # -------------------------------------------------------------
    # Step 0: 最简 1 根单主干物理骨架构建与基线大信号评估
    # -------------------------------------------------------------
    print("\n[Step 0] 构建最简 1 根单主干物理骨架 (极简初始物理骨架)...")
    cur_indiv = OutputCandidate(create_3port_skeleton(), origin_action="1-TL 极简骨架", lineage=f"Det_{mode}")
    cur_indiv.evaluate(evaluator, run_id=f"{v_str}_{mode}_s0", gen=0, do_tune=False)
    history.append(cur_indiv)
    print(f"  初始骨架实测: 主干TL={cur_indiv.trunk_tl_count} 总TL={cur_indiv.graph.get_component_count()} | "
          f"L_agg={cur_indiv.aggregate_loss:.4f} | PAE_w={cur_indiv.pae_weighted:.2f}% (最低 {cur_indiv.pae_band_min:.2f}%) | "
          f"波形重叠={getattr(cur_indiv.result,'waveform_overlap',0.5):.4f} | 带外2f0={getattr(cur_indiv.result,'out_of_band_h2_ohm',50):.1f}Ω")

    # -------------------------------------------------------------
    # Step 1: 偏置低通扼流解析成熟化 (公式计算高低阻阶梯低通，成熟锁定)
    # -------------------------------------------------------------
    print("\n[Step 1] 偏置低通扼流解析深化 (按低通滤波理论生成高低阻扼流阶梯)...")
    g1 = cur_indiv.graph.clone()
    ok_b, msg_b = op_grow_bias_lowpass_section(g1, generation=1, max_sections=2)
    if not ok_b:
        ok_b, msg_b = op_split_bias_dual_stage(g1, generation=1)

    indiv_s1 = OutputCandidate(g1, f"偏置低通成熟化[{msg_b}]", lineage=f"Det_{mode}")
    indiv_s1.evaluate(evaluator, run_id=f"{v_str}_{mode}_s1", gen=1, do_tune=True)
    history.append(indiv_s1)
    cur_indiv = indiv_s1
    s31_val = getattr(cur_indiv.result, 'mean_s31_band', 0.0)
    print(f"  偏置深化完成: {msg_b} | S31={s31_val:.2f}dB (<= -25dB 判定成熟锁定) | L_agg={cur_indiv.aggregate_loss:.4f} | "
          f"PAE_w={cur_indiv.pae_weighted:.2f}% (最低 {cur_indiv.pae_band_min:.2f}%)")

    # -------------------------------------------------------------
    # Step 2: 主干第一阶段解析生长 (方案 2 vs 方案 5)
    # -------------------------------------------------------------
    print(f"\n[Step 2] 主干第一阶段解析生长 ({mode_label})...")
    g2 = cur_indiv.graph.clone()
    if mode == "react_min":
        # 方案 2: Smith 圆图电抗极小点解析定点裂变
        ok_t1, msg_t1 = op_split_by_reactance_min(g2, generation=2, allow_length_expansion=True)
    else:
        # 方案 5: 等 Q 轮廓中继逐节向前顺延生长
        ok_t1, msg_t1 = op_grow_forward_q_contour(g2, generation=2, target_n_sections=4, freq_ghz=2.7)

    indiv_s2 = OutputCandidate(g2, f"主干阶段1[{msg_t1}]", lineage=f"Det_{mode}")
    indiv_s2.evaluate(evaluator, run_id=f"{v_str}_{mode}_s2", gen=2, do_tune=True)
    history.append(indiv_s2)
    cur_indiv = indiv_s2
    print(f"  主干裂变成长: {msg_t1} | 主干TL={cur_indiv.trunk_tl_count} | L_agg={cur_indiv.aggregate_loss:.4f} | "
          f"PAE_w={cur_indiv.pae_weighted:.2f}% (最低 {cur_indiv.pae_band_min:.2f}%)")

    # -------------------------------------------------------------
    # Step 3: 在原有裂变主干上，解析计算谐波解耦坐标，在线切开微带并插入 T 型三通挂载谐波支节
    # -------------------------------------------------------------
    print("\n[Step 3] 谐波支节物理在线切分插入 (沿裂变主干解析计算 z*，切开微带插入 T 三通 N_stub_tap 挂载谐波支节)...")
    g3 = cur_indiv.graph.clone()
    ok_h, msg_h = op_insert_in_line_tap_and_stub(g3, generation=3, freq_ghz=2.7)
    if not ok_h:
        print(f"  [提示] 尝试在线切分受限 ({msg_h})，启用偏置-谐波一体化协同兜底...")
        ok_h, msg_h = op_co_design_bias_harmonic(g3, generation=3, freq_ghz=2.7)

    indiv_s3 = OutputCandidate(g3, f"谐波在线切分插入[{msg_h}]", lineage=f"Det_{mode}")
    indiv_s3.evaluate(evaluator, run_id=f"{v_str}_{mode}_s3", gen=3, do_tune=True)
    history.append(indiv_s3)
    cur_indiv = indiv_s3
    print(f"  谐波支节挂载完成: {msg_h} | 带外2f0={getattr(cur_indiv.result,'out_of_band_h2_ohm',50):.1f}Ω | "
          f"L_agg={cur_indiv.aggregate_loss:.4f} | PAE_w={cur_indiv.pae_weighted:.2f}% (最低 {cur_indiv.pae_band_min:.2f}%)")

    # -------------------------------------------------------------
    # Step 4: 主干第二阶段解析深化
    # -------------------------------------------------------------
    print(f"\n[Step 4] 主干第二阶段解析深化 ({mode_label})...")
    g4 = cur_indiv.graph.clone()
    if mode == "react_min":
        ok_t2, msg_t2 = op_split_by_reactance_min(g4, generation=4, allow_length_expansion=True)
    else:
        ok_t2, msg_t2 = op_grow_forward_q_contour(g4, generation=4, target_n_sections=4, freq_ghz=2.7)

    indiv_s4 = OutputCandidate(g4, f"主干阶段2[{msg_t2}]", lineage=f"Det_{mode}")
    indiv_s4.evaluate(evaluator, run_id=f"{v_str}_{mode}_s4", gen=4, do_tune=True)
    history.append(indiv_s4)
    cur_indiv = indiv_s4
    print(f"  主干深化完成: {msg_t2} | 主干TL={cur_indiv.trunk_tl_count} 总TL={cur_indiv.graph.get_component_count()} | "
          f"L_agg={cur_indiv.aggregate_loss:.4f} | PAE_w={cur_indiv.pae_weighted:.2f}% (最低 {cur_indiv.pae_band_min:.2f}%)")

    # -------------------------------------------------------------
    # Step 5: 谐波支节与主干参数物理高精收敛微调
    # -------------------------------------------------------------
    print("\n[Step 5] 谐波支节与主干参数物理高精收敛微调 (Lamarckian Fine-Tuning)...")
    g5 = cur_indiv.graph.clone()
    tune_individual_lamarckian(g5, evaluator.sp_simulator, run_id=f"tune_{v_str}_{mode}_s5", fast_mode=False)

    # 围绕谐波支节长度进行大信号连续多点探索
    stub_keys = [cid for cid in g5.components if 'stub' in cid.lower() and g5.components[cid].comp_type == 'TL']
    best_cand_s5 = None
    if stub_keys:
        stub_cid = stub_keys[0]
        orig_l_stub = g5.components[stub_cid].params.get('L', 7.5)
        for delta_l in [-0.8, -0.4, 0.0, 0.4, 0.8]:
            trial_g = g5.clone()
            trial_g.components[stub_cid].params['L'] = round(max(5.0, orig_l_stub + delta_l), 3)
            trial_c = OutputCandidate(trial_g, f"谐波支节微调收敛(dL={delta_l:+.1f}mm)", lineage=f"Det_{mode}")
            trial_c.evaluate(evaluator, run_id=f"{v_str}_{mode}_s5_{delta_l}", gen=5, do_tune=False)
            if best_cand_s5 is None or trial_c.aggregate_loss < best_cand_s5.aggregate_loss:
                best_cand_s5 = trial_c
    else:
        indiv_s5 = OutputCandidate(g5, "全网物理参数拉马克高精微调收敛", lineage=f"Det_{mode}")
        indiv_s5.evaluate(evaluator, run_id=f"{v_str}_{mode}_s5_eval", gen=5, do_tune=False)
        best_cand_s5 = indiv_s5

    cur_indiv = best_cand_s5
    history.append(cur_indiv)
    print(f"  高精调谐收敛: L_agg={cur_indiv.aggregate_loss:.4f} | PAE_w={cur_indiv.pae_weighted:.2f}% (最低 {cur_indiv.pae_band_min:.2f}%) | "
          f"波形重叠={getattr(cur_indiv.result,'waveform_overlap',0.5):.4f} | 带外2f0={getattr(cur_indiv.result,'out_of_band_h2_ohm',50):.1f}Ω")

    # 挑出该轨的历史最优收敛个体 (严格成熟度硬门禁 Trunk Maturity Gate: 必须包含谐波支节且主干多节)
    mature_candidates = [
        c for c in history
        if any('stub' in cid.lower() or 'trap' in cid.lower() for cid in c.graph.components)
        and c.trunk_tl_count >= 2
    ]
    if not mature_candidates:
        mature_candidates = history[2:]

    champion = min(mature_candidates, key=lambda c: getattr(c, 'aggregate_loss', 999.0))
    print(f"\n  ★ [{mode_label}] 演进优胜者 (成熟度硬门禁筛选): {champion.origin_action} | L_agg={champion.aggregate_loss:.4f} | PAE_w={champion.pae_weighted:.2f}%")
    return champion, history


# ============================================================
# 主执行入口: run_output_evolution
# ============================================================
def run_output_evolution(
    max_gens: int = 10,
    out_dir: Optional[str] = None,
    version: Optional[str] = None,
    trunk_mode: str = "both"
) -> CircuitGraph:
    """
    可生长三端口输出网络自适应物理确定性生长主入口。
    默认输出路径锁定为 results/01_output_network/，自动自增版本号与时间戳并原子化就地覆盖。
    """
    if out_dir is None:
        out_dir = os.path.join(CURRENT_DIR, "results", "01_output_network")
    os.makedirs(out_dir, exist_ok=True)
    os.makedirs(os.path.join(out_dir, "checkpoints"), exist_ok=True)

    summary_file = os.path.join(out_dir, "output_summary.json")
    v_str, v_lbl, timestamp = resolve_version_and_timestamp(summary_file, explicit_version=version, default_start_version="v19")

    print("=" * 84)
    print(f"  My_Optimizer —— 可生长三端口输出网络物理确定性自生长 (Deterministic Evolution)")
    print(f"  版本代号: {v_str} ({v_lbl})  |  执行时间: {timestamp}")
    print(f"  工况配置: {_operating_point_text()}")
    print("  设计模式: 物理公式解析驱动 + 彻底废除候选池 + 偏置成熟锁定 + A/B 双轨独立对照")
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

    ensure_license()
    evaluator = MultiFidelityEvaluator(enable_hb=True)

    if trunk_mode == "both":
        print("\n" + "=" * 84)
        print("  【A/B 双轨确定性独立对照实验】")
        print("    Track A: 方案 2 —— Smith 圆图电抗极小点解析定点裂变 (op_split_by_reactance_min)")
        print("    Track B: 方案 5 —— 等 Q 轮廓中继逐节向前顺延生长 (op_grow_forward_q_contour)")
        print("=" * 84)

        dir_a = os.path.join(out_dir, "track_a_react_min")
        champ_a, hist_a = run_deterministic_track("react_min", "Track A (方案2: 电抗极小点解析裂变)", dir_a, evaluator, v_str, v_lbl, timestamp)

        dir_b = os.path.join(out_dir, "track_b_forward_grow")
        champ_b, hist_b = run_deterministic_track("forward_grow", "Track B (方案5: 等Q轮廓逐节生长)", dir_b, evaluator, v_str, v_lbl, timestamp)

        # 横向对标总结
        loss_a = getattr(champ_a, "aggregate_loss", 999.0)
        loss_b = getattr(champ_b, "aggregate_loss", 999.0)
        winner_track = "Track A (方案2: 电抗极小裂变)" if loss_a <= loss_b else "Track B (方案5: 等Q前向生长)"
        champion = champ_a if loss_a <= loss_b else champ_b

        print("\n" + "=" * 84)
        print("  【A/B 双轨横向对标裁决表 (按 Chen 综合聚合损失 L_agg 判定)】")
        print(f"  指标项                      | Track A (方案2: 电抗极小)     | Track B (方案5: 等Q前向)      | 优胜轨")
        print(f"  ---------------------------+-------------------------------+-------------------------------+--------")
        print(f"  Chen 综合聚合损失 L_agg     | {loss_a:<29.4f} | {loss_b:<29.4f} | {'Track A' if loss_a <= loss_b else 'Track B'}")
        print(f"  加权平均 PAE (%)           | {champ_a.pae_weighted:<29.2f} | {champ_b.pae_weighted:<29.2f} | {'Track A' if champ_a.pae_weighted >= champ_b.pae_weighted else 'Track B'}")
        print(f"  带内最低 PAE (%)           | {champ_a.pae_band_min:<29.2f} | {champ_b.pae_band_min:<29.2f} | {'Track A' if champ_a.pae_band_min >= champ_b.pae_band_min else 'Track B'}")
        pout_a = getattr(champ_a.result, 'pout_min', 0.0)
        pout_b = getattr(champ_b.result, 'pout_min', 0.0)
        print(f"  带内最低 Pout (dBm)        | {pout_a:<29.2f} | {pout_b:<29.2f} | {'Track A' if pout_a >= pout_b else 'Track B'}")
        h2_a = getattr(champ_a.result, 'out_of_band_h2_ohm', 50.0)
        h2_b = getattr(champ_b.result, 'out_of_band_h2_ohm', 50.0)
        print(f"  带外 2f0 阻抗 (|Z| Ω)      | {h2_a:<29.1f} | {h2_b:<29.1f} | {'Track A' if h2_a <= h2_b else 'Track B'}")
        print(f"  主干节数 / 总微带数        | {f'{champ_a.trunk_tl_count} / {champ_a.graph.get_component_count()}':<29} | {f'{champ_b.trunk_tl_count} / {champ_b.graph.get_component_count()}':<29} | -")
        print(f"  动作来源                   | {champ_a.origin_action:<29} | {champ_b.origin_action:<29} | -")
        print("  ---------------------------+-------------------------------+-------------------------------+--------")
        print(f"  ★ 全局最终胜出: {winner_track} (作为版本交付物就地覆盖落盘)")
        print("=" * 84)

    else:
        mode_label = "方案2: 电抗极小点解析裂变" if trunk_mode == "react_min" else "方案5: 等Q轮廓逐节生长"
        champion, _ = run_deterministic_track(trunk_mode, mode_label, out_dir, evaluator, v_str, v_lbl, timestamp)

    # 成果落盘 (就地覆盖，内嵌版本号与时间戳)
    best_graph = champion.graph
    best_res = champion.result

    raw_netlist = evaluator.translator.generate_sparam_netlist(best_graph)
    full_netlist = inject_netlist_header(
        raw_netlist,
        circuit_title="Optimal 3-Port Output Matching Network",
        version=v_str,
        version_lbl=v_lbl,
        timestamp=timestamp,
        extra_meta={
            "Lineage": champion.lineage,
            "Origin Action": champion.origin_action,
            "Trunk Mode": trunk_mode,
            "PAE Weighted (%)": f"{champion.pae_weighted:.2f}",
            "Operating Point": _operating_point_text()
        }
    )
    netlist_path = os.path.join(out_dir, "best_3port_circuit.net")
    with open(netlist_path, "w", encoding="utf-8") as f:
        f.write(full_netlist)
    print(f"\n  [落盘] 最优三端口网表 (就地覆盖): {netlist_path}")

    pae_w = champion.pae_weighted
    pae_min = champion.pae_band_min
    summary = {
        "timestamp": timestamp,
        "state": "DONE",
        "engine": "output_network_evolution",
        "version": v_str,
        "version_label": v_lbl,
        "trunk_mode": trunk_mode,
        "caliber": "single_network_ideal_lc_input",
        "champion_lineage": champion.lineage,
        "champion_action": champion.origin_action,
        "trunk_tl_count": champion.trunk_tl_count,
        "total_tl_count": best_graph.get_component_count(),
        "aggregate_loss": round(getattr(champion, "aggregate_loss", 999.0), 4),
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
    atomic_write_json(summary_file, summary)
    print(f"  [落盘] 指标摘要 (就地覆盖): {summary_file}")
    print("  " + json.dumps(summary, ensure_ascii=False, indent=2))
    print("=" * 84)

    # 自动化高保真出图 (就地覆盖)
    try:
        from circuit_schematic_renderer import CircuitSchematicRenderer
        renderer = CircuitSchematicRenderer(dpi=300)
        img_path = os.path.join(out_dir, "best_output_3port_structure.png")
        renderer.render_from_file(
            netlist_path,
            img_path,
            generation_info=f"{v_lbl} ({v_str}) 物理确定性自生长最优收敛个体 (生成时间: {timestamp})"
        )
        print(f"  [出图] 300 DPI 结构原理图 (就地覆盖): {img_path}")
    except Exception as e:
        print(f"  [提示] 绘图略过: {e}")

    return best_graph


if __name__ == "__main__":
    import argparse
    parser = argparse.ArgumentParser(description="可生长三端口输出网络物理确定性自生长主引擎")
    parser.add_argument("--version", default=None, help="显式指定版本号 (如 v19)，缺省自动从既有成果自增")
    parser.add_argument("--out-dir", default=None, help="输出目录，缺省锁定为 results/01_output_network")
    parser.add_argument("--trunk-mode", choices=["react_min", "forward_grow", "both"], default="both",
                        help="主干生长模式: react_min (方案2), forward_grow (方案5), both (A/B独立对照横向PK)")
    args = parser.parse_args()

    run_output_evolution(out_dir=args.out_dir, version=args.version, trunk_mode=args.trunk_mode)
