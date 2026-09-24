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
        max_evals: int = 6
    ) -> Tuple[bool, str]:
        """
        对图中的关键敏感元件 (优先谐波陷阱支节与新生阶梯微带) 执行拉马克微调。
        若发现更优物理响应，直接就地修改 graph 中的元件参数 (拉马克反写)。
        """
        # 1. 寻找最需要调优的目标元件
        target_comps = []
        is_symmetric_pair = False

        # 优先寻找谐波陷阱支节 (支持带后缀编号的通用匹配)
        top_ids = [c for c in graph.components if "dstub_top" in c.lower()]
        bot_ids = [c for c in graph.components if "dstub_bot" in c.lower()]
        trap_ids = [c for c in graph.components if "trap" in c.lower()]

        if top_ids and bot_ids:
            target_comps = [top_ids[-1], bot_ids[-1]]
            is_symmetric_pair = True
        elif trap_ids:
            target_comps = [trap_ids[-1]]
        else:
            # 若无谐波陷阱，寻找最近添加的或非锁定的微带线
            unlocked_tls = [
                c_id for c_id, c in graph.components.items()
                if c.comp_type == 'TL' and not c.is_locked and 'bias' not in c_id.lower()
            ]
            if unlocked_tls:
                target_comps = [unlocked_tls[-1]]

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
            局域微调损失函数: 兼顾 S21 低插损与高透射率驱动
            """
            s21 = sp_res.mean_s21_band
            s11 = sp_res.mean_s11_band
            cost = (-s21) * 5.0 + max(0.0, s11 + 9.0) * 0.5
            return cost

        best_cost = _calc_local_cost(base_res)
        best_w, best_l = orig_w, orig_l
        improved = False

        # 3. 构造物理导向候选微扰网格
        candidates = []
        # 如果是谐波陷阱，围绕理论谐振中心 HARMONIC_RESONANT_L_CENTER 进行校准
        is_harmonic = any(h in lead_comp.node_id.lower() for h in ['dstub', 'trap', 'harm'])
        center_l = HARMONIC_RESONANT_L_CENTER if (is_harmonic and abs(orig_l - HARMONIC_RESONANT_L_CENTER) > 2.0) else orig_l

        for dl in TUNING_L_STEPS:
            cand_l = round(max(0.8, min(25.0, center_l + dl)), 3)
            if cand_l != orig_l:
                candidates.append((orig_w, cand_l))

        for dw in TUNING_W_STEPS:
            if dw == 0.0:
                continue
            cand_w = round(max(0.4, min(15.0, orig_w + dw)), 3)
            candidates.append((cand_w, orig_l))

        # 限制最大测试次数，保证微调在 0.05-0.08 秒内瞬时完成
        candidates = candidates[:max_evals]

        # 4. 执行极速拉马克微调测试
        eval_idx = 0
        for cand_w, cand_l in candidates:
            eval_idx += 1
            # 临时修改参数 (对称双支节保持联动)
            for c_id in target_comps:
                graph.components[c_id].params["W"] = cand_w
                graph.components[c_id].params["L"] = cand_l

            cand_res = self.sp_simulator.simulate(graph, run_id=f"{run_id_prefix}_t{eval_idx}")
            if cand_res.success:
                cand_cost = _calc_local_cost(cand_res)
                if cand_cost < best_cost - 1e-4:
                    best_cost = cand_cost
                    best_w, best_l = cand_w, cand_l
                    improved = True

        # 5. 拉马克遗传反写 (Lamarckian Inheritance): 将最优获得的物理参数永久写入个体
        for c_id in target_comps:
            graph.components[c_id].params["W"] = best_w
            graph.components[c_id].params["L"] = best_l

        if improved:
            msg = f"拉马克局域微调成功[{target_comps}: W={orig_w:.2f}->{best_w:.2f}mm, L={orig_l:.2f}->{best_l:.2f}mm, 损耗代价降至 {best_cost:.4f}]"
            return True, msg
        else:
            return False, f"拉马克微调保持原状[当前尺寸已处于局域最优 W={orig_w:.2f}mm, L={orig_l:.2f}mm]"


def tune_individual_lamarckian(
    graph: CircuitGraph,
    sp_simulator: ADSSimulator,
    run_id: str = "lamarck"
) -> Tuple[bool, str]:
    """快捷入口函数: 对图执行拉马克局域微调"""
    tuner = LamarckianTuner(sp_simulator)
    return tuner.fine_tune_graph(graph, run_id_prefix=run_id)
