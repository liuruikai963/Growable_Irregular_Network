# -*- coding: utf-8 -*-
"""
微带线解析求解 (v19 / #73 与 #72 的物理换算基础)

提供 W <-> Z0 <-> eps_eff <-> lambda_g 的一致换算。采用 Hammerstad-Jensen (1980)
闭式分析式 + 二分法数值反解, 保证"正解 -> 反解"严格自洽 (避免解析反解公式与
分析公式互不吻合导致的设计偏差)。
"""
import math
from typing import Tuple

# 默认衬底 (与 My_Optimizer/core/ads_hb_simulator.py 的 MSub1 完全一致)
import config
DEFAULT_H_MM = config.SUB_H_MM
DEFAULT_ER = config.SUB_ER

ETA0 = 376.730313668   # 自由空间波阻抗 (Ohm)
C0_MM_GHZ = 299.792458  # 光速, 单位换算为 mm*GHz


def validate_dimensions(w_mm, l_mm):
    """仅校验全阶段共用工艺下限/网表精度；模型和搭接另行校验。"""
    if not math.isfinite(w_mm) or w_mm < config.TL_MIN_WIDTH_MM - 1e-9:
        raise ValueError(f'线宽 {w_mm} mm 小于工艺下限 {config.TL_MIN_WIDTH_MM} mm 或非有限')
    if not math.isfinite(l_mm) or l_mm < config.TL_DIMENSION_RESOLUTION_MM:
        raise ValueError(f'线长 {l_mm} mm 非正、非有限或低于网表分辨率')


def parameter_bounds(value, parameter):
    """每个W/L以自身初值建立搜索窗口，禁止把优化窗口称为物理界限。"""
    if parameter not in ('W', 'L'):
        raise ValueError(f'未知微带尺寸参数: {parameter}')
    minimum = config.TL_MIN_WIDTH_MM if parameter == 'W' else config.TL_DIMENSION_RESOLUTION_MM
    span = config.TL_SEARCH_RELATIVE_SPAN
    if not math.isfinite(value) or value < minimum - 1e-9 or not 0 < span < 1:
        raise ValueError(f'非法尺寸初值或相对搜索比例: {parameter}={value}, span={span}')
    return max(minimum, value * (1 - span)), value * (1 + span)


def eps_eff(w_mm: float, h_mm: float = DEFAULT_H_MM, er: float = DEFAULT_ER) -> float:
    """Hammerstad-Jensen 有效介电常数。"""
    u = max(w_mm / h_mm, 1e-6)
    a = (1.0 + math.log((u ** 4 + (u / 52.0) ** 2) / (u ** 4 + 0.432)) / 49.0
         + math.log(1.0 + (u / 18.1) ** 3) / 18.7)
    b = 0.564 * ((er - 0.9) / (er + 3.0)) ** 0.053
    return (er + 1.0) / 2.0 + (er - 1.0) / 2.0 * (1.0 + 10.0 / u) ** (-a * b)


def z0_from_w(w_mm: float, h_mm: float = DEFAULT_H_MM, er: float = DEFAULT_ER) -> float:
    """微带特征阻抗 (Hammerstad-Jensen 分析式)。"""
    u = max(w_mm / h_mm, 1e-6)
    f1 = 6.0 + (2.0 * math.pi - 6.0) * math.exp(-((30.666 / u) ** 0.7528))
    ee = eps_eff(w_mm, h_mm, er)
    return ETA0 / (2.0 * math.pi) * math.log(f1 / u + math.sqrt(1.0 + (2.0 / u) ** 2)) / math.sqrt(ee)


def w_from_z0(z0: float, h_mm: float = DEFAULT_H_MM, er: float = DEFAULT_ER,
              lo_mm: float = 1e-3, hi_mm: float = 60.0, tol: float = 1e-9) -> float:
    """由 Z0 反解线宽 (二分法, 对 z0_from_w 严格互逆)。"""
    if not (2.0 < z0 < 300.0):
        raise ValueError(f"目标特征阻抗超出微带可实现范围: {z0} Ohm")
    # z0 随 W 单调递减
    lo, hi = lo_mm, hi_mm
    for _ in range(200):
        mid = 0.5 * (lo + hi)
        if z0_from_w(mid, h_mm, er) > z0:
            lo = mid
        else:
            hi = mid
        if hi - lo < tol:
            break
    return 0.5 * (lo + hi)


def lambda_g_mm(freq_ghz: float, w_mm: float,
                h_mm: float = DEFAULT_H_MM, er: float = DEFAULT_ER) -> float:
    """导波长 (mm)。lambda_g = c / (f * sqrt(eps_eff))。"""
    ee = eps_eff(w_mm, h_mm, er)
    return C0_MM_GHZ / (freq_ghz * math.sqrt(ee))


def quarter_wave_mm(freq_ghz: float, w_mm: float,
                    h_mm: float = DEFAULT_H_MM, er: float = DEFAULT_ER) -> float:
    return lambda_g_mm(freq_ghz, w_mm, h_mm, er) / 4.0


def te10_cutoff_width_mm(freq_ghz: float, er: float = DEFAULT_ER) -> float:
    """
    横向高阶模 (TE10) 起振的线宽上限近似: W < c / (2 f sqrt(er))。
    超过则面内出现横向谐振, 准 TEM 单模假设失效 (#35 的 W<=9mm 上限即源于此)。
    """
    return C0_MM_GHZ / (2.0 * freq_ghz * math.sqrt(er))


def max_width_mm(f_max_ghz: float, er: float = DEFAULT_ER, safety: float = 0.5) -> float:
    """带内最高频仍保持单模传输的保守线宽上限 (取 TE10 截止的 safety 倍)。"""
    return safety * te10_cutoff_width_mm(f_max_ghz, er)


def sync_check(h_mm: float = DEFAULT_H_MM, er: float = DEFAULT_ER) -> Tuple[float, int, float]:
    """
    自检: 对若干 Z0 做 (W -> Z0 -> W) 往返, 返回 (最大相对误差, 样本数, 最大Z0误差)。
    """
    worst_w = 0.0
    worst_z = 0.0
    n = 0
    for z in (10.0, 20.0, 35.0, 50.0, 70.0, 100.0, 130.0):
        w = w_from_z0(z, h_mm, er)
        z_back = z0_from_w(w, h_mm, er)
        worst_w = max(worst_w, abs(z_back - z) / z)
        n += 1
    return worst_w, n, worst_z


if __name__ == "__main__":
    print(f"50 Ohm 线宽 = {w_from_z0(50.0):.4f} mm")
    print(f"13.5 Ohm 线宽 = {w_from_z0(13.5):.4f} mm")
    print(f"lambda_g @2.7GHz (50Ohm) = {lambda_g_mm(2.7, w_from_z0(50.0)):.3f} mm")
    print(f"TE10 上限 @3.6GHz = {te10_cutoff_width_mm(3.6):.2f} mm")
    err, n, _ = sync_check()
    print(f"往返一致性: 最大相对误差 {err:.3e} (样本 {n})")
