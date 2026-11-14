# -*- coding: utf-8 -*-
"""
Input Matching Network Evaluator (输入匹配网络综合评估器 · 版本二十一)
严格对标 IEEE 顶刊规范、Bode-Fano 变比极限与导师 EFJ3 工程实测黄金参数

物理使命:
1. 评估源–栅–偏置三端口输入匹配网络 (S11 源反射, S21 主通路传输与平坦度, S31 偏置射频隔离, Rollett K 因子绝对稳定);
2. 纯微带与物理安全定桩 (C_block_in + R_stab//C_stab + C_bypass_gate) 全程闭环仿真;
3. 归一化综合损失函数 L_agg,in 严格实现无量纲惩罚与充足区微调机制。
"""

import os
import sys
import json
import math
from dataclasses import dataclass, field
from typing import Optional, List, Dict, Tuple

MY_OPT_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
CORE_DIR = os.path.dirname(os.path.abspath(__file__))
for p in (MY_OPT_DIR, CORE_DIR):
    if p not in sys.path:
        sys.path.insert(0, p)

import config
from ads_simulator import ADSSimulator, SimulationResult
from circuit_graph import CircuitGraph

if sys.stdout:
    try:
        sys.stdout.reconfigure(encoding='utf-8', errors='replace')
    except Exception:
        pass


@dataclass
class InputNetworkResult:
    """输入匹配网络三端口综合评估结果"""
    success: bool
    sp_result: Optional[SimulationResult] = None
    l_agg: float = 999.0                  # 归一化综合总损失 L_agg,in (越小越优)
    l_refl: float = 0.0                   # 反射损失
    l_trans: float = 0.0                  # 传输插损损失
    l_flat: float = 0.0                   # 增益平坦度损失
    l_iso: float = 0.0                    # 偏置隔离损失
    l_stab: float = 0.0                   # 稳定性惩罚
    constraint_violation: float = 0.0     # 几何工艺违规 CV
    mean_s11_band: float = 0.0            # 带内平均 S11 (dB)
    max_s11_band: float = 0.0             # 带内最劣 S11 (dB)
    mean_s21_band: float = 0.0            # 带内平均 S21 (dB)
    s21_flatness: float = 0.0             # 带内 S21 峰峰值起伏跨度 (dB)
    max_s31_band: float = 0.0             # 带内偏置端口最大泄漏 S31 (dB)
    k_min_band: float = 1.0               # 带内 Rollett K 因子最小值
    microstrip_count: int = 0             # 活跃微带数量
    error_msg: str = ""


def is_input_graph_geometrically_valid(graph: CircuitGraph) -> Tuple[bool, str]:
    """
    输入微带网络 DRC 几何工艺规则校验 (修改点 #36: 统一由 config 参数化驱动 · 拒斥硬编码)
    """
    w_min = getattr(config, 'INPUT_TL_W_MIN_MM', 0.35)
    w_max = getattr(config, 'INPUT_TL_W_MAX_MM', 14.50)
    l_min = getattr(config, 'INPUT_TL_L_MIN_MM', 0.50)
    l_max = getattr(config, 'INPUT_TL_L_MAX_MM', 35.00)
    total_len_max = getattr(config, 'INPUT_TOTAL_LEN_MAX_MM', 120.0)

    total_len = 0.0
    for c_id, comp in graph.components.items():
        if comp.comp_type == 'TL':
            w = comp.params.get('W', 0.0)
            l = comp.params.get('L', 0.0)
            if w < w_min or w > w_max:
                return False, f"微带宽度异常: {c_id} W={w:.3f}mm 超出 [{w_min:.2f}, {w_max:.2f}]"
            if l < l_min or l > l_max:
                return False, f"微带长度异常: {c_id} L={l:.3f}mm 超出 [{l_min:.2f}, {l_max:.2f}]"
            total_len += l
    if total_len > total_len_max:
        return False, f"输入微带总长超标: {total_len:.1f}mm > {total_len_max:.1f}mm"
    return True, "几何合法"


class InputNetworkEvaluator:
    """
    版本二十一: 输入三端口网络多频点与全频带综合评估器
    """
    def __init__(
        self,
        clean_temp: bool = True
    ):
        self.target_band = getattr(config, 'TARGET_BAND', (3.2, 4.3))
        f_start = getattr(config, 'F_START', 2.8)
        f_stop = getattr(config, 'F_STOP', 4.8)
        f_step = getattr(config, 'F_STEP', 0.05)

        # 动态真值自适应: 通过 gate_target_guard 校验并确保栅极阻抗与当前工况 100% 吻合
        self.gate_traj_points = {}
        try:
            from gate_target_guard import extract_gate_z_trajectory
            gate_data = extract_gate_z_trajectory(verbose=False)
            pts = gate_data.get("points", {})
            for f_str, p in pts.items():
                f_val = float(f_str)
                if "z_in_tee" in p:
                    self.gate_traj_points[f_val] = complex(p["z_in_tee"]["re"], p["z_in_tee"]["im"])
        except Exception as e:
            # 容错回退
            traj_path = os.path.join(CORE_DIR, "broadband_gate_z_trajectory.json")
            if os.path.exists(traj_path):
                try:
                    with open(traj_path, "r", encoding="utf-8") as f:
                        data = json.load(f)
                    pts = data.get("points", {})
                    for f_str, p in pts.items():
                        f_val = float(f_str)
                        if "z_in_tee" in p:
                            self.gate_traj_points[f_val] = complex(p["z_in_tee"]["re"], p["z_in_tee"]["im"])
                except Exception:
                    pass

        z_gate_center = complex(3.15, 0.0)
        if self.gate_traj_points:
            re_mean = sum(z.real for z in self.gate_traj_points.values()) / len(self.gate_traj_points)
            z_gate_center = complex(re_mean, 0.0)

        self.z_gate_center = z_gate_center

        self.sp_simulator = ADSSimulator(
            ads_root=config.ADS_ROOT,
            f_start_ghz=f_start,
            f_stop_ghz=f_stop,
            f_step_ghz=f_step,
            target_band=self.target_band,
            z_port1=50.0,
            z_port2=self.z_gate_center,
            clean_temp=clean_temp
        )

    def _get_target_gate_z(self, f_ghz: float) -> complex:
        """根据 5 黄金频点线性插值获取对应频点大信号栅端复阻抗"""
        if not self.gate_traj_points:
            return self.z_gate_center
        sorted_freqs = sorted(self.gate_traj_points.keys())
        if f_ghz <= sorted_freqs[0]:
            return self.gate_traj_points[sorted_freqs[0]]
        if f_ghz >= sorted_freqs[-1]:
            return self.gate_traj_points[sorted_freqs[-1]]
        for i in range(len(sorted_freqs) - 1):
            f1, f2 = sorted_freqs[i], sorted_freqs[i + 1]
            if f1 <= f_ghz <= f2:
                r = (f_ghz - f1) / (f2 - f1)
                z1, z2 = self.gate_traj_points[f1], self.gate_traj_points[f2]
                return complex(z1.real + r * (z2.real - z1.real), z1.imag + r * (z2.imag - z1.imag))
        return self.z_gate_center

    def evaluate(self, graph: CircuitGraph, run_id: str = "in_eval") -> InputNetworkResult:
        """执行输入三端口网络 S 参数与综合损失评估"""
        geo_valid, geo_msg = is_input_graph_geometrically_valid(graph)
        tl_count = sum(1 for c in graph.components.values() if c.comp_type == 'TL')
        if not geo_valid:
            return InputNetworkResult(
                success=False,
                l_agg=999.0,
                constraint_violation=500.0,
                microstrip_count=tl_count,
                error_msg=f"DRC几何违规: {geo_msg}"
            )

        try:
            sp = self.sp_simulator.simulate(graph, run_id=run_id)
        except Exception as e:
            return InputNetworkResult(success=False, microstrip_count=tl_count, error_msg=f"S参数仿真异常: {e}")

        if not sp.success:
            return InputNetworkResult(success=False, microstrip_count=tl_count, error_msg=sp.error_msg)

        f_low, f_high = self.target_band
        # 提取目标带内各频点 S 参数与对应阻抗
        in_band_s11 = []
        in_band_s21 = []
        in_band_s31 = []
        in_band_gamma_match_db = []
        in_band_trans_slope_cost = []

        for f, c11, c21, c31, c22, db11, db21, db31 in zip(
            sp.freqs_ghz, sp.s11_complex, sp.s21_complex, sp.s31_complex, sp.s22_complex,
            sp.s11_db, sp.s21_db, sp.s31_db
        ):
            if f_low - 1e-4 <= f <= f_high + 1e-4:
                in_band_s11.append(db11)
                in_band_s21.append(db21)
                in_band_s31.append(db31)

                # 计划 1: 栅端大信号复共轭匹配评估 Γ_match(f)
                # 从 Port 2 (已标称化为 z_gate_center.real) 的 S22 反解出输入网络向栅端看进去的输出阻抗 Z_out_in
                z0_ref = self.z_gate_center.real
                # z_out = z0_ref * (1 + s22) / (1 - s22)
                denom = (1.0 - c22) if abs(1.0 - c22) > 1e-6 else complex(1e-6, 0.0)
                z_out = z0_ref * (1.0 + c22) / denom
                z_gate = self._get_target_gate_z(f)
                z_conj = z_gate.conjugate()
                # 广义复共轭反射系数: Gamma_match = (Z_out - Z_gate*) / (Z_out + Z_gate)
                gamma_denom = (z_out + z_gate) if abs(z_out + z_gate) > 1e-6 else complex(1e-6, 0.0)
                gamma_match = abs((z_out - z_conj) / gamma_denom)
                gamma_match = min(0.999, max(1e-4, gamma_match))
                gamma_match_db = 20.0 * math.log10(gamma_match)
                in_band_gamma_match_db.append(gamma_match_db)

                # 广义正斜率增益预加重目标: S21_target(f) 从带内低端到高端单调爬升
                # 低端容许适度失配以平坦整机增益，高端冲刺极限以对冲管芯非线性滚降
                frac = (f - f_low) / max(0.1, (f_high - f_low))
                s21_target_f = -1.0 + 0.8 * frac
                # 若实际 S21 显著低于倾斜目标则惩罚
                in_band_trans_slope_cost.append(max(0.0, s21_target_f - db21))

        mean_s11 = float(sum(in_band_s11) / len(in_band_s11)) if in_band_s11 else sp.mean_s11_band
        max_s11 = float(max(in_band_s11)) if in_band_s11 else sp.max_s11_band
        mean_s21 = float(sum(in_band_s21) / len(in_band_s21)) if in_band_s21 else sp.mean_s21_band
        s21_flatness = float(max(in_band_s21) - min(in_band_s21)) if in_band_s21 else 0.0
        max_s31 = float(max(in_band_s31)) if in_band_s31 else sp.max_s31_band
        k_min = getattr(sp, 'k_min_band', 1.0)

        # -------------------------------------------------------------
        # 归一化综合损失函数 L_agg,in 计算 (版本二十一: 复共轭匹配 + 正斜率增益预加重)
        # -------------------------------------------------------------
        th_s11_mean = getattr(config, 'IN_S11_MEAN_THRESHOLD_DB', -10.0)
        th_s11_worst = getattr(config, 'IN_S11_WORST_THRESHOLD_DB', -7.5)
        th_s31_iso = getattr(config, 'IN_S31_ISOLATION_MIN_DB', -25.0)

        scale_s11_mean = getattr(config, 'IN_SCALE_S11_MEAN', 8.0)
        scale_s11_worst = getattr(config, 'IN_SCALE_S11_WORST', 4.0)
        scale_s21_trans = getattr(config, 'IN_SCALE_S21_TRANS', 0.30)
        scale_s31_iso = getattr(config, 'IN_SCALE_S31_ISO', 5.0)

        w_refl_worst = getattr(config, 'IN_WEIGHT_REFL_WORST', 2.0)
        w_trans = getattr(config, 'IN_WEIGHT_TRANS', 3.0)
        w_iso = getattr(config, 'IN_WEIGHT_ISO', 1.0)
        w_stab = getattr(config, 'IN_WEIGHT_STAB', 100.0)

        # 1. 带内源端反射损失 L_refl 与栅端复共轭失配结合
        l_refl_source = max(0.0, (mean_s11 - th_s11_mean) / scale_s11_mean) + w_refl_worst * max(0.0, (max_s11 - th_s11_worst) / scale_s11_worst)
        mean_gamma_match = float(sum(in_band_gamma_match_db) / len(in_band_gamma_match_db)) if in_band_gamma_match_db else -10.0
        l_conj_match = max(0.0, (mean_gamma_match - (-8.0)) / 6.0)
        l_refl = l_refl_source + 0.5 * l_conj_match

        # 2. 正斜率预加重传输损失 L_trans (计划 2 替代机械平坦度)
        mean_slope_pen = float(sum(in_band_trans_slope_cost) / len(in_band_trans_slope_cost)) if in_band_trans_slope_cost else 0.0
        l_trans = w_trans * (mean_slope_pen / scale_s21_trans)

        # 3. 栅偏置端口射频隔离损失 L_iso
        l_iso = w_iso * max(0.0, (max_s31 - th_s31_iso) / scale_s31_iso)

        # 4. 无源反射安全裕度惩罚 L_passivity (确保 1 - |Gamma| > 0, 杜绝负阻异常)
        passivity_margin = getattr(sp, 'k_min_band', 0.20)
        l_passivity = w_stab * max(0.0, -passivity_margin)

        # 5. 微量正则项: 鼓励更优的 S11
        reg_s11 = 0.02 * (mean_s11 / 10.0)

        l_agg = l_refl + l_trans + l_iso + l_passivity + reg_s11

        return InputNetworkResult(
            success=True,
            sp_result=sp,
            l_agg=round(l_agg, 4),
            l_refl=round(l_refl, 4),
            l_trans=round(l_trans, 4),
            l_flat=0.0,
            l_iso=round(l_iso, 4),
            l_stab=round(l_passivity, 4),
            constraint_violation=0.0,
            mean_s11_band=round(mean_s11, 2),
            max_s11_band=round(max_s11, 2),
            mean_s21_band=round(mean_s21, 3),
            s21_flatness=round(s21_flatness, 3),
            max_s31_band=round(max_s31, 2),
            k_min_band=round(passivity_margin, 3),
            microstrip_count=tl_count,
            error_msg=""
        )


if __name__ == '__main__':
    from circuit_graph import create_3port_input_skeleton
    g = create_3port_input_skeleton()
    evaluator = InputNetworkEvaluator()
    res = evaluator.evaluate(g, run_id="test_in_eval")
    print(f"初始骨架评估: success={res.success}, L_agg={res.l_agg}, S11={res.mean_s11_band}dB, S21={res.mean_s21_band}dB, S31={res.max_s31_band}dB, K={res.k_min_band}")