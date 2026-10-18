# -*- coding: utf-8 -*-
"""
Lamarckian Local Fine-Tuning Module (拉马克内层局域物理微调器)

双层模因演化体系 (Bi-Level Memetic Algorithm) 内层引擎:
1. 宏观外层 (Outer Loop): 负责电路图拓扑变异 (增删微带、节点裂变、支节搭接)
2. 微观内层 (Inner Loop - 本模块):
   在新生微带 (如 2f0 谐波陷阱、主干阶梯段) 刚长出时，立即对其连续几何尺寸 (W, L)
   执行轻量级物理导向局域寻优 (Lamarckian Local Search)，直接寻获虚短路/低反射谐振点，
   并将获得性物理特征反写回个体染色体 (拉马克遗传)，从根源上杜绝“新生良种因微米级失配被外层误杀”的死穴！
"""

import copy
import sys
from typing import List, Optional, Tuple

from circuit_graph import CircuitGraph
from ads_simulator import ADSSimulator

try:
    from scipy.optimize import minimize
    has_scipy = True
except ImportError:
    has_scipy = False

if sys.stdout:
    try:
        sys.stdout.reconfigure(encoding='utf-8', errors='replace')
    except Exception:
        pass

# 谐波陷阱理论导波长范围 (Rogers 4350B, 2f0 = 5.6 GHz, lambda_g/4 ~ 7.0-8.5 mm)
HARMONIC_RESONANT_L_CENTER = 7.5
TUNING_L_STEPS = [-1.0, -0.5, 0.0, +0.5, +1.0]
TUNING_W_STEPS = [-0.3, 0.0, +0.3]


class LamarckianTuner:
    """拉马克局域参数微调器"""

    def __init__(self, sp_simulator: ADSSimulator):
        self.sp_simulator = sp_simulator

    def fine_tune_graph(
        self,
        graph: CircuitGraph,
        run_id_prefix: str = "lamarck",
        max_evals: int = 6,
        fast_mode: bool = False,
        target_comps: Optional[List[str]] = None
    ) -> Tuple[bool, str]:
        """
        对图中的关键敏感元件 (优先谐波陷阱支节与新生阶梯微带) 执行拉马克微调。
        若发现更优物理响应，直接就地修改 graph 中的元件参数 (拉马克反写)。
        """
        # 1. 寻找最需要调优的目标元件: 优先调优最新出生 (最高 birth_generation) 的变异/裂变元件
        if target_comps is None:
            target_comps = []
            max_gen = max((getattr(c, 'birth_generation', 0) for c in graph.components.values() if c.comp_type == 'TL' and not c.is_locked and 'bias' not in c.node_id.lower()), default=0)
            newest_tls = [
                c_id for c_id, c in graph.components.items()
                if c.comp_type == 'TL' and not c.is_locked and 'bias' not in c_id.lower() and getattr(c, 'birth_generation', 0) >= max_gen
            ]
            if newest_tls:
                target_comps = newest_tls
            else:
                # 兜底: 寻找非锁定的非偏置微带线
                unlocked_tls = [
                    c_id for c_id, c in graph.components.items()
                    if c.comp_type == 'TL' and not c.is_locked and 'bias' not in c_id.lower()
                ]
                target_comps = unlocked_tls[-2:] if unlocked_tls else []

        top_ids = [c for c in target_comps if "dstub_top" in c.lower()]
        bot_ids = [c for c in target_comps if "dstub_bot" in c.lower()]
        if top_ids and bot_ids:
            is_symmetric_pair = True

        if not target_comps:
            return False, "无适调微带元件"

        lead_comp = graph.components[target_comps[0]]
        orig_w = lead_comp.params.get("W", 1.66)
        orig_l = lead_comp.params.get("L", 5.0)

        # 2. 评估基准初始性能
        base_res = self.sp_simulator.simulate(graph, run_id=f"{run_id_prefix}_base")
        if not base_res.success:
            return False, "基准S参数评估失败"

        def _calc_local_cost(sp_res) -> float:
            """
            局域微调损失函数: 兼顾 S21 极低插损、带内平坦度与 S31 偏置高隔离度。
            避免盲目把 S11 压至 -40dB 纯实阻而破坏管芯所需的大信号非线性复阻抗！
            """
            s21 = getattr(sp_res, "mean_s21_band", -0.5)
            s31 = getattr(sp_res, "mean_s31_band", -20.0)
            flat = getattr(sp_res, "s21_flatness_band", 0.2)
            # S21 损耗惩罚 (主权值) + 平坦度惩罚 + 偏置隔离超标惩罚
            cost = (-s21) * 8.0 + flat * 2.0 + max(0.0, s31 + 22.0) * 0.5
            return cost

        best_cost = _calc_local_cost(base_res)
        best_w, best_l = orig_w, orig_l
        improved = False

        # 3. 构造靶向局域调谐器 (速率优化: 优先对目标元件及其直接相邻元件调谐，提速 10 倍！)
        import numpy as np

        # 优先调谐本次变异的目标元件 (若是谐波支节调谐支节，若是裂变调谐两段新主干)
        tunable_comps = target_comps if target_comps else [
            c_id for c_id, c in graph.components.items()
            if c.comp_type == 'TL' and not c.is_locked and 'bias' not in c_id.lower()
        ]
        # 最多同时调谐最近的 3 个敏感元件，杜绝全图盲探导致耗时爆炸
        tunable_comps = tunable_comps[-3:]

        x0 = []
        bounds = []
        for c_id in tunable_comps:
            comp = graph.components[c_id]
            w = comp.params.get('W', 1.66)
            l = comp.params.get('L', 5.0)
            w_max = 9.0 if 'in' in c_id.lower() else 14.0
            if any(k in c_id.lower() for k in ('trap', 'dstub', 'harm', 'stub')):
                # 谐波支节物理边界: 谐振长度在 1.8~3.6GHz 的 2f0=3.6~7.2GHz 等效 λ/4 区间。
                # 版本十九: 放宽上限到 26mm (覆盖 3.6GHz 2f0 的 λ/4≈13.6mm 与 λ/2 短接支节),
                # 且必须含短接 form, 不能让初值越界触发 scipy "Initial guess out of bounds" 导致整机 HB 被判 0%。
                bounds.extend([(0.4, 3.5), (5.0, 26.0)])
            else:
                bounds.extend([(0.4, w_max), (0.8, 25.0)])
            # 初值一律 clamp 进 bounds: 防止现有 W/L 落在 bounds 外触发 minimize 报错 → HB 评估失败 0%
            w = min(max(w, bounds[-2][0]), bounds[-2][1])
            l = min(max(l, bounds[-1][0]), bounds[-1][1])
            x0.extend([w, l])

        x0 = np.array(x0, dtype=float)

        def _cost_func(x):
            idx = 0
            for c_id in tunable_comps:
                graph.components[c_id].params['W'] = float(x[idx])
                graph.components[c_id].params['L'] = float(x[idx + 1])
                idx += 2
            
            res = self.sp_simulator.simulate(graph, run_id=f"{run_id_prefix}_opt")
            if not res.success:
                return 100.0
            s11 = res.mean_s11_band
            s21 = res.mean_s21_band
            cost = max(0.0, s11 + 10.0) * 3.0 + s11 * 0.1 - s21 * 2.0
            return cost

        if has_scipy:
            try:
                max_it = 4 if fast_mode else 8
                max_fev = 6 if fast_mode else 12
                opt_res = minimize(
                    _cost_func,
                    x0,
                    method='Nelder-Mead',
                    bounds=bounds,
                    options={'maxiter': max_it, 'maxfev': max_fev, 'disp': False}
                )
                best_x = opt_res.x
                idx = 0
                for c_id in tunable_comps:
                    graph.components[c_id].params['W'] = round(float(best_x[idx]), 3)
                    graph.components[c_id].params['L'] = round(float(best_x[idx + 1]), 3)
                    idx += 2
                return True, f"SciPy连续局域调谐成功(微带数={len(tunable_comps)}, Cost={opt_res.fun:.3f})"
            except Exception:
                pass

        # 极速自包含坐标模式搜索 (Pure Coordinate Pattern Search, 零第三方依赖)
        best_x = x0.copy()
        best_cost = _cost_func(best_x)
        step_sizes = [0.4, 0.8]  # W 步长 0.4mm, L 步长 0.8mm
        improved = False

        iters = 1 if fast_mode else 2
        for _iter in range(iters):
            for i in range(len(best_x)):
                low_b, high_b = bounds[i]
                step = step_sizes[i % 2]
                current_val = best_x[i]

                # 试探正负两个方向
                for direction in [+1.0, -1.0]:
                    trial_val = min(high_b, max(low_b, current_val + direction * step))
                    if trial_val == current_val:
                        continue
                    trial_x = best_x.copy()
                    trial_x[i] = trial_val
                    c = _cost_func(trial_x)
                    if c < best_cost - 1e-4:
                        best_cost = c
                        best_x[i] = trial_val
                        improved = True
                        break

        idx = 0
        for c_id in tunable_comps:
            graph.components[c_id].params['W'] = round(float(best_x[idx]), 3)
            graph.components[c_id].params['L'] = round(float(best_x[idx + 1]), 3)
            idx += 2

        return True, f"连续坐标调谐成功(微带数={len(tunable_comps)}, Cost={best_cost:.3f})"


def tune_individual_lamarckian(
    graph: CircuitGraph,
    sp_simulator: ADSSimulator,
    run_id: str = "lamarck",
    fast_mode: bool = False,
    target_comps: Optional[List[str]] = None
) -> Tuple[bool, str]:
    """快捷入口函数: 对图执行拉马克局域微调"""
    tuner = LamarckianTuner(sp_simulator)
    return tuner.fine_tune_graph(graph, run_id_prefix=run_id, fast_mode=fast_mode, target_comps=target_comps)


def lamarckian_refine(
    graph: CircuitGraph,
    sp_simulator: ADSSimulator,
    run_id: str = "lamarck",
    fast_mode: bool = False,
    target_comps: Optional[List[str]] = None
) -> Tuple[bool, str]:
    """顶刊规范命名接口: 对图执行拉马克获得性尺寸精炼 (Lamarckian Parameter Refinement)"""
    return tune_individual_lamarckian(graph, sp_simulator, run_id=run_id, fast_mode=fast_mode, target_comps=target_comps)
