# -*- coding: utf-8 -*-
"""
Input Matching Network Evaluator (输入匹配网络评估器, 版本十一 #8-B)

物理对象: 源–栅二端口输入匹配网络 (纯 S 参数目标, 无大信号 HB, 单次 <0.02s 超轻量)。
输入网络复用三端口译码器的 P1(源)/P2(栅) 端口映射, ADSSimulator 自动识别二端口退化为 S11/S21。

与输出网络 (HB 大信号目标) 的互补关系:
  - 输出网络: 决定功率/效率上限 (HB: PAE, Pout)
  - 输入网络: 决定增益/驱动摆幅/源反射/栅极谐波终端 (S 参数: S11 源反射, S21 源→栅传输,
    |S21| 带内平坦度=驱动摆幅一致性, 2f₀ 栅极谐波短路)

优化目标 (纯 S 参数, 真实物理):
  t1 (f1): -min|S11| 源反射深度 (minimize → 最大化带内最深反射抑制, 源匹配质量)
  t2 (f2): S21 传输增益损失 (minimize → 源→栅主路透射越接近 0dB 越好, 驱动效率)
  t3 (f3): -|S21| 带内平坦度 (minimize → 驱动摆幅在全频带一致, 宽带激励一致性)
  约束违反 (CV): 源反射门禁 / S21 插损门禁 / 带内稳定性 (k_min_band>0)

本模块为输入网络短轮次演化提供评估入口, 不改造输出侧评估逻辑。
"""

import os
import sys
import copy
from dataclasses import dataclass, field
from typing import Optional, List, Tuple

from ads_simulator import ADSSimulator, SimulationResult
from circuit_graph import CircuitGraph
from physics_guided_operators import classify_mismatch_profile


if sys.stdout:
    try:
        sys.stdout.reconfigure(encoding='utf-8', errors='replace')
    except Exception:
        pass


@dataclass
class InputNetworkResult:
    """输入匹配网络 S 参数评估结果"""
    success: bool
    sp_result: Optional[SimulationResult] = None
    f1: float = 0.0                  # -min|S11|_band (minimize: 代内最深反射抑制)
    f2: float = 0.0                  # S21 损失 (minimize: 源→栅 主路透射损失)
    f3: float = 0.0                  # -|S21|_band_min (minimize: 驱动摆幅最低, 平坦性)
    fitness: float = 999.0
    constraint_violation: float = 0.0    # CV (<= epsilon 为可行)
    mismatch_profile: str = 'FLAT'       # 带内失配光谱画像, 驱动输入生长路由
    mean_s11_band: float = 0.0
    mean_s21_band: float = 0.0
    s21_flatness: float = 0.0            # |S21_band_max - S21_band_min| 或 std
    k_min_band: float = 1.0
    error_msg: str = ""


def is_input_graph_geometrically_valid(graph: CircuitGraph) -> Tuple[bool, str]:
    """版本十四 #35: 输入网络单微带宽度安全限 W <= 9.0 mm (杜绝高频横向高阶模畸变)"""
    total_len = 0.0
    for c_id, comp in graph.components.items():
        if comp.comp_type == 'TL':
            w = comp.params.get('W', 0.0)
            l = comp.params.get('L', 0.0)
            if w < 0.20 or w > 9.0:
                return False, f"微带宽度异常: W={w:.2f}mm 超出 [0.2, 9.0]"
            if l < 0.20 or l > 35.0:
                return False, f"微带长度异常: L={l:.2f}mm"
            total_len += l
    if total_len > 75.0:
        return False, f"输入微带总长超标: {total_len:.1f}mm > 75mm"
    return True, "几何合法"


class InputNetworkEvaluator:
    """
    输入匹配网络 S 参数评估器 (版本十二 #22/23/29 升级)
    """
    def __init__(
        self,
        s11_gate_db: float = -10.0,
        s21_gate_db: float = -1.2,
        gate_z_ohm: complex = complex(2.785, 8.195),
        clean_temp: bool = True
    ):
        self.s11_gate_db = s11_gate_db
        self.s21_gate_db = s21_gate_db
        self._eval_cache: dict = {}

        self.sp_simulator = ADSSimulator(
            f_start_ghz=1.6,
            f_stop_ghz=4.2,
            f_step_ghz=0.05,
            target_band=(1.8, 3.6),
            z_port1=50.0,
            z_port2=complex(gate_z_ohm),
            clean_temp=clean_temp
        )

    def evaluate(self, graph: CircuitGraph, run_id: str = "input_eval", generation: int = 1, max_gen: int = 20) -> InputNetworkResult:
        """评估输入网络（纯 S 参数）"""
        geo_valid, geo_msg = is_input_graph_geometrically_valid(graph)
        if not geo_valid:
            return InputNetworkResult(
                success=False,
                fitness=999.0,
                constraint_violation=500.0,
                error_msg=f"前置几何死区瞬杀: {geo_msg}"
            )

        try:
            sp = self.sp_simulator.simulate(graph, run_id=run_id)
        except Exception as e:
            return InputNetworkResult(success=False, error_msg=f"S参数仿真异常: {e}")

        if not sp.success:
            return InputNetworkResult(success=False, error_msg=sp.error_msg)

        mean_s11 = sp.mean_s11_band
        mean_s21 = sp.mean_s21_band

        # 目标带内 S21 序列提取 (1.8 ~ 3.6 GHz)
        in_band_s21 = [db for f, db in zip(sp.freqs_ghz, sp.s21_db) if 1.8 - 1e-4 <= f <= 3.6 + 1e-4]
        min_s21 = min(in_band_s21) if in_band_s21 else mean_s21
        s21_flatness = abs(max(in_band_s21) - min_s21) if in_band_s21 else 0.0

        # 1. f1: 源反射物理充足区门禁与微调 (minimize: 目标 -10dB 即达成 >90% 功率注入)
        # 当 max_s11 > -10.0 dB 时以斜率 2.0 严厉惩罚失配；进入 <= -10.0 dB 充足区后以斜率 0.05 轻微优化，
        # 彻底杜绝为了把 -10dB 刷成 -20dB 而盲目堆砌并联支节的伪优化
        s11_excess = max(0.0, sp.max_s11_band - (-10.0))
        f1 = s11_excess * 2.0 + 0.05 * sp.max_s11_band

        # 2. f2: 源→栅平均传输损失 (minimize: 平均透射损耗越小越好, 鼓励低损耗级联主干)
        f2 = -mean_s21 if mean_s21 > -50.0 else 30.0

        # 3. f3: 驱动摆幅平坦度 (minimize: 带内波动越小越平坦, 形成宽带均衡激励)
        f3 = s21_flatness

        # 版本十四 #34: 3.6 GHz 高频端反射针对性补偿 (防止高频端管芯失配滚降)
        s11_36 = -10.0
        for f, db in zip(sp.freqs_ghz, sp.s11_db):
            if abs(f - 3.6) < 0.06:
                s11_36 = db
                break
        f_high_comp = max(0.0, s11_36 - (-9.0)) * 1.5

        # 4. 动态退火 CV 约束: 门禁动态爬坡
        gen_ratio = min(1.0, max(0.0, generation / max_gen))
        current_s11_gate = -6.0 + (-4.0) * gen_ratio

        cv = 0.0
        if mean_s11 > current_s11_gate:
            cv += (mean_s11 - current_s11_gate) * 0.5
        if mean_s21 < self.s21_gate_db:
            cv += (self.s21_gate_db - mean_s21) * 0.8
        k_min = getattr(sp, 'k_min_band', 1.0)
        cv += max(0.0, -k_min) * 1.0

        # 失配画像 (驱动输入生长路由器: FLAT/EDGE/SPIKE/GOOD)
        profile = classify_mismatch_profile(sp.s11_complex, target_band=(1.8, 3.6))

        fitness = f1 + f2 * 2.0 + f3 * 1.5 + f_high_comp + cv * 4.0

        return InputNetworkResult(
            success=True,
            sp_result=sp,
            f1=f1,
            f2=f2,
            f3=f3,
            fitness=fitness,
            constraint_violation=cv,
            mismatch_profile=profile,
            mean_s11_band=mean_s11,
            mean_s21_band=mean_s21,
            s21_flatness=s21_flatness,
            k_min_band=k_min,
            error_msg=""
        )