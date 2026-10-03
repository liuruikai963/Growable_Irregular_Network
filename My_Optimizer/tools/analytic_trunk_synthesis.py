# -*- coding: utf-8 -*-
"""
[OFFLINE THEORETICAL CALCULATOR / 离线理论验算工具 - 未接入自生长流水线]
#73 主干解析定向生长 —— 由实测 Z_opt(f) 推导多节阶梯的"理论目标"
注意: 本模块仅作为离线理论验算与目标评估辅助工具存在，当前三大自生长流水线未接入本模块。
主干实际自生长完全由 core/physics_guided_operators.py 中的确定性算子自主执行。

定位 (须诚实陈述, 见 planning/算法重构计划.md #73 与 AGENTS.md 铁律边界):
  本模块只产出**目标**(节数 N、各节目标特征阻抗、各节电长度初值、支节解耦位 d_i),
  不产出种子。算法仍从"1 根单主干"起步朝该目标裂变生长 —— 合规(禁的是种子, 不是目标)。

设计链路:
  ① 取中心频点 Z_opt(fc) = R + jX;
  ② 消电抗: 在漏极端串入 X_cancel = -X 的电抗元件, 使变换器面对纯实数 R;
     (切比雪夫闭式理论仅对实数端接成立 —— 复数负载必须先消电抗, 见 #73 与既有记忆)
  ③ 切比雪夫闭式定节数 N (Γ0 = 源端负载失配, Γm = 带内最大允许反射, w = 相对带宽);
  ④ 各节目标阻抗取指数(几何)渐变工程初值; 各节电长度初值 λg/4 @ fc, 允许算法自调;
  ⑤ 支节解耦位 d_i: 由"从漏极累积电长度 θ(f0_i) = 90°"反解物理距离。

**节数公式的严格推导 (与计划原文口径的差异须显式告知)**:
  计划原文简记为 N = ceil[acosh(1/Γm)/acosh(1/sin(π/2·√W))]。
  本模块采用由小反射理论+切比雪夫多项式严格推出的标准式:
      |Γ(θ)| = |A·T_N(secθm·cosθ)|,  Γ(0) = Γ0 = |(Z_L-Z0)/(Z_L+Z0)|
      Γ0 = Γm·T_N(secθm)  =>  secθm = cosh(acosh(Γ0/Γm)/N)
      θm = (π/2)(1-w/2)   =>  cosθm = sin(πw/4)
      =>  N = ceil[ acosh(Γ0/Γm) / acosh(1/sin(πw/4)) ]
  自检: 对 Z0=50, Z_L=100, w=1.0, Γm=0.05 本式给出 N=3, 与 Pozar《Microwave Engineering》
  Table 5.4 的教科书结果一致。
  计划原文的 acosh(1/Γm) 是 Γ0→1 (极大阻抗比) 时的特例; 本项目中心频点 Γ0≈0.575,
  沿用特例会高估节数 (且其 sin(π/2·√W) 口径 W→0 时 N→0, 亦自洽但节数明显偏多)。
"""
import json
import math
import os
import sys
from typing import Any, Dict, List, Optional

CORE_DIR = os.path.dirname(os.path.abspath(__file__))
MY_OPT_DIR = os.path.dirname(CORE_DIR)
PROJECT_ROOT = os.path.dirname(MY_OPT_DIR)
for _p in (CORE_DIR, MY_OPT_DIR, PROJECT_ROOT):
    if _p not in sys.path:
        sys.path.insert(0, _p)

import config  # noqa: E402
from microstrip import (C0_MM_GHZ, DEFAULT_ER, DEFAULT_H_MM, eps_eff,
                        lambda_g_mm, max_width_mm, te10_cutoff_width_mm,
                        w_from_z0, z0_from_w)  # noqa: E402
from target_guard import ensure_target  # noqa: E402

Z0_SYS = 50.0
GAMMA_M_DEFAULT = 0.2512     # 带内最大允许反射 |S11| <= -12 dB
W_MIN_MM = 0.3               # 制造下限
W_MAX_CAP_MM = 9.0           # #35 单模线宽工程上限


def _acosh(x: float) -> float:
    return math.log(x + math.sqrt(x * x - 1.0))


def chebyshev_section_count(gamma0: float, gamma_m: float, frac_bw: float) -> int:
    """
    切比雪夫多节变换器节数 N (严格闭式)。
      gamma0   : DC(θ=0) 总反射 = |(Z_L-Z0)/(Z_L+Z0)|
      gamma_m  : 带内等波纹最大反射
      frac_bw  : 相对带宽 w = (f_hi - f_lo)/f_center
    """
    if frac_bw <= 0.0 or frac_bw >= 2.0:
        raise ValueError(f"相对带宽非法: {frac_bw}")
    if not (0.0 < gamma_m < gamma0):
        raise ValueError(f"需满足 0 < Γm({gamma_m}) < Γ0({gamma0})")
    sec_theta_m = 1.0 / math.sin(math.pi * frac_bw / 4.0)
    return max(1, math.ceil(_acosh(gamma0 / gamma_m) / _acosh(sec_theta_m)))


def _interp_trajectory(traj: List[Dict[str, Any]], f: float) -> complex:
    pts = sorted(traj, key=lambda p: p["freq_ghz"])
    if f <= pts[0]["freq_ghz"]:
        p = pts[0]
        return complex(p["r_opt"], p["x_opt"])
    if f >= pts[-1]["freq_ghz"]:
        p = pts[-1]
        return complex(p["r_opt"], p["x_opt"])
    for i in range(len(pts) - 1):
        p1, p2 = pts[i], pts[i + 1]
        if p1["freq_ghz"] <= f <= p2["freq_ghz"]:
            t = (f - p1["freq_ghz"]) / (p2["freq_ghz"] - p1["freq_ghz"])
            return complex(p1["r_opt"] + t * (p2["r_opt"] - p1["r_opt"]),
                           p1["x_opt"] + t * (p2["x_opt"] - p1["x_opt"]))
    return complex(pts[-1]["r_opt"], pts[-1]["x_opt"])


def synthesize_trunk(
    trajectory: Optional[List[Dict[str, Any]]] = None,
    band: Optional[tuple] = None,
    gamma_m: float = GAMMA_M_DEFAULT,
    h_mm: float = DEFAULT_H_MM,
    er: float = DEFAULT_ER,
    golden_freqs: Optional[List[float]] = None,
) -> Dict[str, Any]:
    """产出主干阶梯的解析目标 (节数/各节阻抗/各节长度初值/支节解耦位)。"""
    if trajectory is None:
        trajectory = ensure_target()
    lo, hi = band if band else config.TARGET_BAND
    if golden_freqs is None:
        golden_freqs = [p["freq_ghz"] for p in sorted(trajectory, key=lambda x: x["freq_ghz"])]

    f_c = 0.5 * (lo + hi)
    z_c = _interp_trajectory(trajectory, f_c)
    r_opt, x_opt = z_c.real, z_c.imag

    gamma0 = abs((Z0_SYS - r_opt) / (Z0_SYS + r_opt))
    frac_bw = (hi - lo) / f_c
    n_sec = chebyshev_section_count(gamma0, gamma_m, frac_bw)

    # 指数(几何)渐变工程初值
    ratio = r_opt / Z0_SYS
    z_sections = [Z0_SYS * (ratio ** ((k + 1) / n_sec)) for k in range(n_sec)]

    sections: List[Dict[str, Any]] = []
    cum_theta_coeff: List[float] = []   # 每节的 2π·l/v  (rad/GHz)
    cum_len: List[float] = []
    total_len = 0.0
    for k, zk in enumerate(z_sections):
        wk = w_from_z0(zk, h_mm, er)
        ee = eps_eff(wk, h_mm, er)
        v_mm_ghz = C0_MM_GHZ / math.sqrt(ee)      # 相速, mm*GHz
        lam_g = v_mm_ghz / f_c
        lk = lam_g / 4.0
        sections.append({
            "index": k + 1,
            "z_target_ohm": round(zk, 3),
            "w_mm": round(wk, 4),
            "eps_eff": round(ee, 4),
            "length_init_mm": round(lk, 4),
            "theta_at_fc_deg": 90.0,
        })
        # theta(f) = 2*pi*f*l/v  =>  系数 (rad/GHz)
        cum_theta_coeff.append(2.0 * math.pi * lk / v_mm_ghz)
        total_len += lk
        cum_len.append(total_len)

    # 支节解耦位: 从**漏极**起累积电长度 theta(f0_i) = 90deg 的物理距离 (首次穿越)。
    # 方向口径 (v19 修正): sections[0] 紧邻 50Ω 系统端口, sections[-1] 紧邻管芯; 从漏极出发
    # 必须**倒序**遍历, 否则算出的 d 是从输出端口量的距离, 与 resolve_decoupling_node
    # (从漏极量) 口径正好相反 —— 会造成"计划里的 d"与"算子里解的 d"对不上。
    # 注意 cum_len 是**累积**长度, 不能整体 reverse 当成分段长度用, 必须由分段长度重建。
    sec_len_from_drain = [s["length_init_mm"] for s in reversed(sections)]
    coeff_from_drain = list(reversed(cum_theta_coeff))     # 逐段系数 (已是分段量, 可直接倒序)
    cum_from_drain: List[float] = []
    _acc = 0.0
    for _lk in sec_len_from_drain:
        _acc += _lk
        cum_from_drain.append(_acc)

    stub_positions: List[Dict[str, Any]] = []
    for f0 in golden_freqs:
        target_theta = math.pi / 2.0
        pos = None
        prev_theta = 0.0
        prev_s = 0.0
        for k in range(n_sec):
            theta_here = prev_theta + coeff_from_drain[k] * f0
            s_here = cum_from_drain[k]
            if prev_theta < target_theta <= theta_here:
                frac = (target_theta - prev_theta) / (theta_here - prev_theta)
                pos = prev_s + frac * (s_here - prev_s)
                break
            prev_theta, prev_s = theta_here, s_here
        stub_positions.append({
            "freq_ghz": f0,
            "decouple_d_mm": None if pos is None else round(pos, 4),
            "on_trunk": pos is not None,
            "theta_at_trunk_end_deg": round(sum(cum_theta_coeff) * f0 * 180.0 / math.pi, 2),
        })

    # 消电抗元件 (漏极端): X_cancel = -X_opt
    omega_c = 2.0 * math.pi * f_c * 1e9
    if abs(x_opt) < 1e-6:
        cancel = {"type": "none", "value": 0.0, "unit": "-", "x_ohm": 0.0}
    elif x_opt > 0:   # 感性 -> 串电容
        c_pf = 1.0 / (omega_c * abs(x_opt)) * 1e12
        cancel = {"type": "series_C", "value": round(c_pf, 5), "unit": "pF",
                  "x_ohm": round(-x_opt, 3)}
    else:             # 容性 -> 串电感
        l_nh = abs(x_opt) / omega_c * 1e9
        cancel = {"type": "series_L", "value": round(l_nh, 5), "unit": "nH",
                  "x_ohm": round(-x_opt, 3)}

    w_limit = max_width_mm(hi, er)
    caveats: List[str] = []
    wide = [s for s in sections if s["w_mm"] > W_MAX_CAP_MM]
    if wide:
        z_min_wide = min(s["z_target_ohm"] for s in wide)
        caveats.append(
            f"{len(wide)} 节目标线宽超过 #35 工程上限 {W_MAX_CAP_MM}mm "
            f"(最宽 {max(s['w_mm'] for s in wide):.2f}mm @Z={z_min_wide:.2f}Ω); "
            f"需以对称并联双支节等效分流, 或接受该节超出单模保守窗 "
            f"(TE10 硬截止 {te10_cutoff_width_mm(hi, er):.2f}mm)")
    if any(not s["on_trunk"] for s in stub_positions):
        miss = [f"{s['freq_ghz']}" for s in stub_positions if not s["on_trunk"]]
        caveats.append(f"频点 {miss} 的 λ/4 解耦位落在主干之外 (该频点 2f0 无解耦节点)")

    # 切比雪夫闭式的适用范围诚实告警: 其理论假设负载为**恒定实数**
    r_band = [(p["freq_ghz"], p["r_opt"]) for p in sorted(trajectory, key=lambda x: x["freq_ghz"])]
    r_min = min(r for _, r in r_band)
    r_max = max(r for _, r in r_band)
    caveats.append(
        f"切比雪夫闭式假定端接为恒定实数, 而实测 R_opt 全带由 {r_max:.2f}Ω "
        f"({r_band[0][0]}GHz) 变到 {r_min:.2f}Ω ({r_band[-1][0]}GHz), 比值达 {r_max/r_min:.2f}×; "
        f"故 N={n_sec} 只是**中心频点**的最少节数, 全带平坦所需的额外自由度须由"
        f"生长/精调阶段与偏置低通阶梯承担 —— 本步给出的是起点不是终点"
    )
    if n_sec <= 2:
        caveats.append(
            f"中心频点仅需 {n_sec} 节 (与 v18 冠军谱系 L_pure 的 2 节主干一致); "
            f"多节涌现的物理驱动来自谐波整形与偏置低通, 而非基波匹配本身"
        )

    return {
        "center_freq_ghz": f_c,
        "z_opt_at_center": {"r": round(r_opt, 3), "x": round(x_opt, 3)},
        "gamma0": round(gamma0, 4),
        "gamma_m": gamma_m,
        "frac_bandwidth": round(frac_bw, 4),
        "band": [lo, hi],
        "n_sections": n_sec,
        "sections": sections,
        "reactance_cancel": cancel,
        "trunk_total_length_mm": round(total_len, 3),
        "stub_decouple_positions": stub_positions,
        "w_single_mode_limit_mm": round(w_limit, 3),
        "w_manufacturing_min_mm": W_MIN_MM,
        "caveats": caveats,
    }


def print_report(plan: Dict[str, Any]) -> None:
    print("=" * 92)
    print(f"  #73 主干解析目标 (Z_opt 实测驱动)  band={plan['band']} GHz  中心={plan['center_freq_ghz']:.2f} GHz")
    print("=" * 92)
    zc = plan["z_opt_at_center"]
    print(f"  中心频点 Z_opt = {zc['r']:.2f} {'+' if zc['x'] >= 0 else '-'} j{abs(zc['x']):.2f} Ω")
    print(f"  Γ0 = {plan['gamma0']:.4f}   Γm = {plan['gamma_m']:.4f}   w = {plan['frac_bandwidth']:.4f}")
    print(f"  => 切比雪夫节数 N = {plan['n_sections']}")
    print(f"  消电抗元件: {plan['reactance_cancel']['type']} "
          f"{plan['reactance_cancel']['value']} {plan['reactance_cancel']['unit']}")
    print("-" * 92)
    print(f"  {'节':^4} | {'Z_target(Ω)':^12} | {'W(mm)':^9} | {'λg/4 长度初值(mm)':^18} | {'θ@fc':^7}")
    for s in plan["sections"]:
        print(f"  {s['index']:^4} | {s['z_target_ohm']:^12.3f} | {s['w_mm']:^9.4f} | "
              f"{s['length_init_mm']:^18.4f} | {s['theta_at_fc_deg']:^7.1f}")
    print("-" * 92)
    print(f"  主干总长 = {plan['trunk_total_length_mm']:.3f} mm   (单模宽上限≈{plan['w_single_mode_limit_mm']:.2f} mm)")
    print("  支节解耦位 (从漏极起算的累积电长度 90° 处):")
    for s in plan["stub_decouple_positions"]:
        d = "主干之外" if s["decouple_d_mm"] is None else f"{s['decouple_d_mm']:.3f} mm"
        print(f"     f0={s['freq_ghz']:>5.2f} GHz -> d = {d}")
    if plan["caveats"]:
        print("  [注意]")
        for c in plan["caveats"]:
            print(f"    - {c}")
    print("=" * 92)


if __name__ == "__main__":
    p = synthesize_trunk()
    print_report(p)
    out = os.path.join(PROJECT_ROOT, "My_Optimizer", "results", "analytic_trunk_plan.json")
    os.makedirs(os.path.dirname(out), exist_ok=True)
    with open(out, "w", encoding="utf-8") as f:
        json.dump(p, f, indent=2, ensure_ascii=False)
    print(f"saved -> {out}")
