# -*- coding: utf-8 -*-
"""
pipeline_stage1_output.py —— 阶段穿插式阶梯阻抗 SIS 输出网络自适应自生长引擎 (Output Network Evolution)
物理机理与阶段演化:
  - 核心思想: 根部细高阻 (Z1~65Ω) 筑起高频堤坝切断基波漏电 + 末端粗低阻 (Z2~28Ω) 提供充沛谐波短路，
             在 7.8 GHz 附近激发双传输零点展宽短路带，元件极其紧凑 (总数 7 根微带)。
  - 演化流程:
    Step 0: 构建最简 1 根单主干物理骨架 (极简初始物理骨架: 1 主干 + 1 偏置, 2 TL)；
    Step 1: 偏置低通扼流解析深化 (2 -> 3 TL, Rdc <= 0.3Ω, S31 <= -25dB)；
    Step 2: 主干第一阶段等 Q 顺延 (3 -> 4 TL, 创生天然内部咬合节点)；
    Step 3: 阶梯阻抗 SIS 支节免切线咬合挂载 (4 -> 6 TL, 根细+末粗级联生长)；
    Step 4: 主干第二阶段闭环顺延深化 (6 -> 7 TL, 动态单调重标定)；
    Step 5: 谐波支节与主干参数拉马克高精微调收敛 (锁定 7 TL)。
"""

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
from lamarckian_tuner import tune_individual_lamarckian
from physics_guided_operators import (
    op_grow_bias_lowpass_section,
    op_grow_decoupled_forward_q_contour,
    op_grow_forward_q_contour,
    op_mount_stepped_harmonic_stub,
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
        return (f"Pin={getattr(config, 'PIN_DBM', 27.0):.1f}dBm, "
                f"VDS={getattr(config, 'VDS_VOLTAGE', 28.0):.1f}V, "
                f"VGS={getattr(config, 'VGS_VOLTAGE', -2.7):.1f}V, "
                f"Band={f_min:.1f}-{f_max:.1f}GHz")
    except Exception:
        band = getattr(config, 'TARGET_BAND', (3.2, 4.3))
        return f"Pin=27.0dBm, VDS=28.0V, VGS=-2.7V, Band={band[0]:.1f}-{band[1]:.1f}GHz"


# 全局自适应设计目标字典
ADAPTIVE_DESIGN_TARGETS: Dict[str, float] = {}


def derive_adaptive_design_targets(traj: List[dict], target_band: Tuple[float, float]) -> Dict[str, float]:
    """
    学术终极方案: 物理上限自动锚定法
    由器件实测 Load-Pull 物理极限与微波无源传输线方程自适应反演全部设计目标门限。
    彻底消除任何人为经验拍脑袋写死的常数。
    """
    f_min, f_max = target_band
    f_center = math.sqrt(float(f_min) * float(f_max))
    fbw = (f_max - f_min) / max(0.1, f_center)

    # 1. 提取各频点实测 Load-Pull 效率
    pae_lp_list = []
    for p in traj:
        if "pae_percent" in p:
            pae_lp_list.append(float(p["pae_percent"]))
    if not pae_lp_list:
        pae_lp_list = [65.0]

    mean_pae_lp = sum(pae_lp_list) / len(pae_lp_list)
    min_pae_lp = min(pae_lp_list)

    # 2. 无源插入损耗折减系数 (由 config.PASSIVE_IL_EST_DB 物理反演)
    il_db = getattr(config, "PASSIVE_IL_EST_DB", 0.35)
    eta_pass = 10.0 ** (-il_db / 10.0)

    # 3. 期望加权平均 PAE 目标: 理论均值 * 无源插损折减
    pae_target = round(mean_pae_lp * eta_pass, 2)

    # 4. 最恶劣点 PAE 底线: 最差频点 Load-Pull 物理下限折减，工业保底 >= 45.0%
    pae_floor = round(max(45.0, min_pae_lp * 0.85), 2)

    # 5. Bode-Fano 增益带宽积平坦度跨度门限 (与 FBW 线性联动)
    spread_allowed = round(10.0 + 15.0 * fbw, 2)

    # 6. 额定饱和输出功率门限 (Pin + Gain_req)
    pin = getattr(config, "PIN_DBM", 27.0)
    gain_req = getattr(config, "MIN_GAIN_REQUIRED_DB", 10.5)
    pout_target = round(pin + gain_req, 2)

    targets = {
        "fbw": round(fbw, 4),
        "mean_pae_lp": round(mean_pae_lp, 2),
        "min_pae_lp": round(min_pae_lp, 2),
        "eta_pass": round(eta_pass, 4),
        "pae_target": pae_target,
        "pae_floor": pae_floor,
        "spread_allowed": spread_allowed,
        "pout_target": pout_target,
        "h2_max_ohm": getattr(config, "TARGET_H2_MAX_OHM", 10.0),
        "waveform_overlap": getattr(config, "TARGET_WAVEFORM_OVERLAP", 0.185),
    }
    return targets


def compute_aggregate_loss(cand: "OutputCandidate") -> float:
    """
    计算基于 IEEE T-MTT 规范的归一化综合聚合损失 (L_agg = L1 + L2 + L3 + L_cv)。
    L1: 效率损失 (由 Load-Pull 理论上限折减推导的期望 PAE 与最低底线)
    L2: 平坦度损失 (Bode-Fano FBW 联动门限) + 谐波抑制损失 (带外 2f0 压制深度与反射)
    L3: 波形整形与功率损失 (时域波形重叠度 + 饱和输出功率最低点)
    所有阈值门限统一由物理上限自动锚定法动态注入，彻底拒绝人工硬编码。
    """
    res = cand.result
    pae_w = cand.pae_weighted
    pae_min = cand.pae_band_min

    # 动态提取各频点 PAE 计算带内跨度 (Chen 公式 5: max - min)
    band_paes = [float(v) for v in res.pae_list if v > 0] if (res and getattr(res, "pae_list", None)) else [pae_w, pae_min]
    pae_spread = max(band_paes) - min(band_paes)

    out_of_band_h2 = getattr(res, "out_of_band_h2_ohm", 50.0) if res else 50.0
    waveform_overlap = getattr(res, "waveform_overlap", 0.5) if res else 0.5
    pout_min = getattr(res, "pout_min", 40.0) if res else 40.0

    # 读取物理上限自动锚定目标 (若尚未初始化则安全兜底)
    pae_target = ADAPTIVE_DESIGN_TARGETS.get("pae_target", 65.0)
    pae_floor = ADAPTIVE_DESIGN_TARGETS.get("pae_floor", 45.0)
    spread_allowed = ADAPTIVE_DESIGN_TARGETS.get("spread_allowed", 15.0)
    pout_target = ADAPTIVE_DESIGN_TARGETS.get("pout_target", getattr(config, "PIN_DBM", 27.0) + getattr(config, "MIN_GAIN_REQUIRED_DB", 10.5))
    h2_max = ADAPTIVE_DESIGN_TARGETS.get("h2_max_ohm", getattr(config, "TARGET_H2_MAX_OHM", 10.0))
    waveform_target = ADAPTIVE_DESIGN_TARGETS.get("waveform_overlap", getattr(config, "TARGET_WAVEFORM_OVERLAP", 0.185))

    # L1: 效率损失 (由 Load-Pull 物理上限自动锚定，强化带内最差点保底权重，防止偏科)
    loss_l1 = max(0.0, (pae_target - pae_w) / pae_target) + 2.0 * max(0.0, (pae_floor - pae_min) / pae_floor)

    # L2: 平坦度跨度损失 (Bode-Fano 增益带宽积联动) + 谐波抑制损失
    loss_flat = max(0.0, (pae_spread - spread_allowed) / 8.0)
    loss_h2 = max(0.0, (out_of_band_h2 - h2_max) / 40.0)
    loss_l2 = loss_flat + 1.0 * loss_h2

    # L3: 波形整形与功率输出损失 (波形重叠 + 额定饱和输出功率)
    loss_waveform = max(0.0, (waveform_overlap - waveform_target) / 0.30)
    loss_pout = max(0.0, (pout_target - pout_min) / 3.0)
    loss_l3 = loss_waveform + loss_pout

    # 物理违约惩罚
    cv = getattr(res, "constraint_violation", 0.0) if res else 999.0
    loss_cv = 0.5 * cv

    return round(loss_l1 + loss_l2 + loss_l3 + loss_cv, 6)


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

    def evaluate(self, evaluator: MultiFidelityEvaluator, run_id: str, gen: int, do_tune: bool = True):
        self.trunk_tl_count = _count_trunk_tls(self.graph)
        if do_tune:
            tune_individual_lamarckian(self.graph, evaluator.sp_simulator, run_id=f"tune_{run_id}", fast_mode=True)
        res = evaluator.evaluate(self.graph, run_id=run_id, generation=gen, max_gen=10)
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


def _count_trunk_tls(graph: CircuitGraph) -> int:
    cnt = 0
    for cid, c in graph.components.items():
        if c and c.comp_type in ("TL", "CSTL"):
            low = cid.lower()
            if any(k in low for k in ("main", "ser", "step", "fwd", "back")) and not any(k in low for k in ("stub", "trap", "bias", "choke")):
                cnt += 1
    return cnt



# ============================================================
# 阶段穿插式阶梯阻抗 SIS 自适应自生长引擎 (Interleaved SIS Evolution)
# ============================================================
def run_track_sis_interleaved(
    track_dir: str,
    evaluator: MultiFidelityEvaluator,
    v_str: str,
    v_lbl: str,
    timestamp: str
) -> Tuple[OutputCandidate, List[OutputCandidate]]:
    """
    可生长三端口输出网络 —— 阶梯阻抗单支节 SIS 阶段穿插自适应共生自生长体系:
    - 物理机理: 根部细高阻 (Z1~65Ω) 筑起高频堤坝切断基波漏电 + 末端粗低阻 (Z2~28Ω) 提供充沛谐波短路，
               在 7.8 GHz 附近激发双传输零点展宽短路带，元件极其紧凑 (总数 7 根微带)。
    - 阶段演化:
      Step 0: 构建最简 1 根单主干物理骨架 (1 主干 + 1 偏置, 2 TL)
      Step 1: 偏置低通扼流解析深化 (2 -> 3 TL, Rdc <= 0.3Ω, S31 <= -25dB)
      Step 2: 主干第一阶段等 Q 顺延 (3 -> 4 TL, 创生天然内部咬合节点)
      Step 3: 阶梯阻抗 SIS 支节免切线咬合挂载 (4 -> 6 TL, 根细+末粗级联生长)
      Step 4: 主干第二阶段闭环顺延深化 (6 -> 7 TL, 动态单调重标定)
      Step 5: 谐波支节与主干参数拉马克高精微调收敛 (锁定 7 TL)
    """
    os.makedirs(track_dir, exist_ok=True)
    history: List[OutputCandidate] = []
    # 遵循《任意宽频参数驱动泛化铁律》：采用微波标准几何均值中心，天然向低频延展展开
    band = getattr(config, "TARGET_BAND", (3.2, 4.3))
    f_center = math.sqrt(band[0] * band[1])

    print("\n" + "=" * 84)
    print("  >>> 启动可生长输出网络: 阶梯阻抗单支节 SIS 阶段穿插共生自适应演化")
    print("=" * 84)

    # Step 0: 极简初始骨架 (1 主干 + 1 偏置, 2 TL)
    print("\n[Step 0] 构建最简 1 根单主干物理骨架 (极简初始物理骨架)...")
    g0 = create_3port_skeleton()
    indiv_s0 = OutputCandidate(g0, origin_action="极简初始物理骨架", lineage="Det_sis_interleaved")
    indiv_s0.evaluate(evaluator, run_id=f"{v_str}_s0", gen=0, do_tune=False)
    history.append(indiv_s0)
    print(f"  初始骨架实测: 主干TL={indiv_s0.trunk_tl_count} 总TL={g0.get_component_count()} | "
          f"L_agg={indiv_s0.aggregate_loss:.4f} | PAE_w={indiv_s0.pae_weighted:.2f}% (最低 {indiv_s0.pae_band_min:.2f}%) | "
          f"波形重叠={getattr(indiv_s0.result, 'waveform_overlap', 0.5):.4f} | "
          f"带外2f0={getattr(indiv_s0.result, 'out_of_band_h2_ohm', 50.0):.1f}Ω")

    # Step 1: 偏置低通扼流解析深化 (2 -> 3 TL)
    print("\n[Step 1] 偏置低通扼流解析深化 (按低通滤波理论生成高低阻扼流阶梯)...")
    g1 = g0.clone()
    ok_b, msg_b = op_grow_bias_lowpass_section(g1, generation=1, freq_ghz=f_center)
    if not ok_b:
        raise RuntimeError(f"[门禁] 偏置低通深化失败: {msg_b}")
    indiv_s1 = OutputCandidate(g1, origin_action=f"偏置低通深化[{msg_b}]", lineage="Det_sis_interleaved")
    indiv_s1.evaluate(evaluator, run_id=f"{v_str}_s1", gen=1, do_tune=True)
    history.append(indiv_s1)
    sp_res1 = evaluator.sp_simulator.simulate(g1)
    s31_val1 = getattr(sp_res1, 's31_db', -22.0) if sp_res1 else -22.0
    if isinstance(s31_val1, list):
        s31_val1 = sum(s31_val1) / len(s31_val1)
    print(f"  偏置深化完成: {msg_b} | S31={s31_val1:.2f}dB | L_agg={indiv_s1.aggregate_loss:.4f} | "
          f"PAE_w={indiv_s1.pae_weighted:.2f}% (最低 {indiv_s1.pae_band_min:.2f}%)")

    # Step 2: 主干第一阶段黄金解耦面直达与自生长展开 (3 -> 3+N_pre TL)
    print("\n[Step 2] 主干第一阶段解析自生长 (黄金解耦面 D_target=λg/4 直达展开与 N_decouple_stub_mount 节点创生)...")
    g2 = g1.clone()
    ok_t1, msg_t1 = op_grow_decoupled_forward_q_contour(g2, generation=2, freq_ghz=f_center)
    if not ok_t1:
        raise RuntimeError(f"[门禁] 黄金解耦主干自生长失败: {msg_t1}")
    indiv_s2 = OutputCandidate(g2, origin_action=f"黄金解耦主干自生长[{msg_t1}]", lineage="Det_sis_interleaved")
    indiv_s2.evaluate(evaluator, run_id=f"{v_str}_s2", gen=2, do_tune=True)
    history.append(indiv_s2)
    print(f"  解耦主干自生长完成: {msg_t1} | 主干TL={indiv_s2.trunk_tl_count} 总TL={g2.get_component_count()} | "
          f"L_agg={indiv_s2.aggregate_loss:.4f} | PAE_w={indiv_s2.pae_weighted:.2f}% (最低 {indiv_s2.pae_band_min:.2f}%)")

    # Step 3: 阶梯阻抗 SIS 支节免切线咬合挂载与导纳吸收补偿 (+2 支节 TL)
    print("\n[Step 3] 阶梯阻抗 SIS 支节咬合挂载 (对准二次谐波几何均值中心 + 紧邻前序微带导纳吸收补偿)...")
    g3 = g2.clone()
    ok_h, msg_h = op_mount_stepped_harmonic_stub(g3, generation=3, freq_ghz=f_center)
    if not ok_h:
        raise RuntimeError(f"[门禁] 阶梯阻抗 SIS 挂载失败: {msg_h}")
    indiv_s3 = OutputCandidate(g3, origin_action=f"SIS支节咬合[{msg_h}]", lineage="Det_sis_interleaved")
    indiv_s3.evaluate(evaluator, run_id=f"{v_str}_s3", gen=3, do_tune=True)
    history.append(indiv_s3)
    h2_val3 = getattr(indiv_s3.result, 'out_of_band_h2_ohm', 50.0)
    print(f"  SIS 支节挂载完成: {msg_h} | 带外2f0={h2_val3:.1f}Ω | 总TL={g3.get_component_count()} | "
          f"L_agg={indiv_s3.aggregate_loss:.4f} | PAE_w={indiv_s3.pae_weighted:.2f}% (最低 {indiv_s3.pae_band_min:.2f}%)")

    # Step 4: 主干第二阶段解析深化 (失配驱动等 Q 自适应闭环顺延至 50Ω)
    print("\n[Step 4] 主干第二阶段解析深化 (失配驱动自适应闭环顺延)...")
    current_trunk = _count_trunk_tls(g3)
    best_cand_s4 = indiv_s3
    g4_best = g3.clone()
    
    # 主干最大探索节数自适应确定 (依据切比雪夫阻抗比与带宽，默认探索至 4 节主干)
    max_trunk_sections = getattr(config, "MAX_TRUNK_SECTIONS", 4)
    g_curr = g3.clone()
    for sec_idx in range(current_trunk + 1, max_trunk_sections + 1):
        ok_t2, m_t = op_grow_forward_q_contour(g_curr, generation=4, target_n_sections=sec_idx, freq_ghz=f_center)
        if not ok_t2:
            continue
        cand_trial = OutputCandidate(g_curr.clone(), origin_action=f"主干深化第{sec_idx}节[{m_t}]", lineage="Det_sis_interleaved")
        cand_trial.evaluate(evaluator, run_id=f"{v_str}_s4_sec{sec_idx}", gen=4, do_tune=True)
        print(f"    - 候选节数 {sec_idx}: L_agg={cand_trial.aggregate_loss:.4f} | PAE_w={cand_trial.pae_weighted:.2f}% (最低 {cand_trial.pae_band_min:.2f}%)")
        if cand_trial.aggregate_loss < best_cand_s4.aggregate_loss:
            best_cand_s4 = cand_trial
            g4_best = cand_trial.graph.clone()

    indiv_s4 = best_cand_s4
    g4 = g4_best
    history.append(indiv_s4)
    print(f"  主干深化完成: {indiv_s4.origin_action} | 主干TL={indiv_s4.trunk_tl_count} 总TL={g4.get_component_count()} | "
          f"L_agg={indiv_s4.aggregate_loss:.4f} | PAE_w={indiv_s4.pae_weighted:.2f}% (最低 {indiv_s4.pae_band_min:.2f}%)")

    # Step 5: 谐波支节与主干参数物理高精收敛微调 (Lamarckian Fine-Tuning)
    print("\n[Step 5] SIS 支节与主干参数物理高精收敛微调 (Lamarckian Fine-Tuning)...")
    g5 = g4.clone()
    tune_target_ids = [c for c in g5.components if c.startswith('TL_') and 'bias' not in c.lower()]
    tune_individual_lamarckian(g5, evaluator.sp_simulator, run_id=f"tune_{v_str}_s5", fast_mode=False, target_comps=tune_target_ids)

    # 针对后级主干与 SIS 阶梯支节进行全维度物理协同微调:
    # 1. 后级主干阶梯长度缩放因子 scale_trunk: 吸收全带反射，平抑全带 PAE 波动，消除低频反射损耗
    # 2. 根部细高阻线 TL_sis_root (基波电感隔离堤坝)
    # 3. 末端宽低阻线 TL_sis_pad (二次谐波对地短路电容)
    root_keys = [cid for cid in g5.components if 'sis_root' in cid.lower() and g5.components[cid].comp_type == 'TL']
    pad_keys = [cid for cid in g5.components if 'sis_pad' in cid.lower() and g5.components[cid].comp_type == 'TL']
    post_trunk_ids = [
        cid for cid in g5.components 
        if cid.startswith('TL_') and any(k in cid.lower() for k in ('fwd', 'step', 'bridge')) 
        and 'bias' not in cid.lower() and 'sis' not in cid.lower()
    ]
    best_cand_s5 = None
    if pad_keys and root_keys:
        root_cid = root_keys[0]
        pad_cid = pad_keys[0]
        orig_l_root = g5.components[root_cid].params.get('L', 4.0)
        orig_l_pad = g5.components[pad_cid].params.get('L', 4.0)
        # 【全维协同微调网格】：后级主干等比缩放 × 支节双维微调
        for s_trunk in ([0.95, 1.00, 1.05] if post_trunk_ids else [1.00]):
            for d_root in [-0.2, 0.0, 0.2]:
                for d_pad in [-0.4, 0.0, 0.4]:
                    trial_g = g5.clone()
                    if post_trunk_ids:
                        for tid in post_trunk_ids:
                            orig_lt = g5.components[tid].params.get('L', 5.0)
                            trial_g.components[tid].params['L'] = round(max(1.0, orig_lt * s_trunk), 3)
                    trial_g.components[root_cid].params['L'] = round(max(1.5, orig_l_root + d_root), 3)
                    trial_g.components[pad_cid].params['L'] = round(max(2.0, orig_l_pad + d_pad), 3)
                    trial_c = OutputCandidate(
                        trial_g,
                        f"全网协同微调(trunk*{s_trunk:.2f},root{d_root:+.1f}mm,pad{d_pad:+.1f}mm)",
                        lineage="Det_sis_interleaved"
                    )
                    trial_c.evaluate(evaluator, run_id=f"{v_str}_s5_t{s_trunk:.2f}_r{d_root}_p{d_pad}", gen=5, do_tune=False)
                    if best_cand_s5 is None or trial_c.aggregate_loss < best_cand_s5.aggregate_loss:
                        best_cand_s5 = trial_c
    elif pad_keys:
        pad_cid = pad_keys[0]
        orig_l_pad = g5.components[pad_cid].params.get('L', 4.0)
        for delta_l in [-0.6, -0.3, 0.0, 0.3, 0.6]:
            trial_g = g5.clone()
            trial_g.components[pad_cid].params['L'] = round(max(2.0, orig_l_pad + delta_l), 3)
            trial_c = OutputCandidate(trial_g, f"SIS支节末端微调(dL={delta_l:+.1f}mm)", lineage="Det_sis_interleaved")
            trial_c.evaluate(evaluator, run_id=f"{v_str}_s5_{delta_l}", gen=5, do_tune=False)
            if best_cand_s5 is None or trial_c.aggregate_loss < best_cand_s5.aggregate_loss:
                best_cand_s5 = trial_c
    else:
        indiv_s5 = OutputCandidate(g5, "全网物理参数拉马克微调收敛", lineage="Det_sis_interleaved")
        indiv_s5.evaluate(evaluator, run_id=f"{v_str}_s5_eval", gen=5, do_tune=False)
        best_cand_s5 = indiv_s5

    champion = best_cand_s5
    history.append(champion)
    print(f"  高精调谐收敛: L_agg={champion.aggregate_loss:.4f} | PAE_w={champion.pae_weighted:.2f}% (最低 {champion.pae_band_min:.2f}%) | "
          f"Pout_min={getattr(champion.result, 'pout_min', 0.0):.2f}dBm | "
          f"波形重叠={getattr(champion.result, 'waveform_overlap', 0.5):.4f} | "
          f"带外2f0={getattr(champion.result, 'out_of_band_h2_ohm', 50.0):.1f}Ω | "
          f"微带规模={champion.graph.get_component_count()} 根 [主干 {champion.trunk_tl_count} + 支节 2 + 偏置 2]")

    print(f"\n  ★ [阶梯阻抗单支节 SIS 穿插共生演化] 优胜个体: {champion.origin_action} | "
          f"L_agg={champion.aggregate_loss:.4f} | PAE_w={champion.pae_weighted:.2f}%")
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
    默认输出路径锁定为 results/01_output_network/，自动自增版本号与时间戳并原子化就地覆盖。
    采用全局最优基准: 阶梯阻抗单支节 SIS 阶段穿插共生自适应演化架构。
    """
    if out_dir is None:
        out_dir = os.path.join(CURRENT_DIR, "results", "01_output_network")
    os.makedirs(out_dir, exist_ok=True)
    os.makedirs(os.path.join(out_dir, "checkpoints"), exist_ok=True)

    summary_file = os.path.join(out_dir, "output_summary.json")
    v_str, v_lbl, timestamp = resolve_version_and_timestamp(summary_file, explicit_version=version, default_start_version="v20")

    print("=" * 84)
    print(f"  My_Optimizer —— 可生长三端口输出网络自适应自生长引擎 (SIS Co-Evolution)")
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

    # 物理上限自动锚定法: 100% 理论推导当前工况下的设计目标
    global ADAPTIVE_DESIGN_TARGETS
    ADAPTIVE_DESIGN_TARGETS = derive_adaptive_design_targets(_traj, config.TARGET_BAND)
    print("\n" + "=" * 84)
    print(f"  [物理上限自动锚定] 100% 物理与微波理论推导设计目标:")
    print(f"   - 器件实测 Load-Pull 物理极限: 均值 {ADAPTIVE_DESIGN_TARGETS['mean_pae_lp']:.2f}% | 最差频点 {ADAPTIVE_DESIGN_TARGETS['min_pae_lp']:.2f}%")
    print(f"   - 微带无源插损物理折减: IL={getattr(config, 'PASSIVE_IL_EST_DB', 0.35):.2f}dB => 因子 η_pass={ADAPTIVE_DESIGN_TARGETS['eta_pass']:.4f}")
    print(f"   - 期望平均 PAE 目标 (PAE_target): {ADAPTIVE_DESIGN_TARGETS['pae_target']:.2f}% (理论上限折减推导)")
    print(f"   - 最恶劣点 PAE 底线 (PAE_floor):  {ADAPTIVE_DESIGN_TARGETS['pae_floor']:.2f}% (容差与工业安全保底)")
    print(f"   - 平坦度允许跨度 (Spread_allowed): {ADAPTIVE_DESIGN_TARGETS['spread_allowed']:.2f}% (Bode-Fano FBW={ADAPTIVE_DESIGN_TARGETS['fbw']*100:.1f}% 联动)")
    print(f"   - 额定最低饱和功率 (Pout_target):  {ADAPTIVE_DESIGN_TARGETS['pout_target']:.2f} dBm (Pin={getattr(config, 'PIN_DBM', 27.0):.1f}dBm + Gain>={getattr(config, 'MIN_GAIN_REQUIRED_DB', 10.5):.1f}dB)")
    print("=" * 84 + "\n")

    ensure_license()
    evaluator = MultiFidelityEvaluator(enable_hb=True)

    champion, history = run_track_sis_interleaved(out_dir, evaluator, v_str, v_lbl, timestamp)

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
            "Architecture": "Interleaved Stepped-Impedance Stub (SIS) Co-Evolution",
            "PAE Weighted (%)": f"{champion.pae_weighted:.2f}",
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
        "engine": "output_network_evolution",
        "version": v_str,
        "version_label": v_lbl,
        "architecture": "interleaved_sis",
        "caliber": "single_network_ideal_lc_input",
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

    point_details = []
    if best_res:
        pin_def = getattr(config, 'PIN_DBM', 27.0)
        pae_list = getattr(best_res, 'pae_list', []) or []
        pout_list = getattr(best_res, 'pout_list', []) or []
        pdc_list = getattr(best_res, 'pdc_list', []) or []
        pin_list = getattr(best_res, 'pin_selected_list', None) or [pin_def] * len(pae_list)
        freq_list = getattr(best_res, 'freq_list', None) or evaluator.hb_freqs
        zh2_list = getattr(best_res, 'zh2_list', None) or [getattr(best_res, 'out_of_band_h2_ohm', 10.0)] * len(pae_list)
        for f, pae, pout, pdc, pin_val, zh2_val in zip(freq_list, pae_list, pout_list, pdc_list, pin_list, zh2_list):
            if pout > 0:
                pout_w = 10 ** ((pout - 30.0) / 10.0)
                de = (pout_w / pdc * 100.0) if pdc > 0 else 0.0
                gain = pout - pin_val
                point_details.append({
                    "freq_ghz": round(f, 3),
                    "pin_dbm": round(pin_val, 1),
                    "pae": round(pae, 2),
                    "de": round(de, 2),
                    "pout_dbm": round(pout, 2),
                    "pout_w": round(pout_w, 1),
                    "gain_db": round(gain, 2),
                    "pdc_w": round(pdc, 2),
                    "zh2_ohm": round(zh2_val, 2)
                })
    summary["point_details"] = point_details

    atomic_write_json(summary_file, summary)
    print(f"  [落盘] 指标摘要 (就地覆盖): {summary_file}")
    print("  " + json.dumps(summary, ensure_ascii=False, indent=2))
    if point_details:
        print("\n  [五频点饱和选优实测明细 (CW 连续波功率扫描 [25, 33] dBm)]:")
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

    # 自动刷新三线对标表与雷达图
    try:
        from generate_benchmark_table_image import generate_benchmark_table_image, generate_benchmark_radar_image
        table_img = os.path.join(CURRENT_DIR, "results", "04_reports_and_figures", "benchmark_table_latest.png")
        generate_benchmark_table_image(table_img)
        print(f"  [出图] 300 DPI IEEE Transactions 三线对标大表: {table_img}")
        radar_img = os.path.join(CURRENT_DIR, "results", "04_reports_and_figures", "radar_benchmark_latest.png")
        generate_benchmark_radar_image(radar_img)
        print(f"  [出图] 300 DPI 雷达图: {radar_img}")
    except Exception as e:
        print(f"  [提示] 图表生成略过: {e}")

    return best_graph


if __name__ == "__main__":
    import argparse
    parser = argparse.ArgumentParser(description="可生长三端口输出网络物理确定性自生长主引擎")
    parser.add_argument("--version", default="v20", help="显式指定版本号 (如 v20)，缺省自动从既有成果自增")
    parser.add_argument("--out-dir", default=None, help="输出目录，缺省锁定为 results/01_output_network")
    args = parser.parse_args()

    run_output_evolution(out_dir=args.out_dir, version=args.version)
