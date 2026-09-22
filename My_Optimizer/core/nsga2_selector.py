# -*- coding: utf-8 -*-
"""
NSGA-II Multi-Objective Selector with Deb's Epsilon-Constrained Domination
(基于 IEEE TEVC ε-约束支配与拥挤距离排序的 NSGA-II 多目标选择器)

微波功放核心双目标帕累托前沿演化引擎:
1. 目标 1 (f1): -PAE_weighted (最小化，即最大化 Cree 大信号多频点加权附加功率效率)
2. 目标 2 (f2): -Pout_min (最小化，即最大化带内最低饱和输出功率，形成正统效率-功率Pareto Trade-off)
3. ε-约束支配规则 (Takahama & Sakai, IEEE TEVC / Deb):
   - 引入动态/容差松弛 ε = 0.5:
     * 当解的违背量 CV <= ε 时，视为物理容差内等效可行解
     * 两个等效可行解之间，完全按 (f1, f2) 双目标向量进行纯粹的 Pareto 非支配排序
     * 从根本上杜绝“0.09 dB 功率欠量秒杀 6~10 根优质微带幼苗”的死锁陷阱
   - 两个在 ε 之外的解之间，违背量 CV 较小者支配 CV 较大者
"""

from typing import List, Tuple
import math
import random


class NSGA2Selector:
    """NSGA-II 算法核心选择算子集 (支持 ε-约束支配)"""

    EPSILON_DEFAULT = 0.50

    @staticmethod
    def constrained_dominates(p, q, epsilon: float = EPSILON_DEFAULT) -> bool:
        """
        判定个体 p 是否 ε-约束支配个体 q (p <_c q)
        """
        p_cv = getattr(p, 'constraint_violation', 0.0)
        q_cv = getattr(q, 'constraint_violation', 0.0)

        p_feas = (p_cv <= epsilon)
        q_feas = (q_cv <= epsilon)

        # 情况 1: 两者均在 ε 容差之内 -> 纯多目标帕累托支配比较 (-PAE, -Pout, -PaeBandMin)
        if p_feas and q_feas:
            p_f1, p_f2, p_f3 = getattr(p, 'f1', 0.0), getattr(p, 'f2', 0.0), getattr(p, 'f3', 0.0)
            q_f1, q_f2, q_f3 = getattr(q, 'f1', 0.0), getattr(q, 'f2', 0.0), getattr(q, 'f3', 0.0)

            better_or_equal = (p_f1 <= q_f1 + 1e-6) and (p_f2 <= q_f2 + 1e-6) and (p_f3 <= q_f3 + 1e-6)
            strictly_better = (p_f1 < q_f1 - 1e-6) or (p_f2 < q_f2 - 1e-6) or (p_f3 < q_f3 - 1e-6)
            return better_or_equal and strictly_better

        # 情况 2: p 满足容差，q 严重超标 -> p 支配 q
        if p_feas and not q_feas:
            return True

        # 情况 3: p 严重超标，q 满足容差 -> q 支配 p (p 不支配 q)
        if not p_feas and q_feas:
            return False

        # 情况 4: 两者均严重超标 -> 违背量更小者支配
        return p_cv < q_cv - 1e-6

    @staticmethod
    def fast_non_dominated_sort(population: List, epsilon: float = EPSILON_DEFAULT) -> List[List]:
        """
        Deb 快速非支配排序算法 (支持 ε-约束支配):
        将种群分层为 Front 0 (最优前沿), Front 1, Front 2, ...
        """
        fronts: List[List] = [[]]
        for p in population:
            p.domination_count = 0
            p.dominated_solutions = []
            for q in population:
                if NSGA2Selector.constrained_dominates(p, q, epsilon=epsilon):
                    p.dominated_solutions.append(q)
                elif NSGA2Selector.constrained_dominates(q, p, epsilon=epsilon):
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
        双目标空间: (f1: -PAE, f2: -Pout)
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

        # 目标 2: f2 (-Pout_min)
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

        # 目标 3: f3 (-pae_band_min, 版本十-A 带内一致性轴)
        front.sort(key=lambda x: getattr(x, 'f3', 0.0))
        front[0].crowding_distance = float('inf')
        front[-1].crowding_distance = float('inf')
        f3_min = getattr(front[0], 'f3', 0.0)
        f3_max = getattr(front[-1], 'f3', 0.0)
        f3_range = f3_max - f3_min
        if f3_range > 1e-6:
            for i in range(1, l - 1):
                prev_f3 = getattr(front[i - 1], 'f3', 0.0)
                next_f3 = getattr(front[i + 1], 'f3', 0.0)
                front[i].crowding_distance += (next_f3 - prev_f3) / f3_range

    @staticmethod
    def environmental_selection(
        combined_pop: List, target_size: int, epsilon: float = EPSILON_DEFAULT
    ) -> Tuple[List, List[List]]:
        """
        NSGA-II (mu + lambda) 精英环境选择:
        从 2N 合并种群中，按 ε-Pareto 层次与拥挤距离选出 N 个精英个体。
        返回: (新种群, 所有的fronts)
        """
        fronts = NSGA2Selector.fast_non_dominated_sort(combined_pop, epsilon=epsilon)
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
