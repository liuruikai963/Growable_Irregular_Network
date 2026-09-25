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

    @classmethod
    def get_adaptive_epsilon(cls, population: List) -> float:
        """
        自适应动态 ε-水平 (Adaptive Epsilon Level, Takahama & Sakai IEEE TEVC):
        避免因物理目标极严导致所有个体 CV 均 > 0.5，退化为单一最小化 CV 从而扼杀 Pareto 前沿多样性。
        动态容差窗口覆盖最低 CV 往上 0.85 容差范围内的候选解，让多段/带支节高潜幼苗公平进入多目标比拼。
        """
        all_cvs = [getattr(p, 'constraint_violation', 0.0) for p in population if hasattr(p, 'constraint_violation')]
        min_cv = min(all_cvs) if all_cvs else 0.0
        return max(cls.EPSILON_DEFAULT, min_cv + 0.85)

    @staticmethod
    def constrained_dominates(p, q, epsilon: float = None) -> bool:
        """
        判定个体 p 是否 ε-约束支配个体 q (p <_c q)
        """
        eps = epsilon if epsilon is not None else NSGA2Selector.EPSILON_DEFAULT
        p_cv = getattr(p, 'constraint_violation', 0.0)
        q_cv = getattr(q, 'constraint_violation', 0.0)

        p_feas = (p_cv <= eps)
        q_feas = (q_cv <= eps)

        # 情况 1: 两者均在 ε 容差之内 -> 纯多目标帕累托支配比较
        if p_feas and q_feas:
            p_f1, p_f2, p_f3, p_f4 = getattr(p, 'f1', 0.0), getattr(p, 'f2', 0.0), getattr(p, 'f3', 0.0), getattr(p, 'f4', 0.0)
            q_f1, q_f2, q_f3, q_f4 = getattr(q, 'f1', 0.0), getattr(q, 'f2', 0.0), getattr(q, 'f3', 0.0), getattr(q, 'f4', 0.0)

            better_or_equal = (p_f1 <= q_f1 + 1e-6) and (p_f2 <= q_f2 + 1e-6) and \
                              (p_f3 <= q_f3 + 1e-6) and (p_f4 <= q_f4 + 1e-6)
            strictly_better = (p_f1 < q_f1 - 1e-6) or (p_f2 < q_f2 - 1e-6) or \
                              (p_f3 < q_f3 - 1e-6) or (p_f4 < q_f4 - 1e-6)
            return better_or_equal and strictly_better

        # 情况 2: p 满足容差，q 严重超标 -> p 支配 q
        if p_feas and not q_feas:
            return True

        # 情况 3: p 严重超标，q 满足容差 -> q 支配 p (p 不支配 q)
        if not p_feas and q_feas:
            return False

        # 情况 4 (版本十五重构: 彻底切除 CV 硬支配毒瘤):
        # 两者均在发育期(未完全达标)时，废除"纯比谁的 CV 小"的自杀式淘汰法则！
        # 改用无量纲增广拉格朗日综合物理潜能分 (Augmented Lagrangian Physical Merit):
        # 综合权衡: 全带平坦效率 (基准分) - 功率/谐波/隔离无量纲违背连续扣分
        def _calc_lagrangian_merit(ind) -> float:
            res = getattr(ind, 'result', None)
            if not res:
                return -999.0
            pae_w = getattr(res, 'pae_weighted', getattr(res, 'pae_at_33', 0.0))
            pae_min = min(
                getattr(res, 'pae_18', pae_w),
                getattr(res, 'pae_225', pae_w),
                getattr(res, 'pae_27', pae_w),
                getattr(res, 'pae_315', pae_w),
                getattr(res, 'pae_36', pae_w)
            )
            # 正面价值: 5频点平均 PAE - 1.5 * 带内起伏凹陷
            merit = pae_w - 1.5 * max(0.0, pae_w - pae_min)

            # 约束 1: 输出功率违背 (对标 40.0 dBm, 容差尺度 1.0 dBm)
            pout_min = getattr(res, 'pout_min', getattr(res, 'pout_at_33', 35.0))
            g1 = max(0.0, 40.0 - pout_min) / 1.0

            # 约束 2: 二次谐波偏离度 (f4 越接近 0 越短路，对标 0.3)
            f4 = getattr(ind, 'f4', 0.5)
            g2 = max(0.0, f4 - 0.3) / 0.3

            # 约束 3: 漏极电源高频隔离 (对标 -25 dB, 容差尺度 5.0 dB)
            s31 = getattr(res, 'mean_s31_band', -30.0)
            g3 = max(0.0, s31 - (-25.0)) / 5.0

            # 增广拉格朗日弹性扣分 (带内平坦优秀的多段幼苗即使功率差 1dBm 也绝不被秒杀)
            penalty = 2.0 * g1 + 0.5 * (g1 ** 2) + 4.0 * g2 + 1.0 * (g2 ** 2) + 1.0 * g3
            return merit - penalty

        # 增广拉格朗日综合价值高者胜出支配
        merit_p = _calc_lagrangian_merit(p)
        merit_q = _calc_lagrangian_merit(q)
        return merit_p > merit_q + 1e-4

    @classmethod
    def fast_non_dominated_sort(cls, population: List, epsilon: float = None) -> List[List]:
        """
        Deb 快速非支配排序算法 (支持自适应 ε-约束支配):
        将种群分层为 Front 0 (最优前沿), Front 1, Front 2, ...
        """
        eff_eps = epsilon if epsilon is not None else cls.get_adaptive_epsilon(population)
        fronts: List[List] = [[]]
        for p in population:
            p.domination_count = 0
            p.dominated_solutions = []
            for q in population:
                if cls.constrained_dominates(p, q, epsilon=eff_eps):
                    p.dominated_solutions.append(q)
                elif cls.constrained_dominates(q, p, epsilon=eff_eps):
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

        # 目标 4: f4 (谐波偏离度, 版本十一 谐波整形升级为正式第4目标轴)
        front.sort(key=lambda x: getattr(x, 'f4', 0.0))
        front[0].crowding_distance = float('inf')
        front[-1].crowding_distance = float('inf')
        f4_min = getattr(front[0], 'f4', 0.0)
        f4_max = getattr(front[-1], 'f4', 0.0)
        f4_range = f4_max - f4_min
        if f4_range > 1e-6:
            for i in range(1, l - 1):
                prev_f4 = getattr(front[i - 1], 'f4', 0.0)
                next_f4 = getattr(front[i + 1], 'f4', 0.0)
                front[i].crowding_distance += (next_f4 - prev_f4) / f4_range

    @staticmethod
    def _ind_tl_count(ind) -> int:
        """从个体图提取微带 (TL) 元件总数; 无图的探针个体回退为 1。"""
        g = getattr(ind, 'graph', None)
        if g is None:
            return 0
        return sum(1 for c in getattr(g, 'components', {}).values() if getattr(c, 'comp_type', '') == 'TL')

    @classmethod
    def environment_selection_with_structural_niche(
        cls, combined_pop: List, target_size: int, epsilon: float = None
    ) -> Tuple[List, List[List]]:
        """
        结构自适应小生境环境选择 (版本十一 锁死深挖修复):
        在标准 NSGA-II 精英选择之上, 叠加"段数量级分箱保底"——保证不同 TL 段数的
        复合体在未来种群中都至少保留一个最优代表, 给短/中/长不同复杂度结构持续供血,
        从机制上打破"单精英在若干性能目标全面占优导致异复杂度后代全被支配淘汰"的早熟锁死。
        分箱边界由当前合并种群的 TL 数分布实时赋予 (自适应, 不写死 6~9 根)。
        """
        fronts = NSGA2Selector.fast_non_dominated_sort(combined_pop, epsilon=epsilon)
        for front in fronts:
            NSGA2Selector.calculate_crowding_distance(front)

        # 1) 全合并种群按 TL 段数分箱 (自适应边界 = 出现的自然数区间)
        bin_map: dict = {}
        for ind in combined_pop:
            n = NSGA2Selector._ind_tl_count(ind)
            bin_map.setdefault(n, []).append(ind)

        # 2) 每个分箱内选最优代表 (同箱按 Pareto 层 -> f1 排序)
        box_champions: List = []
        for n in sorted(bin_map.keys()):
            members = bin_map[n]
            members.sort(key=lambda x: (getattr(x, 'pareto_rank', 999), getattr(x, 'f1', 0.0)))
            champ = members[0]
            # 若该箱冠军已在更优箱中被"同一结构"覆盖则合并处理; 这里简单全局去重
            if champ not in box_champions:
                box_champions.append(champ)

        # 3) 配额分配: 分箱保底优先占用席位, 剩余席位再按拥挤距离从非冠军池回填
        new_pop = []
        chosen = set(id(c) for c in box_champions)
        # 保底冠军按 Pareto 层再排序, 确保更优结构优先入列
        box_champions.sort(key=lambda x: (getattr(x, 'pareto_rank', 999), -getattr(x, 'crowding_distance', 0.0)))
        for champ in box_champions:
            if len(new_pop) >= target_size:
                break
            new_pop.append(champ)

        if len(new_pop) < target_size:
            # 剩余席位: 从"尚未被选中"的个体中按 Pareto 层优选，同层按拥挤距离降序补足
            rest = [ind for ind in combined_pop if id(ind) not in chosen]
            rest.sort(key=lambda x: (getattr(x, 'pareto_rank', 999), -getattr(x, 'crowding_distance', 0.0)))
            for ind in rest:
                if len(new_pop) >= target_size:
                    break
                new_pop.append(ind)

        return new_pop, fronts

    @staticmethod
    def environmental_selection(
        combined_pop: List, target_size: int, epsilon: float = EPSILON_DEFAULT
    ) -> Tuple[List, List[List]]:
        """
        NSGA-II (mu + lambda) 精英环境选择 + 结构自适应小生境分箱保底:
        从 2N 合并种群中，按 ε-Pareto 层次与拥挤距离选出 N 个精英个体。
        版本十一 起叠加 _NICHE_DIVERSITY_GUARD 分箱保底，打破单精英早熟锁死。
        返回: (新种群, 所有的fronts)
        """
        return NSGA2Selector.environment_selection_with_structural_niche(
            combined_pop, target_size, epsilon
        )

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
