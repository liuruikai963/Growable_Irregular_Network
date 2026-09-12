# -*- coding: utf-8 -*-
"""
NSGA-II Multi-Objective Selector with Deb's Constrained Domination
(基于 Deb 约束支配与拥挤距离排序的 NSGA-II 多目标选择器)

微波电路多目标帕累托前沿演化引擎:
1. 目标 1 (f1): -PAE_weighted (最小化，即最大化 Cree 大信号多频点加权附加功率效率)
2. 目标 2 (f2): N_TL (最小化微带元件数量，天然维持拓扑精炼度，淘汰无用冗余)
3. 约束违背量 (CV):
   CV = max(0, Pout_min_req - Pout) * 2.0 + max(0, -0.15 - S21_band) * 10.0 + max(0, (S11_band + 15.0) * 0.1)

Deb's Constrained Domination 规则 (IEEE TEVC 2002):
- 可行解 (CV <= 1e-6) 始终支配不可行解 (CV > 1e-6)
- 两个不可行解之间，违背量 CV 较小者支配 CV 较大者
- 两个可行解之间，按 Pareto 目标向量 (f1, f2) 进行标准非支配判定
"""

from typing import List, Tuple
import math
import random


class NSGA2Selector:
    """NSGA-II 算法核心选择算子集"""

    @staticmethod
    def constrained_dominates(p, q) -> bool:
        """
        判定个体 p 是否约束支配个体 q (p <_c q)
        """
        p_cv = getattr(p, 'constraint_violation', 0.0)
        q_cv = getattr(q, 'constraint_violation', 0.0)

        # 情况 1: p 可行，q 不可行 -> p 支配 q
        if p_cv <= 1e-6 and q_cv > 1e-6:
            return True
        # 情况 2: p 不可行，q 可行 -> q 支配 p (p 不支配 q)
        if p_cv > 1e-6 and q_cv <= 1e-6:
            return False
        # 情况 3: 两者均不可行 -> 违背量更小者支配
        if p_cv > 1e-6 and q_cv > 1e-6:
            return p_cv < q_cv - 1e-6

        # 情况 4: 两者均可行 -> 标准帕累托目标向量支配判定
        # 目标均为最小化: f1 = -PAE, f2 = N_TL
        p_f1, p_f2 = getattr(p, 'f1', 0.0), getattr(p, 'f2', 0.0)
        q_f1, q_f2 = getattr(q, 'f1', 0.0), getattr(q, 'f2', 0.0)

        better_or_equal = (p_f1 <= q_f1 + 1e-6) and (p_f2 <= q_f2 + 1e-6)
        strictly_better = (p_f1 < q_f1 - 1e-6) or (p_f2 < q_f2 - 1e-6)
        return better_or_equal and strictly_better

    @staticmethod
    def fast_non_dominated_sort(population: List) -> List[List]:
        """
        Deb 快速非支配排序算法:
        将种群分层为 Front 0 (最优前沿), Front 1, Front 2, ...
        """
        fronts: List[List] = [[]]
        for p in population:
            p.domination_count = 0
            p.dominated_solutions = []
            for q in population:
                if NSGA2Selector.constrained_dominates(p, q):
                    p.dominated_solutions.append(q)
                elif NSGA2Selector.constrained_dominates(q, p):
                    p.domination_count += 1
            if p.domination_count == 0:
                p.pareto_rank = 0
                fronts[0].append(p)

        i = 0
        while i < len(fronts) and len(fronts[i]) > 0:
            next_front = []
            for p in fronts[i]:
                for q in p.dominated_solutions:
                    q.domination_count -= 1
                    if q.domination_count == 0:
                        q.pareto_rank = i + 1
                        next_front.append(q)
            i += 1
            if next_front:
                fronts.append(next_front)
            else:
                break

        return fronts

    @staticmethod
    def calculate_crowding_distance(front: List) -> None:
        """
        计算 Front 内各解在目标空间中的拥挤距离 (Crowding Distance)
        """
        l = len(front)
        if l == 0:
            return

        for ind in front:
            ind.crowding_distance = 0.0

        if l <= 2:
            for ind in front:
                ind.crowding_distance = float('inf')
            return

        # 目标 1: f1 (-PAE)
        front.sort(key=lambda x: getattr(x, 'f1', 0.0))
        front[0].crowding_distance = float('inf')
        front[-1].crowding_distance = float('inf')
        f1_min = getattr(front[0], 'f1', 0.0)
        f1_max = getattr(front[-1], 'f1', 0.0)
        f1_range = f1_max - f1_min
        if f1_range > 1e-6:
            for i in range(1, l - 1):
                prev_f1 = getattr(front[i - 1], 'f1', 0.0)
                next_f1 = getattr(front[i + 1], 'f1', 0.0)
                front[i].crowding_distance += (next_f1 - prev_f1) / f1_range

        # 目标 2: f2 (N_TL)
        front.sort(key=lambda x: getattr(x, 'f2', 0.0))
        front[0].crowding_distance = float('inf')
        front[-1].crowding_distance = float('inf')
        f2_min = getattr(front[0], 'f2', 0.0)
        f2_max = getattr(front[-1], 'f2', 0.0)
        f2_range = f2_max - f2_min
        if f2_range > 1e-6:
            for i in range(1, l - 1):
                prev_f2 = getattr(front[i - 1], 'f2', 0.0)
                next_f2 = getattr(front[i + 1], 'f2', 0.0)
                front[i].crowding_distance += (next_f2 - prev_f2) / f2_range

    @staticmethod
    def environmental_selection(combined_pop: List, target_size: int) -> Tuple[List, List[List]]:
        """
        NSGA-II (mu + lambda) 精英环境选择:
        从 2N 合并种群中，按 Pareto 层次与拥挤距离选出 N 个精英个体。
        返回: (新种群, 所有的fronts)
        """
        fronts = NSGA2Selector.fast_non_dominated_sort(combined_pop)
        new_pop = []

        for front in fronts:
            NSGA2Selector.calculate_crowding_distance(front)
            if len(new_pop) + len(front) <= target_size:
                new_pop.extend(front)
            else:
                # 最后一层根据拥挤距离从大到小排序，优先保留稀疏度高的个体
                front.sort(key=lambda x: getattr(x, 'crowding_distance', 0.0), reverse=True)
                needed = target_size - len(new_pop)
                new_pop.extend(front[:needed])
                break

        return new_pop, fronts

    @staticmethod
    def crowded_tournament_selection(population: List, k: int = 2):
        """
        拥挤度锦标赛选择:
        优先选择 Pareto 排名低 (更优) 的个体；同排名下优先选择拥挤距离大 (更多样) 的个体。
        """
        candidates = random.sample(population, min(k, len(population)))
        best = candidates[0]
        for other in candidates[1:]:
            other_rank = getattr(other, 'pareto_rank', 999)
            best_rank = getattr(best, 'pareto_rank', 999)
            if other_rank < best_rank:
                best = other
            elif other_rank == best_rank:
                other_cd = getattr(other, 'crowding_distance', 0.0)
                best_cd = getattr(best, 'crowding_distance', 0.0)
                if other_cd > best_cd:
                    best = other
        return best
