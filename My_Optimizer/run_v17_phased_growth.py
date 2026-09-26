# -*- coding: utf-8 -*-
"""
run_v17_phased_growth.py —— 版本十七 物理三阶段定向三端口生长器 (V17 Phased Growth Planner)

【版本十七核心】模拟人工传统三步时序 + 整体框架层修正:
  阶段 A (偏置基地):  真实偏置微带+去耦电容最先由演化长出, 仅保证 直流连通 + 基波高阻 + 三指标达标即停
                      (|Z_drain(2f0)|<4Ω + 射频不泄漏进电源 s31<-25dB + 基波不被扰动)
  阶段 B (主干阶梯):  主干阶梯裂变围绕偏置网络, 三条件联合达标即停
                      (漏极基波负载线 |Z_drain(f0)-Ropt(f)|/|Ropt(f)|<20% + Pout_min>=40.5dBm
                       且连续两裂变步无实质增益<0.1dBm + 插损连续两步变化<0.02dB 收敛)
                      主干不追求单点PAE最优, 达标即止, 留拓扑余量给谐波整形
  阶段 C (偏置深化):  只把偏置线深化为 2f0 短路器, 不再外挂独立谐波支节 (见下)
  全程贯穿:
    - 目标解耦 + ε-非支配 Pareto 前沿 (不把谐波优但PAE暂低的支配型个体提前杀死)
    - 束搜索多谱系并行生长 + 分歧回溯重播种 (废除连续2步无增益即收敛)
    - 前三阶段均以物理目标达成驱动阶段切换, 不用 step 号硬切剧本 (遵守铁律)

【2026-09-26 取证诊断后的两项框架修正】
  1) 撤支线: diag_v17_stub_rematch.py 判决 —— 1.8~3.6 GHz (2:1 倍频程) 内, 任何能把全带
     |Z(2f0)| 压到 <8Ω 的开路支节都会把基波匹配拉崩 (PAE_w 56~60% → 17~39%), 且主干再匹配
     也救不回来。独立谐波支节是物理死路, 宽带 2f0 短路必须由主干多节阶梯 + 偏置线共同承担。
  2) 修主干假达标: 首跑的三条件里, "Ropt 偏差"用 |S11| 线性模当代理 (恒 ≈0.09 必达标),
     "S21 收敛"含恒真分支, "TL 计数"把偏置线也数进去 —— 三条同时失效, 使主通路仅 1 节
     (TL_main) 就被判"主干成熟", 这才是 PAE 上不去的真因。

默认最终裁判: 与版本十五真实双网基线 (带内平均PAE 58.72% / 最低 53.68%) 对比, 未超越则判假性收敛。
"""

import os
import sys
import copy
import time
import json
import random
from datetime import datetime
from typing import Dict, List, Optional, Tuple

CURRENT_DIR = os.path.dirname(os.path.abspath(__file__))
CORE_DIR = os.path.join(CURRENT_DIR, "core")
if CORE_DIR not in sys.path:
    sys.path.insert(0, CORE_DIR)

from circuit_graph import CircuitGraph, ComponentNode, NetNode, create_3port_skeleton
from multi_fidelity_evaluator import MultiFidelityEvaluator, MultiFidelityResult
from lamarckian_tuner import tune_individual_lamarckian
from physics_guided_operators import (
    op_split_main,
    op_physics_guided_prune,
    _can_split_series_segment,
    get_target_impedance,
    get_protected_components,
)
from license_manager import ensure_license

if sys.stdout:
    try:
        sys.stdout.reconfigure(encoding='utf-8', errors='replace', line_buffering=True)
    except Exception:
        pass


# ============================================================
# 配置
# ============================================================
ROPT_TOL = 0.20              # 主干达标: 全带 |Z_drain(f0)-Ropt(f)|/|Ropt(f)| < 20%
POUT_MAINTRUNK_DBM = 40.5    # 主干达标 Pout_min
S21_STABLE_DB = 0.02         # 主干达标: 连续两步裂变插损变化 < 0.02dB 视为插损收敛
Z_H2_BIAS_DONE_OHM = 4.0     # 偏置基地达标: |Z_drain(2f0)| < 4Ω
S31_BIAS_DONE_DB = -25.0     # 偏置基地达标: 射频不泄漏进电源
BIAS_N_TRIES = 6             # 偏置逃生阀: 试 N 次仍压不下 2f0 -> 主动提醒并记录
CLASSF_ANGLE_WINDOW = 30.0   # 连续模式容许窗 (度): 谐波目标谱允许 ±30° 圆弧窗
MIN_TRUNK_STEPS = 3          # 主干拓扑成熟硬门: 至少 3 段主干微带才谈宽带阶梯, 防 TL=2 稀疏骨架过早达标


def _collect_objective_vector(res: MultiFidelityResult, f4_val: float) -> Dict[str, float]:
    """目标解耦: 把 eval 的合并在外层解耦为 4 个独立目标向量 (均越小越好)。"""
    pae_w = getattr(res, 'pae_weighted', 0.0)
    pout_min = getattr(res, 'pout_min', 35.0)
    pae_band_min = min(
        getattr(res, 'pae_18', pae_w), getattr(res, 'pae_225', pae_w),
        getattr(res, 'pae_27', pae_w), getattr(res, 'pae_315', pae_w),
        getattr(res, 'pae_36', pae_w))
    # f1: -PAE (最大化加权PAE) ; f2: -Pout_min ; f3: -pae_band_min ; f4: 谐波偏离度
    return {
        "f1": -pae_w,
        "f2": -pout_min,
        "f3": -pae_band_min,
        "f4": f4_val,
    }


def _dominates(obj_a: Dict[str, float], obj_b: Dict[str, float], eps: float = 0.01) -> bool:
    """ε-非支配: a 支配 b 当且仅当 a 在每一维都不劣于 b 至少 eps 且至少一维严格更优。"""
    keys = ["f1", "f2", "f3", "f4"]
    a_no_worse = all(obj_a[k] <= obj_b[k] + eps for k in keys)
    a_strict = any(obj_a[k] < obj_b[k] - eps for k in keys)
    return a_no_worse and a_strict


def _non_dominated_front(cands: List['V17Candidate']) -> List['V17Candidate']:
    """返回 ε-非支配前沿个体 (进化器内置 Pareto 前沿维护)。"""
    front = []
    for c in cands:
        dominated = any(other is not c and _dominates(other.obj, c.obj) for other in cands)
        if not dominated:
            front.append(c)
    return front


class V17Candidate:
    """版本十七候选个体: 持有一张图 + 解耦目标向量 + 多谱系谱系标记。"""
    def __init__(self, graph: CircuitGraph, origin_action: str = "Init", lineage: str = "L0"):
        self.graph = graph
        self.origin_action = origin_action
        self.lineage = lineage
        self.result: Optional[MultiFidelityResult] = None
        self.obj: Dict[str, float] = {"f1": 999, "f2": 999, "f3": 999, "f4": 999}
        self.zh2_ohm: float = 999.0
        self.s31_band: float = 999.0
        self._evaluated = False

    @property
    def tl_count(self) -> int:
        """主干成熟计数: 仅统计主 RF 通路 (Drain→RF_Out) 上的串联微带段。

        修复版本十七首跑假达标: 原实现直接调 graph.get_component_count() 把所有 TL 一并计入
        (含偏置扼流线、偏置低Q段、谐波支节), 导致主通路实际只有 1 节时 tl_count 已报 6,
        MIN_TRUNK_STEPS=3 的拓扑成熟硬门形同虚设, 主干一次未裂变即被判成熟。
        """
        main_comps = self.graph.get_rf_main_path_components()
        return sum(
            1 for c_id in main_comps
            if self.graph.components[c_id].comp_type == 'TL'
            and 'bias' not in c_id.lower()
        )

    def evaluate(self, evaluator: MultiFidelityEvaluator, run_id: str, step: int, pre_tuned: bool = False):
        """完整评估: 拉马克精调 + 5黄金频点大信号 HB + 目标解耦向量。"""
        if not pre_tuned:
            tune_individual_lamarckian(self.graph, evaluator.sp_simulator,
                                       run_id=f"tune_{run_id}", fast_mode=False)
        self.result = evaluator.evaluate(self.graph, run_id=run_id, generation=step, max_gen=12)
        if not self.result or not self.result.success:
            self.obj = {"f1": 999, "f2": 999, "f3": 999, "f4": 999}
            return
        f4_val = getattr(self.result, 'f4', 0.5)
        self.obj = _collect_objective_vector(self.result, f4_val)
        self.zh2_ohm = f4_val * 50.0 if f4_val is not None else 999.0
        self.s31_band = getattr(self.result, 'mean_s31_band', 999.0)
        self._evaluated = True


def _pae_band_min(res) -> float:
    pae_w = getattr(res, 'pae_weighted', 0.0)
    return min(getattr(res, 'pae_18', pae_w), getattr(res, 'pae_225', pae_w),
               getattr(res, 'pae_27', pae_w), getattr(res, 'pae_315', pae_w),
               getattr(res, 'pae_36', pae_w))


# ============================================================
# 阶段 A: 偏置基地 (阶段 I —— 偏置物理实体最先落成)
# ============================================================
def _bias_stage_done(cand: V17Candidate) -> Tuple[bool, str]:
    """偏置基地三指标达标即停: |Z(2f0)|<4Ω + s31<-25dB + 基波不被扰动(漏极基波S11 不被偏置拉差)."""
    if not cand._evaluated:
        return False, "未评估"
    zh2 = cand.zh2_ohm
    s31 = cand.s31_band
    s11 = getattr(cand.result, 'mean_s11_band', 0.0)
    # 基波不被扰动: 主通路反射应处于可接受区, 偏置加载不破坏 (取 -8dB 作为"未破坏"软化判据)
    harm_ok = zh2 < Z_H2_BIAS_DONE_OHM
    iso_ok = s31 <= S31_BIAS_DONE_DB
    load_ok = s11 <= -8.0
    done = harm_ok and iso_ok and load_ok
    reason = f"|Z(2f0)|={zh2:.1f}Ω{'<4' if harm_ok else '≥4'} s31={s31:.1f}dB{'<-25' if iso_ok else '>=-25'} S11={s11:.1f}dB"
    return done, reason


def _run_bias_stage(evaluator, run_id, step, root_cand):
    """阶段 A: 从理想DC占位长出真实偏置微带+电容. 复用版本十六偏置双节低Q + 多节协同调谐."""
    print("\n" + "=" * 78)
    print(f"  阶段 A [偏置基地]: 从理想 DC 占位长出真实偏置微带+电容, 三指标达标即停")
    print("=" * 78)
    from run_directed_graph_growth import op_tune_bias_choke, op_split_bias_dual_stage

    current = root_cand
    # 记录偏置逃生阀: 若偏置试 N 次仍压不下 2f0, 必须主动提醒
    bias_failed_count = 0
    for trial in range(1, BIAS_N_TRIES + 1):
        ok, reason = _bias_stage_done(current)
        if ok:
            return current, True, f"偏置基地三指标达标({reason})"
        if bias_failed_count >= BIAS_N_TRIES:
            break
        # 派生偏置生长候选竞争
        variants = []
        for action_name, fn in [
            ("偏置双节低Q", op_split_bias_dual_stage),
            ("偏置协同调谐", op_tune_bias_choke),
        ]:
            for tr in range(2):
                g = current.graph.clone()
                ok_a, msg = fn(g, generation=step)
                if ok_a:
                    c = V17Candidate(g, origin_action=f"[阶段A]{action_name}: {msg}", lineage=current.lineage)
                    c.evaluate(evaluator, run_id=f"{run_id}_bias{trial}_{tr}", step=step)
                    variants.append(c)
        if not variants:
            bias_failed_count += 1
            current = current
            print(f"  [阶段A 试{trial}] 无可合法偏置生长动作 (累计逃生阀计数 {bias_failed_count})")
            if bias_failed_count >= BIAS_N_TRIES:
                break
            continue
        # 偏好: 选 谐波最多压下去 且 不破坏基波 的偏置变体 (偏置只干三件事, 不做整体PAE顶格)
        def _bias_score(c):
            harm_pen = max(0.0, c.zh2_ohm - Z_H2_BIAS_DONE_OHM)
            iso_pen = max(0.0, S31_BIAS_DONE_DB - c.s31_band)
            s11_pen = max(0.0, getattr(c.result, 'mean_s11_band', 0.0) + 8.0)
            return 0.0 if not c._evaluated else (harm_pen * 1.0 + max(0, iso_pen) * 0.3 + max(0, s11_pen) * 0.2)
        variants.sort(key=_bias_score)
        best = variants[0]
        ok, reason = _bias_stage_done(best)
        improvement = True
        # 允许在未完全达标时渐进采纳轻度改善, 避免死循环
        if not current._evaluated or best._evaluated:
            if best._evaluated and current._evaluated:
                cur_zh2 = current.zh2_ohm
                improvement = best.zh2_ohm < cur_zh2 - 0.5 or (not ok)
                if ok:
                    improvement = True
            else:
                improvement = best._evaluated
        if improvement and best._evaluated:
            current = best
        if ok:
            return current, True, f"阶段A偏置三指标达标({reason}) Try{trial}"
        bias_failed_count = bias_failed_count if not best._evaluated else bias_failed_count

    # 逃生阀: 主动提醒并记录
    zh2 = current.zh2_ohm if current._evaluated else 999.0
    print("[版本十七-逃生阀] [提醒] 偏置双节深化压 2f0 试了多次仍未压到 <4Ω。依据决策: 不静默强制放行独立支节, "
          "记录此 case 交由项目负责人柳锐凯决定下一步。当前 |Z(2f0)|=%.1fΩ" % zh2)
    return current, False, f"偏置试{BIAS_N_TRIES}次仍压不下2f0(逃生阀提醒, 当前{zh2:.1f}Ω)"


# ============================================================
# 阶段 B: 主干阶梯 (三条件达标即停, 不追求单点PAE最优)
# ============================================================
def _max_ropt_rel_deviation(cand: V17Candidate) -> Optional[float]:
    """全带 |Z_drain(f0) - Ropt(f)| / |Ropt(f)| 相对偏差最大值 (A+B 混合口径)。

    真值来源: HB 频谱直接提取的漏极基波复阻抗 (MultiFidelityResult.z_drain_f0_by_freq)。
    该网络为线性无源网络, Z = V_d(f0)/I_d(f0) 与激励功率无关, 是干净的负载线真值。

    修复版本十七首跑假达标: 原实现拿带内 |S11| 线性模当代理 (S11=-20.4dB → 恒返回 0.095),
    对任何"透明直通线"都判达标, 完全不反映漏极看到的基波负载。诊断已坐实该代理使主干
    1 节即停 (主通路实际只有 TL_main 一根)。
    """
    if not cand._evaluated or not cand.result:
        return None
    z_map = getattr(cand.result, 'z_drain_f0_by_freq', None) or {}
    if not z_map:
        return None
    devs = []
    for f, z_drain in z_map.items():
        r_t, x_t = get_target_impedance(f)
        z_target = complex(r_t, x_t)
        if abs(z_target) < 1e-6:
            continue
        devs.append(abs(z_drain - z_target) / abs(z_target))
    if not devs:
        return None
    return max(devs)


def _trunk_stage_done(cand: V17Candidate, prev_pout_min: float, prev_s21: Optional[float],
                      pout_flag: int, s21_flag: int) -> Tuple[bool, bool, int, int, str]:
    """阶段 B 三条件联合达标即停. 返回 (done, 有实质增益, pout_flag, s21_flag, detail)."""
    if not cand._evaluated:
        return False, False, pout_flag, s21_flag, "未评估"
    res = cand.result
    pout_min = getattr(res, 'pout_min', 0.0)
    s21 = getattr(res, 'mean_s21_band', -99.0)
    pae_w = getattr(res, 'pae_weighted', 0.0)

    # 条件2: 功率与带宽达标, 且连续两步裂变不再带来实质增益(<0.1dBm)
    real_gain = (pout_min - prev_pout_min) > 0.1 if prev_pout_min is not None else True
    pout_flag = 0 if real_gain else pout_flag + 1
    pout_ok = pout_min >= POUT_MAINTRUNK_DBM
    gain_converge = pout_flag >= 2

    # 条件3: 插损收敛 —— 连续两步裂变的插损变化 < 0.02dB (结构性收敛), 而非命中某个绝对带。
    #   修复版本十七首跑假达标: 原式 `-0.45 <= s21 <= -0.20 or (s21 > -0.20)` 的后半段恒为真
    #   (实测 S21≈-0.15dB 永远 > -0.20), 条件3形同虚设。
    s21_stable = prev_s21 is not None and abs(s21 - prev_s21) < S21_STABLE_DB
    s21_flag = s21_flag + 1 if s21_stable else 0
    s21_ok = s21_flag >= 2

    # 条件1: 漏极基波负载线达标 (真值 |Z_drain(f0)-Ropt(f)|/|Ropt(f)|)
    z_dev = _max_ropt_rel_deviation(cand)
    ropt_ok = z_dev is not None and z_dev <= ROPT_TOL

    # 拓扑成熟硬门: 至少 3 段主干微带才谈宽带阶梯, 防稀疏骨架过早达标
    tl_ok = cand.tl_count >= MIN_TRUNK_STEPS

    show_z = z_dev if z_dev is not None else float('nan')
    detail = (f"Ropt偏差={show_z:.3f} Pout={pout_min:.2f}dBm(连续无增益{pout_flag}) "
              f"S21={s21:.3f}dB(稳定{s21_flag}) PAE_w={pae_w:.1f}% 主干TL={cand.tl_count}")
    done = ropt_ok and pout_ok and gain_converge and s21_ok and tl_ok
    return done, real_gain, pout_flag, s21_flag, detail


def _run_trunk_stage(evaluator, run_id, step, bias_base, lineage):
    """阶段 B: 主干阶梯围绕偏置网络布局, 三条件达标即止, 留拓扑余量给谐波整形."""
    print("\n" + "=" * 78)
    print(f"  阶段 B [主干阶梯]: 围绕偏置网络, 单调宽→窄阻抗阶梯, 达标即止(不追单点PAE最优)")
    print("=" * 78)

    beam: List[V17Candidate] = [bias_base]
    best: V17Candidate = copy.deepcopy(bias_base)
    best_pout = getattr(best.result, 'pout_min', 0.0) if best._evaluated else 0.0
    prev_s21 = getattr(best.result, 'mean_s21_band', None) if best._evaluated else None
    pout_flag = 0
    s21_flag = 0
    max_trunk_steps = 10

    for s in range(1, max_trunk_steps + 1):
        # 评估当前 beam 最优
        cur_top = beam[0]
        done, real_gain, pout_flag, s21_flag, detail = _trunk_stage_done(
            cur_top, best_pout, prev_s21, pout_flag, s21_flag)
        if done:
            return best, True, f"主干三条件达标({detail})"
        if cur_top._evaluated:
            cp = getattr(cur_top.result, 'pout_min', 0.0)
            best_pout = max(best_pout, cp)
            prev_s21 = getattr(cur_top.result, 'mean_s21_band', prev_s21)

        # 派生主干裂变变体 (多切分比例)
        pool: List[V17Candidate] = []
        for parent in beam:
            for tr in range(3):
                g = parent.graph.clone()
                ok_sp, msg_sp = op_split_main(g, generation=step + s, mismatch_profile='FLAT')
                if ok_sp:
                    c = V17Candidate(g, origin_action=f"[阶段B]主干裂变: {msg_sp}", lineage=lineage)
                    c.evaluate(evaluator, run_id=f"{run_id}_trunk{s}_{tr}", step=step + s, pre_tuned=False)
                    pool.append(c)
            # 允许轻微尺寸精调保留
            g_t = parent.graph.clone()
            c_t = V17Candidate(g_t, origin_action=f"[阶段B]尺寸精调", lineage=lineage)
            c_t.evaluate(evaluator, run_id=f"{run_id}_trunk_tune{s}", step=step + s, pre_tuned=False)
            pool.append(c_t)

        # 非支配 + 结构化筛选
        front = _non_dominated_front(pool)
        if not front:
            # 全部支配失败 -> 用 -f1(PAE) 兜底保留
            pool.sort(key=lambda c: c.obj["f1"])
            front = pool[:min(3, len(pool))]
        # 保留 top-3 前沿
        beam = front[:3]

        top = beam[0]
        if top._evaluated and top.obj["f1"] < best.obj["f1"] - 0.01 and top.obj["f2"] < best.obj["f2"] - 0.01:
            best = copy.deepcopy(top)
        elif top._evaluated and top.obj["f1"] < best.obj["f1"]:
            # PAE 提升亦记入 best (带内一致性并行考察)
            best = copy.deepcopy(top)
        # 推进
        b_res = best.result
        print(f"  [阶段B s{s}] 主干TL={best.tl_count} PAE_w={getattr(b_res,'pae_weighted',0):.1f}% "
              f"Pout={getattr(b_res,'pout_min',0):.2f}dBm | {detail}")

    return best, False, "主干达到最大步数, 转阶段C联合深化"


# ============================================================
# 阶段 C: 偏置深化 (偏置线深化为 2f0 短路器; 独立谐波支节已撤除)
# ============================================================
def _run_harmonic_stage(evaluator, run_id, step, trunk_base, lineage):
    """阶段 C: 偏置线深化为 2f0 短路器 (独立谐波支节已由诊断判决撤除)."""
    print("\n" + "=" * 78)
    print(f"  阶段 C [偏置深化]: 偏置线深化为 2f0 短路器 (连续模式±{CLASSF_ANGLE_WINDOW:.0f}°容许窗; 独立支节已撤)")
    print("=" * 78)

    current = copy.deepcopy(trunk_base)
    max_harm_steps = 8
    prev_zh2 = current.zh2_ohm if current._evaluated else 999.0
    prev_pae_w = getattr(current.result, 'pae_weighted', 0.0) if current._evaluated else 0.0

    for s in range(1, max_harm_steps + 1):
        pool: List[V17Candidate] = []
        # 【版本十七 撤支线 (2026-09-26 取证诊断判决)】不再生长独立谐波支节。
        # 判决实验 diag_v17_stub_rematch.py 实测: 在 1.8~3.6 GHz (2:1 倍频程) 内, 任何能把
        # 全带 |Z(2f0)| 压到 <8Ω 的开路支节都会把基波匹配彻底拉崩 (PAE_w 从 56~60% 崩到 17~39%),
        # 且"主干再匹配"也救不回来 —— 不存在 zh2_weighted<=6Ω 且 PAE 可接受的配置。
        # 结论: 宽带 2f0 短路不是靠外挂支节解决的, 必须由主干多节阶梯 + 偏置线共同承担。
        # 因此阶段 C 只做"偏置线深化为 2f0 短路器", 把拓扑自由度留给主干。
        from run_directed_graph_growth import op_tune_bias_choke
        for tr in range(2):
            g = current.graph.clone()
            ok_b, msg_b = op_tune_bias_choke(g, generation=step + s)
            if ok_b:
                c = V17Candidate(g, origin_action=f"[阶段C]偏置深化: {msg_b}", lineage=lineage)
                c.evaluate(evaluator, run_id=f"{run_id}_harm_bias{s}_{tr}", step=step + s)
                pool.append(c)
        # 保留当前 (精调)
        c_t = V17Candidate(current.graph.clone(), origin_action="[阶段C]保持精调", lineage=lineage)
        c_t.evaluate(evaluator, run_id=f"{run_id}_harm_keep{s}", step=step + s)
        pool.append(c_t)

        if not pool:
            break

        # 多目标选择: 优先非支配, 其次谐波提升
        front = _non_dominated_front(pool)
        candidates = front if front else pool

        def _harm_score(c):
            if not c._evaluated:
                return 999
            zh2 = c.zh2_ohm
            pae_w = getattr(c.result, 'pae_weighted', 0.0)
            return max(0.0, zh2 - 4.0) * 1.0 - (pae_w / 100.0)
        candidates.sort(key=_harm_score)
        best_harm = candidates[0]

        # -> 采纳判据: 修复优先级错误 + 拒绝评估异常(PAE<5%的欺骗性"0Ω") + 拒绝仅微降0.x的伪进步
        zh2_new = best_harm.zh2_ohm
        pae_new = getattr(best_harm.result, 'pae_weighted', 0.0)
        eval_sane = best_harm._evaluated and pae_new >= 5.0
        adopt = eval_sane and (zh2_new <= 4.0 or zh2_new <= prev_zh2 - 0.5)
        if adopt and zh2_new < prev_zh2:
            prev_zh2 = zh2_new
            current = best_harm
            print(f"  [阶段C s{s}] 采纳{best_harm.origin_action.split(':')[0]} |Z(2f0)|={zh2_new:.1f}Ω PAE_w={pae_new:.1f}% TL={best_harm.tl_count}")
            if zh2_new <= 4.0:
                if pae_new >= prev_pae_w - 3.5:
                    return current, True, f"谐波深化达标(|Z(2f0)|={zh2_new:.1f}Ω<4, PAE保持{pae_new:.1f}%)"
                prev_pae_w = max(prev_pae_w, pae_new)
            else:
                prev_pae_w = max(prev_pae_w, pae_new)
        else:
            # 无实质改善或评估异常, 保留当前节点, 防死循环
            break

    zh2_final = current.zh2_ohm if current._evaluated else 999.0
    pae_final = getattr(current.result, 'pae_weighted', 0.0) if current._evaluated else 0.0
    harm_ok = (zh2_final <= 4.0 and pae_final >= 5.0)
    return current, harm_ok, f"阶段C{'达标' if harm_ok else '未达谐波目标'}(|Z(2f0)|={zh2_final:.1f}Ω, PAE_w={pae_final:.1f}%)"


# ============================================================
# 联合整体精调 (阶段 #57 内层闭环): 三器官同评价器, 配平对原子提交
# ============================================================
def _run_joint_tune(evaluator, run_id, step, cand_in):
    """联合精调: 主干+偏置+谐波作为单一整体共享评价器做最后一轮联合微调, 跨器官耦合收敛."""
    print("\n" + "=" * 78)
    print("  阶段 D [联合精调]: 三器官单一整体, 配平对原子提交, 非支配检测跨器官协同")
    print("=" * 78)

    best_cand = copy.deepcopy(cand_in)
    prev_pae = getattr(best_cand.result, 'pae_weighted', 1.0) if best_cand._evaluated else 1.0
    max_joint = 6
    no_improve_streak = 0
    for s in range(1, max_joint + 1):
        # 原子配平对: 尺寸精调 + 偏置深化 + 谐波支节A/B 作为整体候选池
        cands = []
        # 变体1: 联合尺寸精调
        g1 = best_cand.graph.clone()
        c1 = V17Candidate(g1, origin_action=f"[阶段D]联合尺寸精调{s}", lineage=best_cand.lineage)
        c1.evaluate(evaluator, run_id=f"{run_id}_joint_t{s}", step=step + s)
        cands.append(c1)
        # 变体2: 偏置深化 (2f0 未压到<5Ω 时每步必做, 防偏置逃生阀漏网; 已压到忽略以省开销)
        # 【撤支线】此处不再生成形态A/B 独立谐波支节配平对 —— 诊断已判决其为 2:1 倍频程下的物理死路。
        if best_cand.zh2_ohm > 5.0:
            from run_directed_graph_growth import op_tune_bias_choke
            for tr in range(2):
                g_b = best_cand.graph.clone()
                ok_b, msg_b = op_tune_bias_choke(g_b, generation=step + s)
                if ok_b:
                    c_b = V17Candidate(g_b, origin_action=f"[阶段D]偏置深化{tr}: {msg_b}", lineage=best_cand.lineage)
                    c_b.evaluate(evaluator, run_id=f"{run_id}_joint_b{s}_{tr}", step=step + s)
                    cands.append(c_b)
        if not cands:
            break

        # 非支配选择: 谐波优但PAE暂低的配平对个体不被标量杀
        front = _non_dominated_front(cands)
        front = front if front else cands
        front.sort(key=lambda c: (max(0.0, c.zh2_ohm - 4.0), c.obj["f1"]) if c._evaluated else (999.0, 999.0))
        best_local = front[0]
        pae_new = getattr(best_local.result, 'pae_weighted', 0.0) if best_local._evaluated else 0.0
        zh2_new = best_local.zh2_ohm if best_local._evaluated else 999.0
        # 修复Bug: 收敛需实际跑了候选且连续2次无 -PAE 收益, 不放 s1 空判
        if best_local._evaluated and zh2_new > 4.0 and pae_new >= 5.0 and pae_new > prev_pae + 0.3:
            best_cand = best_local
            prev_pae = pae_new
            no_improve_streak = 0
            print(f"  [阶段D s{s}] 联合精调采纳 PAE_w={pae_new:.1f}% Pout={getattr(best_local.result,'pout_min',0):.2f}dBm |Z(2f0)|={zh2_new:.1f}Ω")
        else:
            no_improve_streak += 1
            # 谐波未达标时不允许单次无收益就停, 需累计到收敛容忍
            if no_improve_streak >= 2 or s >= max_joint:
                print(f"  [阶段D s{s}] 联合配平收益连续{no_improve_streak}次不再增长, 内层收敛")
                break
    return best_cand


# ============================================================
# 主执行器: 三阶段 + 联合精调 + 数据实证闭环
# ============================================================
def run_v17_phased_growth(max_steps: int = 24, beam_width: int = 3,
                          out_dir: Optional[str] = None,
                          run_id_prefix: str = "v17") -> CircuitGraph:
    if out_dir is None:
        out_dir = os.path.join(CURRENT_DIR, "results", "v17_phased_output")
    os.makedirs(out_dir, exist_ok=True)
    ckpt_dir = os.path.join(out_dir, "checkpoints")
    os.makedirs(ckpt_dir, exist_ok=True)

    print("=" * 80)
    print("  My_Optimizer 版本十七 —— 物理三阶段定向三端口生长器 (V17 Phased Growth)")
    print("  阶段流程: 偏置基地 -> 主干阶梯(达标即停) -> 谐波深化 -> 联合精调 -> HB实证")
    print("  框架层:   目标解耦 + ε-非支配前沿 + 束搜索多谱系 + 逃生阀")
    print("=" * 80)

    ensure_license()
    evaluator = MultiFidelityEvaluator(enable_hb=True)

    # Step 0: 最简骨架
    root_candidate = V17Candidate(create_3port_skeleton(), origin_action="1-TL 极简骨架", lineage="L0")
    root_candidate.evaluate(evaluator, run_id=f"{run_id_prefix}_step0", step=0)
    print(f"[Step0] 初始骨架 TL={root_candidate.tl_count} PAE_w={getattr(root_candidate.result,'pae_weighted',0):.1f}% "
          f"|Z(2f0)|={root_candidate.zh2_ohm:.1f}Ω")

    # 阶段 A
    bias_base, bias_ok, bias_msg = _run_bias_stage(evaluator, run_id_prefix, 1, root_candidate)
    print(f"[阶段A] {bias_msg}")

    # 阶段 B
    trunk_best, trunk_ok, trunk_msg = _run_trunk_stage(evaluator, run_id_prefix, 4, bias_base, "L0")
    print(f"[阶段B] {trunk_msg}")

    # 阶段 C
    harm_best, harm_ok, harm_msg = _run_harmonic_stage(evaluator, run_id_prefix, 8, trunk_best, "L0")
    print(f"[阶段C] {harm_msg}")

    # 阶段 D 联合精调
    joint_best = _run_joint_tune(evaluator, run_id_prefix, 12, harm_best)

    # 残留 PS 多谱系尝试: 若主谱系 PAE 不足, 额外起一条谱系 (分歧回溯)
    if joint_best._evaluated and getattr(joint_best.result, 'pae_weighted', 0.0) < 55.0:
        print("[版本十七] 主谱系 PAE 偏低, 分歧回溯: 从早期分歧点重播种一条新谱系...")
        alt = _run_trunk_stage(evaluator, run_id_prefix + "_alt", 4, root_candidate, "L1")
        alt_harm = _run_harmonic_stage(evaluator, run_id_prefix + "_alt", 12, alt[0], "L1")
        alt_joint = _run_joint_tune(evaluator, run_id_prefix + "_alt", 16, alt_harm[0])
        # 【版本十七框架修复】谱系替换判据必须用 ε-非支配 (#55), 严禁退回纯 PAE 标量比较。
        # 首跑教训: 纯 PAE 比较会让"PAE 略高但谐波彻底崩坏"的 alt 谱系上位, 把阶段C 压到 9.8Ω 的
        # 谐波成果整个丢弃 (落盘反而退化为 18.25Ω), 且 PAE 也未超越基线, 造成双重损失。
        if alt_joint._evaluated and _dominates(alt_joint.obj, joint_best.obj):
            print(f"  [分歧回溯] alt 谱系支配主谱系 -> 采纳 "
                  f"(PAE {getattr(alt_joint.result,'pae_weighted',0):.1f}% vs {getattr(joint_best.result,'pae_weighted',0):.1f}%, "
                  f"|Z(2f0)| {alt_joint.zh2_ohm:.1f}Ω vs {joint_best.zh2_ohm:.1f}Ω)")
            joint_best = alt_joint
        else:
            print(f"  [分歧回溯] alt 谱系未支配主谱系(互不支配/被支配), 保留主谱系以守住谐波成果 "
                  f"(PAE {getattr(joint_best.result,'pae_weighted',0):.1f}%, |Z(2f0)|={joint_best.zh2_ohm:.1f}Ω)")

    # 落盘
    print("\n" + "=" * 80)
    best_graph = joint_best.graph
    best_res = joint_best.result
    best_netlist_path = os.path.join(out_dir, "best_3port_circuit.net")
    netlist_content = evaluator.translator.generate_sparam_netlist(best_graph)
    with open(best_netlist_path, "w", encoding="utf-8") as f:
        f.write(netlist_content)
    print(f"  [落盘] 最优三端口网表: {best_netlist_path}")

    pae_w = getattr(best_res, 'pae_weighted', 0.0)
    pae_min_w = _pae_band_min(best_res)
    pout_min = getattr(best_res, 'pout_min', 0.0)
    pdc_max = getattr(best_res, 'pdc_max', 0.0)
    zh2 = joint_best.zh2_ohm
    ropt_dev = _max_ropt_rel_deviation(joint_best)
    trunk_tl = joint_best.tl_count
    summary = {
        "timestamp": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
        "state": "DONE",
        "tl_count": best_graph.get_component_count(),
        "trunk_tl_count": trunk_tl,
        "ropt_rel_dev_max": round(ropt_dev, 4) if ropt_dev is not None else None,
        "pae_weighted": pae_w,
        "pae_band_min": pae_min_w,
        "pout_min": pout_min,
        "pdc_max": pdc_max,
        "z_drain_2f0_ohm": zh2,
        "bias_msg": bias_msg,
        "trunk_msg": trunk_msg,
        "harm_msg": harm_msg,
        "baseline_pae_avg": 58.72,
        "baseline_pae_min": 53.68,
        "exceed_base_avg": pae_w > 58.72,
        "exceed_base_min": pae_min_w > 53.68,
    }
    json_path = os.path.join(out_dir, "v17_summary.json")
    with open(json_path, "w", encoding="utf-8") as f:
        json.dump(summary, f, indent=2, ensure_ascii=False)
    print(f"  [落盘] 指标摘要: {json_path}")
    print("  " + json.dumps(summary, ensure_ascii=False, indent=2))
    print("=" * 80)
    return best_graph


if __name__ == "__main__":
    run_v17_phased_growth()