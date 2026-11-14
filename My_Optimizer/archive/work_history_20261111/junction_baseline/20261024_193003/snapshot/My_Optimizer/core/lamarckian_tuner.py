# -*- coding: utf-8 -*-
"""
Lamarckian Local Fine-Tuning Module (拉马克内层局域物理微调器 · 路线 B 极速纯净版)

双层模因演化体系 (Bi-Level Memetic Algorithm) 内层引擎:
1. 宏观外层 (Outer Loop): 负责电路图拓扑变异 (增删微带、节点裂变、支节搭接)
2. 微观内层 (Inner Loop - 本模块):
   在新生微带刚长出及阶段末尾，对全网微带元件（主干、偏置、支路）的几何尺寸 (W, L)
   执行轻量级无源 S 参数局域寻优 (Lamarckian Local Search)，直接寻获虚短路/低反射/高隔离点，
   并将获得性物理特征反写回个体染色体 (拉马克遗传)，几秒内极速收敛！
"""

import copy
import sys
from typing import List, Optional, Tuple

from circuit_graph import CircuitGraph
from ads_simulator import ADSSimulator
import config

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


class LamarckianTuner:
    """拉马克局域参数微调器 (纯无源 S 参数极速高精收敛)"""

    def __init__(self, sp_simulator: ADSSimulator):
        self.sp_simulator = sp_simulator

    def fine_tune_graph(
        self,
        graph: CircuitGraph,
        run_id_prefix: str = "lamarck",
        max_evals: int = 24,
        fast_mode: bool = False,
        target_comps: Optional[List[str]] = None
    ) -> Tuple[bool, str]:
        """
        对图中的关键元件（主干、偏置、支路全要素）执行无源 S 参数拉马克微调。
        若发现更优物理响应，直接就地修改 graph 中的元件参数 (拉马克反写)。
        """
        # 1. 确定参与微调的目标元件列表 (全要素覆盖: 主干 + 偏置 + 支路)
        if target_comps is None:
            tunable_comps = [
                c_id for c_id, c in graph.components.items()
                if c.comp_type == 'TL' and not c.is_locked
            ]
        else:
            tunable_comps = [
                c_id for c_id in target_comps
                if c_id in graph.components and graph.components[c_id].comp_type == 'TL' and not graph.components[c_id].is_locked
            ]

        if not tunable_comps:
            return False, "无适调微带元件"

        # 2. 评估基准初始性能
        base_res = self.sp_simulator.simulate(graph, run_id=f"{run_id_prefix}_base")
        if not base_res.success:
            return False, f"基准S参数评估失败: {base_res.error_msg}"

        # 3. 构造变量向量与几何边界
        import numpy as np

        x0 = []
        bounds = []
        for c_id in tunable_comps:
            comp = graph.components[c_id]
            w = float(comp.params.get('W', 1.66))
            l = float(comp.params.get('L', 5.0))
            is_bias = 'bias' in c_id.lower()
            is_stub = any(k in c_id.lower() for k in ('sis', 'stub', 'trap', 'dstub'))
            
            if is_bias:
                w_min, w_max = 0.40, 10.0
                l_min, l_max = 1.0, 30.0
            elif is_stub:
                w_min, w_max = 0.40, 8.0
                l_min, l_max = 0.5, 25.0
            else:
                # 主干阶梯
                w_min, w_max = 0.40, 14.0
                l_min, l_max = 0.5, 25.0

            w_clamped = min(max(w, w_min), w_max)
            l_clamped = min(max(l, l_min), l_max)
            bounds.extend([(w_min, w_max), (l_min, l_max)])
            x0.extend([w_clamped, l_clamped])

        x0 = np.array(x0, dtype=float)

        def _cost_func(x):
            # 将变量注入图
            idx = 0
            for cid in tunable_comps:
                graph.components[cid].params['W'] = float(x[idx])
                graph.components[cid].params['L'] = float(x[idx + 1])
                idx += 2

            res = self.sp_simulator.simulate(graph, run_id=f"{run_id_prefix}_opt")
            if not res.success:
                return 100.0

            s11 = getattr(res, 'mean_s11_band', -10.0)
            s21 = getattr(res, 'mean_s21_band', -0.5)
            s31 = getattr(res, 'mean_s31_band', -25.0)
            flat = getattr(res, 's21_flatness_band', 0.2)

            # 综合无源 Cost: 低插损(S21) + 平坦度 + 偏置高隔离(S31 <= -25dB) + 良好回损(S11)
            cost = (-s21) * 8.0 + flat * 2.0 + max(0.0, s31 + 25.0) * 0.8 + max(0.0, s11 + 10.0) * 1.5
            return cost

        best_x = x0.copy()
        best_cost = _cost_func(best_x)

        # 4. 极速自包含坐标模式搜索 (Pure Coordinate Pattern Search)
        # W 步长 0.2mm, L 步长 0.4mm
        step_sizes = [0.2, 0.4]
        improved = False

        iters = 1 if fast_mode else 2
        for _iter in range(iters):
            for i in range(len(best_x)):
                low_b, high_b = bounds[i]
                step = step_sizes[i % 2]
                current_val = best_x[i]

                for direction in [+1.0, -1.0]:
                    trial_val = min(high_b, max(low_b, current_val + direction * step))
                    if abs(trial_val - current_val) < 1e-5:
                        continue
                    trial_x = best_x.copy()
                    trial_x[i] = trial_val
                    c = _cost_func(trial_x)
                    if c < best_cost - 1e-4:
                        best_cost = c
                        best_x[i] = trial_val
                        improved = True
                        break

        # 5. 将最优解反写回染色体 (拉马克获得性遗传)
        idx = 0
        for c_id in tunable_comps:
            graph.components[c_id].params['W'] = round(float(best_x[idx]), 4)
            graph.components[c_id].params['L'] = round(float(best_x[idx + 1]), 4)
            idx += 2

        status = "提升" if improved else "保持最优"
        return True, f"无源全要素拉马克微调成功({status}, 微带数={len(tunable_comps)}, Cost={best_cost:.3f})"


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
    target_comps: Optional[List[str]] = None,
    role: str = "out",
    validate = None
) -> Tuple[bool, str]:
    """顶刊规范命名接口: 对图执行拉马克获得性尺寸精炼 (Lamarckian Parameter Refinement)"""
    return tune_individual_lamarckian(graph, sp_simulator, run_id=run_id, fast_mode=fast_mode, target_comps=target_comps)
