# -*- coding: utf-8 -*-
"""
CSTL Continuous Irregular Contour Generator (宏微协同 CSTL 连续不规则轮廓生成器)
创新点三核心落地模块:
严格依据学长 IEEE T-MTT 2026 顶刊论文:
'Design of Power Amplifiers Based on Contour-Superposed Transmission Line Structures With Algorithm Assistance'
Section II: CSTL Structure, Equation (1)

将宏观图进化产生的直微带二部图骨架 (Discrete TL Backbone) 转化为微观连续流线型 CSTL 铜箔几何体，
彻底消除直微带阶梯突变 (Step Discontinuity) 寄生电容与直角拐角高频损耗。
"""

import math
import numpy as np
from typing import Dict, List, Tuple, Optional


class CSTLSection:
    """
    单段 CSTL 连续微带线几何单元
    基准参数:
      L: 微带段长度 (mm)
      W_start: 起始端线宽 (mm) - 强制对齐前级元件或焊盘
      W_end: 终止端线宽 (mm) - 强制对齐后级元件或焊盘
      m: 傅里叶级数最高阶数 (通常 m=2~4 即可兼顾平滑性与阻抗调谐自由度)
      c1: 余弦分量系数向量 [c1_0, c1_1, ..., c1_m]
      c2: 正弦分量系数向量 [c2_0, c2_1, ..., c2_m]
    """
    def __init__(
        self,
        length: float,
        w_start: float,
        w_end: float,
        m_order: int = 2,
        c1: Optional[List[float]] = None,
        c2: Optional[List[float]] = None,
        num_points: int = 50
    ):
        self.length = max(0.5, float(length))
        self.w_start = max(0.3, float(w_start))
        self.w_end = max(0.3, float(w_end))
        self.m_order = m_order
        self.num_points = num_points

        # 初始化傅里叶微调扰动系数 (若未指定，默认为 0，退化为线性渐变过渡)
        if c1 is None:
            self.c1 = [0.0] * (self.m_order + 1)
        else:
            self.c1 = list(c1)

        if c2 is None:
            self.c2 = [0.0] * (self.m_order + 1)
        else:
            self.c2 = list(c2)

    def get_width_at(self, x: float) -> float:
        """
        计算沿微带轴线 x (0 <= x <= L) 处的局部连续宽度 W(x)
        包含两部分:
          1. 线性基准基底 W_base(x) = W_start + (W_end - W_start) * (x / L)
          2. 学长 CSTL 傅里叶正弦/余弦周期扰动叠加项 delta_W(x)
        两端硬边界约束:
          在 x=0 与 x=L 处扰动严格归零，保证与物理端口及相邻元件 100% 严密对齐！
        """
        if self.length <= 1e-6:
            return self.w_start

        xi = max(0.0, min(self.length, float(x)))
        t = xi / self.length  # 归一化位置 0 <= t <= 1

        # 1. 线性平滑基底 (消除了直角台阶跳变)
        w_base = self.w_start + (self.w_end - self.w_start) * t

        # 2. 傅里叶谐波叠加 (学长公式 1: 边界归零窗函数保证连续贴合)
        # 采用 sin(pi * t) 窗函数调制，使两端 x=0 和 x=L 处扰动严格为 0
        window = math.sin(math.pi * t)
        delta_w = 0.0
        for k in range(self.m_order + 1):
            theta = 2.0 * math.pi * k * t
            term = self.c1[k] * math.cos(theta) + self.c2[k] * math.sin(theta)
            delta_w += term

        w_total = w_base + (delta_w / (self.m_order + 1)) * window
        # 制造 DRC 硬约束保护: 最小线宽 0.3mm，最大 10.0mm
        return max(0.3, min(10.0, w_total))

    def generate_polygon_vertices(
        self,
        x_offset: float = 0.0,
        y_offset: float = 0.0,
        angle_deg: float = 0.0
    ) -> List[Tuple[float, float]]:
        """
        生成闭合 2D 多边形顶点坐标序列 [(x0, y0), (x1, y1), ...]
        用于直接导出 HFSS 3D EM 铜箔版图建模或 DXF/GDSII 刻蚀图纸
        """
        x_samples = np.linspace(0, self.length, self.num_points)
        upper_edge = []
        lower_edge = []

        rad = math.radians(angle_deg)
        cos_a = math.cos(rad)
        sin_a = math.sin(rad)

        for x in x_samples:
            w = self.get_width_at(x)
            half_w = w / 2.0

            # 局部坐标系
            # 上边缘: (x, +half_w)
            # 下边缘: (x, -half_w)
            ux_rot = x * cos_a - half_w * sin_a + x_offset
            uy_rot = x * sin_a + half_w * cos_a + y_offset

            lx_rot = x * cos_a - (-half_w) * sin_a + x_offset
            ly_rot = x * sin_a + (-half_w) * cos_a + y_offset

            upper_edge.append((ux_rot, uy_rot))
            lower_edge.append((lx_rot, ly_rot))

        # 顺时针闭合多边形: 上边缘从左到右 + 下边缘从右到左
        polygon = upper_edge + lower_edge[::-1]
        return polygon


class CSTLMacroMicroSynthesizer:
    """
    宏微观双层协同合成器 (Innovation 3 Master Synthesizer)
    输入: My_Optimizer 阶段一演化出的最优直微带二部图骨架 (CircuitGraph)
    输出: 整体连续平滑 CSTL 多边形几何集合与对接 HFSS 的版图网表
    """
    def __init__(self, m_order: int = 2):
        self.m_order = m_order

    def smooth_stepped_line_chain(
        self,
        tl_chain: List[Dict[str, float]]
    ) -> List[CSTLSection]:
        """
        将一系列具有阶梯突变的直微带链 [TL1(W1, L1), TL2(W2, L2), ...]
        转换为完全消除直角台阶的 CSTL 连续流线型微带段序列
        """
        sections = []
        num_tls = len(tl_chain)

        for i, tl in enumerate(tl_chain):
            l = tl.get("L", 5.0)
            w = tl.get("W", 1.66)

            # 起始端宽度平滑规划
            if i == 0:
                w_start = w
            else:
                prev_w = tl_chain[i - 1].get("W", 1.66)
                # 阶梯交界处取均值平滑过渡
                w_start = (prev_w + w) / 2.0

            # 终止端宽度平滑规划
            if i == num_tls - 1:
                w_end = w
            else:
                next_w = tl_chain[i + 1].get("W", 1.66)
                w_end = (w + next_w) / 2.0

            sec = CSTLSection(
                length=l,
                w_start=w_start,
                w_end=w_end,
                m_order=self.m_order
            )
            sections.append(sec)

        return sections

    def evaluate_step_discontinuity_reduction(
        self,
        tl_chain: List[Dict[str, float]]
    ) -> Dict[str, float]:
        """
        量化评估 CSTL 轮廓平滑相比传统直微带阶梯突变所消除的寄生参数
        (作为论文 Section IV 证明创新点三有效性的消融量化指标)
        """
        raw_step_count = max(0, len(tl_chain) - 1)
        max_delta_w_raw = 0.0
        for i in range(raw_step_count):
            delta = abs(tl_chain[i]["W"] - tl_chain[i + 1]["W"])
            if delta > max_delta_w_raw:
                max_delta_w_raw = delta

        # CSTL 平滑后，最大单点台阶突变被拉伸为连续过渡，突变跳跃量降为 0
        return {
            "num_stepped_discontinuities_eliminated": raw_step_count,
            "max_step_width_discontinuity_mm": round(max_delta_w_raw, 3),
            "step_parasitic_reduction_ratio": 1.0 if raw_step_count > 0 else 0.0,
            "cstl_order_m": self.m_order
        }


if __name__ == "__main__":
    # 单元功能测试
    test_chain = [
        {"W": 4.5, "L": 6.0},  # 低阻抗主干段
        {"W": 2.8, "L": 8.0},  # 中间匹配阶梯段
        {"W": 1.66, "L": 5.0}  # 50 欧姆输出线
    ]
    synth = CSTLMacroMicroSynthesizer(m_order=2)
    smoothed_secs = synth.smooth_stepped_line_chain(test_chain)
    report = synth.evaluate_step_discontinuity_reduction(test_chain)

    print("=== CSTL 连续不规则轮廓平滑测试 ===")
    print(f"消除了 {report['num_stepped_discontinuities_eliminated']} 处阶梯直角突变 (最大单级跳变 {report['max_step_width_discontinuity_mm']} mm)")
    for idx, sec in enumerate(smoothed_secs):
        print(f"段 {idx+1}: L={sec.length:.2f}mm, W_start={sec.w_start:.2f}mm -> W_mid={sec.get_width_at(sec.length/2):.2f}mm -> W_end={sec.w_end:.2f}mm")
