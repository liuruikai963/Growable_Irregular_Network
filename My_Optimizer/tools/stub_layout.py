# -*- coding: utf-8 -*-
"""
[OFFLINE THEORETICAL CALCULATOR / 离线理论验算工具 - 未接入自生长流水线]
#72 / #72B 谐波支节解析布点 + 由实测 Z_opt(2f0) 反推尺寸
注意: 本模块仅作为离线理论验算与目标评估辅助工具存在，当前三大自生长流水线未接入本模块。
谐波支节在线切开挂载完全由 core/physics_guided_operators.py 中的 op_insert_in_line_tap_and_stub 自主执行。

定位: 把支节的"位置/长度/宽度"从**搜索量**降为**计算量**, 只在"根数"上保留
逐根 HB 增量裁决 (#72)。位置由 λ/4@f0 解耦条件给出; 尺寸由 #74B 实测 Z_opt(2f0) 反推。

三条必须显式声明的假设 (不声明就是掩盖误差来源):
  A1 **主干在支节处 @2f0 的电纳未知**: 实测只给出漏极平面"总"目标 Z(2f0),
     无法解析拆出主干已贡献多少。故本模块让支节承担**全部**目标电纳 (上界估计),
     真值以 #72 第⑦步的 HB 逐根裁决为准 —— 反推式的职责是让算法站在正确起点。
  A2 **支节无损 -> 只能实现电纳, 不能实现电导**: 目标 Y=1/Z 的实部 G 无法由无耗
     支节提供, 须由主干/其它器官供给; 模块会报出残余 |G| 作为接口指标。
  A3 反推用支节自身 Z0 在该频点的 λg。

与计划 #72B 原文的差异 (按 AGENTS.md 要求直言):
  原文规定 `Z_stub = 1/|B_stub|`, 再 `θ = arctan(B_stub·Z_stub)`。代入即得
  `θ ≡ 45°` —— 因 Z_stub 是按 B 反定义的, 该式恒退化为 λg/8, 损失了"选线宽"这一
  自由度, 且与教科书 λg/4 短路支节的做法不一致。故本模块保留原文口径 (供追溯),
  并默认改用**标准做法**: 先定可制造线宽 (决定 Z0s), 再由 θ = arctan(±|B|·Z0s) 定长度。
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
from microstrip import (DEFAULT_ER, DEFAULT_H_MM, lambda_g_mm, w_from_z0,
                        z0_from_w)  # noqa: E402
from target_guard import check_target  # noqa: E402

HARMONIC_JSON = os.path.join(CORE_DIR, "harmonic_zopt_trajectory.json")
W_MIN_MM = 0.3
W_MAX_MM = 9.0
L_MIN_MM = 0.5                  # 长度下限: 蚀刻公差 ±0.1mm, 亚毫米支节不可制造
L_MAX_MM = 40.0                 # 长度上限: 单支节超过 ~40mm 已无版图意义 (主干总长仅 31mm)
DEFAULT_STUB_Z0 = 50.0          # 默认支节特征阻抗 (线宽约 1.67mm, 标准可制造)
THETA_MAX_DEG = 179.0           # 电长度上限 (短接形态趋近 λg/2=180° 即理想短路, 留 1° 防 tan 溢出)


def _theta_from_susceptance(b: float, z0s: float, form: str) -> float:
    """
    由**带符号**目标电纳 b (S) 反推电长度 θ (rad)。
      开路支节: Y_in = +j·Y0·tanθ   -> tanθ =  b·Z0s
      短接支节: Y_in = -j·Y0/tanθ   -> tanθ = -1/(b·Z0s)
    取 (0, π) 上的主值解: tanθ>=0 取 θ=atan(t); tanθ<0 取 θ=π+atan(t)。

    **必须允许 θ>π/2 (即长度超过 λg/4)** —— 否则短接支节的 tanθ 恒为正, 电纳恒为负,
    对容性目标 (b>0) 根本不可实现, 两形态竞争会因"短接候选本身是错的"而失真。
    理想短路 (b->∞) 退化到 θ=π/2 (开路) 与 θ=π (短接, 即 λg/2), 与教科书一致。
    """
    if abs(b) < 1e-12:
        return 0.0
    t = b * z0s if form == "open" else -1.0 / (b * z0s)
    return math.atan(t) if t >= 0.0 else math.pi + math.atan(t)


def invert_stub_dimensions(z_h: complex, f0_ghz: float, form: str,
                           z0_stub: Optional[float] = None,
                           h_mm: float = DEFAULT_H_MM, er: float = DEFAULT_ER) -> Dict[str, Any]:
    """#72B: 由实测 Z_opt(2f0) 反推单根支节的 (形态, 线宽, 长度)。"""
    r_h, x_h = z_h.real, z_h.imag
    denom = r_h * r_h + x_h * x_h
    if denom < 1e-12:
        return {"feasible": False, "reason": "目标 Z(2f0) ≈ 0 (理想短路): 直接用 VIA 接地即可, 无需支节"}

    g_t, b_t = r_h / denom, -x_h / denom          # Y = 1/Z = G + jB

    f_h = 2.0 * f0_ghz                            # 目标谐波频率
    z0s = float(z0_stub) if z0_stub else DEFAULT_STUB_Z0
    w_s = w_from_z0(z0s, h_mm, er)
    lam_h = lambda_g_mm(f_h, w_s, h_mm, er)

    theta_raw = _theta_from_susceptance(b_t, z0s, form)
    theta = min(theta_raw, math.radians(THETA_MAX_DEG))
    length = theta * lam_h / (2.0 * math.pi)

    # 反推自校验: 用 (w_s, length) 正算 2f0 处实际电纳, 与目标 b_t 对比。
    # 若因 THETA_MAX_DEG 截断或线宽被改, 此处会暴露误差, 不允许静默通过。
    tan_t = math.tan(theta)
    if form == "open":
        b_real = tan_t / z0s
    else:
        b_real = float("inf") if abs(tan_t) < 1e-9 else -1.0 / (z0s * tan_t)
    b_err = abs(b_real - b_t)

    # 教科书"理想 2f0 短路"参考长度 (形态决定)
    l_ideal = lam_h / (4.0 if form == "open" else 2.0)
    lam_f0 = lambda_g_mm(f0_ghz, w_s, h_mm, er)
    theta_f0_ideal_deg = math.degrees(2.0 * math.pi * l_ideal / lam_f0)

    # 实际所选长度在 f0 处的加载 (必须披露: 支节对基波的寄生电纳会牵动已匹配好的基波负载线)
    theta_f0 = 2.0 * math.pi * length / lam_f0
    if form == "open":
        b_f0 = math.tan(theta_f0) / z0s
    else:
        t_f0 = math.tan(theta_f0)
        b_f0 = float("inf") if abs(t_f0) < 1e-9 else -1.0 / (z0s * t_f0)

    feasible = (W_MIN_MM <= w_s <= W_MAX_MM) and (L_MIN_MM <= length <= L_MAX_MM) and (b_err <= 1e-6)
    out = {
        "feasible": feasible,
        "form": form,
        "freq_f0_ghz": f0_ghz,
        "freq_2f0_ghz": f_h,
        "target_z_2f0": {"r": round(r_h, 3), "x": round(x_h, 3)},
        "target_y_2f0": {"g": round(g_t, 5), "b": round(b_t, 5)},
        "z_stub_ohm": round(z0s, 3),
        "w_stub_mm": round(w_s, 4),
        "lambda_g_2f0_mm": round(lam_h, 4),
        "theta_deg": round(math.degrees(theta), 3),
        "length_mm": round(length, 4),
        "ideal_short_length_mm": round(l_ideal, 4),
        "theta_at_f0_deg": round(theta_f0_ideal_deg, 2),
        "theta_at_f0_actual_deg": round(math.degrees(theta_f0), 2),
        "susceptance_at_f0_s": (round(b_f0, 5) if math.isfinite(b_f0) else None),
        "fundamental_loading_note": (
            f"该支节在 f0={f0_ghz}GHz 呈 B={b_f0:+.5f} S 的并联加载 "
            f"(理想短路参考件在 f0 处为 {('0.00000 S 零加载' if form == 'open' else '零加载')}); "
            f"基波负载线的补偿须由 #65 配平对或主干承担"),
        "residual_g_note": f"目标电导 G={g_t:.5f} S (R≈{r_h:.2f}Ω) 无法由无耗支节提供, 须由主干承担",
        "b_realized_s": (round(b_real, 5) if math.isfinite(b_real) else None),
        "b_target_s": round(b_t, 5),
        "b_abs_err_s": (round(b_err, 9) if math.isfinite(b_err) else None),
        "theta_clamped": bool(theta_raw > math.radians(THETA_MAX_DEG) + 1e-12),
    }
    if not feasible:
        why = []
        if not (W_MIN_MM <= w_s <= W_MAX_MM):
            why.append(f"线宽 {w_s:.3f}mm 超出制造窗 [{W_MIN_MM},{W_MAX_MM}]mm")
        if not (L_MIN_MM <= length <= L_MAX_MM):
            why.append(f"长度 {length:.4f}mm 超出制造窗 [{L_MIN_MM},{L_MAX_MM}]mm")
        if not (b_err <= 1e-6):
            why.append(f"反推自校验失败: ΔB={b_err:.3e} S (θ 被截断至 {THETA_MAX_DEG}°)")
        out["reason"] = "; ".join(why)
    return out


def recommend_form(z_h: complex) -> Dict[str, Any]:
    """
    #72B 形态排序提示 —— 只决定候选派发顺序, 最终一律交 HB 裁决 (两形态都会算)。

    物理判据: 把目标阻抗按支节自身 Z0 归一化。
      |Z|<=0.10·Z0 (即 <=5Ω @50Ω)  -> 目标已接近理想短路, 短接支节 (λg/2, VIA 接地) 是
                                      自然且低 Q 宽带实现;
      否则                          -> 目标为电抗性终端, 开路支节免过孔、电抗连续可调。
    """
    r_h, x_h = z_h.real, z_h.imag
    zmag = math.hypot(r_h, x_h)
    if zmag <= 0.10 * DEFAULT_STUB_Z0:
        return {
            "primary_form": "short",
            "rationale": (f"|Z(2f0)|={zmag:.2f}Ω <=0.10·Z0={0.10 * DEFAULT_STUB_Z0:.1f}Ω "
                          f"-> 目标接近理想短路, 排序优先短接支节"),
        }
    return {
        "primary_form": "open",
        "rationale": (f"|Z(2f0)|={zmag:.2f}Ω >0.10·Z0 -> 目标呈电抗性 "
                      f"(R={r_h:.2f}Ω, X={x_h:+.2f}Ω), 排序优先开路支节"),
    }


def load_measured_harmonic_targets() -> List[Dict[str, Any]]:
    """读取 #74B 实测谐波目标 (强制要求 is_measured, 否则拒绝使用)。"""
    if not os.path.exists(HARMONIC_JSON):
        raise RuntimeError(
            f"未找到实测谐波目标 {HARMONIC_JSON}; 按铁律第 7 条, 谐波设计只能标注为"
            f"'基于教科书假设的初值', 不得据此宣称性能优势。请先运行 "
            f"Load_Pull_Engine/scan_harmonic_loadpull.py")
    with open(HARMONIC_JSON, "r", encoding="utf-8") as f:
        payload = json.load(f)
    meta = payload.get("metadata", {})
    if not meta.get("is_measured"):
        raise RuntimeError("谐波目标文件未标记 is_measured=True, 拒绝作为设计依据")
    fok, freasons, _ = check_target()
    if not fok:
        raise RuntimeError(f"基波目标已失效, 谐波目标随之作废: {freasons}")
    return payload.get("trajectory", [])


def build_stub_layout(z0_stub: float = DEFAULT_STUB_Z0) -> Dict[str, Any]:
    """产出全部频点的支节候选 (位置来自 #73 解耦位, 尺寸来自 #72B 反推)。"""
    from analytic_trunk_synthesis import synthesize_trunk

    trunk = synthesize_trunk()
    decouple = {s["freq_ghz"]: s for s in trunk["stub_decouple_positions"]}
    targets = load_measured_harmonic_targets()

    items: List[Dict[str, Any]] = []
    for t in targets:
        f0 = t["freq_ghz"]
        zh = t["second_harmonic_z_opt"]
        z = complex(zh["r"], zh["x"])
        rec = recommend_form(z)
        forms = [rec["primary_form"]] + [f for f in ("open", "short")
                                        if f != rec["primary_form"]]
        cands = [invert_stub_dimensions(z, f0, f, z0_stub=z0_stub) for f in forms]
        d = decouple.get(f0, {})
        items.append({
            "freq_ghz": f0,
            "decouple_d_mm": d.get("decouple_d_mm"),
            "on_trunk": d.get("on_trunk", False),
            "primary_form": rec["primary_form"],
            "rationale": rec["rationale"],
            "candidates": cands,
        })

    # 谐波优先级: 低频 2f0 优先 (低频端短路最不彻底, 是 Pdc 发热源头)
    items.sort(key=lambda it: it["freq_ghz"])

    cut_points = sorted({round(it["decouple_d_mm"], 3) for it in items
                         if it.get("on_trunk") and it["decouple_d_mm"] is not None})
    # 阶梯切分点同样从**漏极**起累计 (sections 顺序为 50Ω 端 -> 管芯端, 故需倒序)
    sec_cuts, acc = [], 0.0
    for s in reversed(trunk["sections"]):
        acc += s["length_init_mm"]
        sec_cuts.append(round(acc, 3))
    return {
        "stub_z0_ohm": z0_stub,
        "trunk": {
            "n_sections": trunk["n_sections"],
            "total_length_mm": trunk["trunk_total_length_mm"],
            "section_cut_points_mm": sec_cuts,
        },
        "stub_priority_order": [it["freq_ghz"] for it in items],
        "items": items,
        "unified_layout_cut_points_mm": cut_points,
        "assumptions": [
            "A1 支节承担全部目标电纳 (主干贡献未知, 上界估计) — 真值由 HB 逐根裁决",
            "A2 无耗支节只能实现电纳, 目标电导 G 由主干供给",
            "A3 λg 按支节自身 Z0 计算",
        ],
    }


def print_report(layout: Dict[str, Any]) -> None:
    print("=" * 100)
    print(f"  #72/#72B 谐波支节解析布点 (支节 Z0 = {layout['stub_z0_ohm']:.0f} Ω)")
    print("=" * 100)
    tr = layout["trunk"]
    print(f"  主干: {tr['n_sections']} 节, 总长 {tr['total_length_mm']:.3f} mm, "
          f"阶梯切分点 {tr['section_cut_points_mm']} mm")
    print(f"  统一布点切分点 (阻抗阶梯 ∪ 支节解耦位): {layout['unified_layout_cut_points_mm']} mm")
    print("-" * 100)
    for it in layout["items"]:
        d = "主干之外" if it["decouple_d_mm"] is None else f"{it['decouple_d_mm']:.3f} mm"
        print(f"  f0={it['freq_ghz']:>5.2f} GHz | 解耦位 d={d} | 优选形态={it['primary_form']}")
        print(f"      {it['rationale']}")
        for c in it["candidates"]:
            if not c.get("feasible"):
                print(f"      [{c['form']:^5}] 不可行: {c.get('reason')}")
                continue
            print(f"      [{c['form']:^5}] Z0={c['z_stub_ohm']:.1f}Ω W={c['w_stub_mm']:.3f}mm "
                  f"L={c['length_mm']:.3f}mm (θ@2f0={c['theta_deg']:.1f}°) | "
                  f"理想短路参考 L={c['ideal_short_length_mm']:.3f}mm (θ@f0={c['theta_at_f0_deg']:.1f}°)")
            print(f"             B@2f0 实现={c['b_realized_s']} / 目标={c['b_target_s']} "
                  f"(ΔB={c['b_abs_err_s']}) | B@f0={c['susceptance_at_f0_s']} S")
    print("-" * 100)
    print("  假设 (必须随结果一并披露):")
    for a in layout["assumptions"]:
        print(f"    - {a}")
    print("=" * 100)


if __name__ == "__main__":
    lay = build_stub_layout()
    print_report(lay)
    out = os.path.join(PROJECT_ROOT, "My_Optimizer", "results", "stub_layout_plan.json")
    os.makedirs(os.path.dirname(out), exist_ok=True)
    with open(out, "w", encoding="utf-8") as f:
        json.dump(lay, f, indent=2, ensure_ascii=False)
    print(f"saved -> {out}")
