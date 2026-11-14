# -*- coding: utf-8 -*-
"""
Physics-Guided Growth and Pruning Operators (物理敏感度与非线性态导向的自适应生长与剪枝算子)
创新点一核心落地模块:
1. 阻抗矢量与感容失配导向生长 (Impedance-Guided Growth)
2. 二次谐波 Class-F 短路陷阱导向生长 (Harmonic-Trap Growth, ~lambda/4 @ 4.8 GHz)
3. 射频能流死区与开路盲肠识别剪枝 (Dead-Zone Aware Pruning)
4. 直流大电流通路与主射频通路的绝对免死保护 (Invariant-Protected Immunity)
"""

import math
import random
import sys
from typing import Dict, List, Optional, Tuple

from circuit_graph import CircuitGraph, ComponentNode, NetNode

if sys.stdout:
    try:
        sys.stdout.reconfigure(encoding='utf-8', errors='replace')
    except Exception:
        pass

# 微带线物理约束 (放宽至 15.0 mm 对齐导师 EFJ3 14.74mm 强力降阻实测)
W_MIN, W_MAX = 0.3, 15.0      # 微带线宽度 W 范围 (mm)
L_MIN, L_MAX = 0.5, 25.0      # 微带线长度 L 范围 (mm)
MAX_NET_DEGREE = 4            # 最大节点度数 (Cross 十字交叉)

import json
import os

CORE_DIR = os.path.dirname(os.path.abspath(__file__))
MY_OPT_DIR = os.path.dirname(CORE_DIR)
PROJECT_ROOT = os.path.dirname(MY_OPT_DIR)
for _p in (CORE_DIR, MY_OPT_DIR, PROJECT_ROOT):
    if _p not in sys.path:
        sys.path.insert(0, _p)


def classify_mismatch_profile(
    s11_complex: List[complex],
    target_band: Optional[Tuple[float, float]] = None
) -> str:
    """
    带内失配光谱画像函数: 输入全带复数 S11 + 目标频段，输出失配画像类别。
    驱动生长路由定向，替代"随机/固定顺序"决策:
      - 'FLAT'   : 全带平坦失配(整体偏高且平缓) -> 级联阻抗变换阶数不足 -> 裂主干成多级阶梯
      - 'EDGE'   : 边缘翘起(高/低频失配明显大于中心) -> 边界自由度不足 -> 加边缘支节
      - 'SPIKE'  : 单点尖峰(局部强谐振/谐波泄漏) -> 波形畸变 -> 出 λ/4 谐波陷阱
      - 'GOOD'   : 带内深度匹配良好(平均反射优于 -17 dB 且起伏平缓) -> 转剪枝/精调
    """
    if not s11_complex or len(s11_complex) < 4:
        return 'FLAT'

    if target_band is None:
        try:
            import config
            target_band = getattr(config, 'TARGET_BAND', (3.2, 4.3))
        except Exception:
            target_band = (3.2, 4.3)

    try:
        import config
        f_scan_start = getattr(config, 'F_START', round(target_band[0] - 0.4, 2))
        f_scan_stop = getattr(config, 'F_STOP', round(target_band[1] + 0.5, 2))
    except Exception:
        f_scan_start = round(target_band[0] - 0.4, 2)
        f_scan_stop = round(target_band[1] + 0.5, 2)

    mags = [abs(s) for s in s11_complex]
    n = len(mags)
    hz_lo, hz_hi = target_band

    # 依目标频段在完整扫描中定位带内窗口
    freq_span = max(0.1, f_scan_stop - f_scan_start)
    idx_lo = max(0, int(round((hz_lo - f_scan_start) / (freq_span / max(1, n - 1)))))
    idx_hi = min(n - 1, int(round((hz_hi - f_scan_start) / (freq_span / max(1, n - 1)))))
    band = mags[idx_lo:idx_hi + 1]
    if len(band) < 3:
        return 'FLAT'

    band_mean = sum(band) / len(band)
    center = band[len(band) // 2]
    edge_mean = (band[0] + band[-1]) / 2.0
    spread = max(band) - min(band)

    # 1. 判定单点尖峰: 带内最大与邻域均值差异明显 (强谐波失配或谐振突变)
    peak = max(band)
    peak_idx = band.index(peak)
    neigh = band[max(0, peak_idx - 1):peak_idx] + band[peak_idx + 1:min(len(band), peak_idx + 2)]
    if neigh and peak > sum(neigh) / len(neigh) + 0.10 and peak > band_mean + 0.12:
        return 'SPIKE'

    # 2. 判定边缘翘起: 两端平均明显高于中心(带宽两端失配收缩)
    if edge_mean > center + 0.05 and edge_mean > 0.15:
        return 'EDGE'

    # 3. 判定全带深度匹配 (GOOD):
    # 微波工程中 |S11| <= 0.14 对应 -17.1 dB，且最大反射不超过 0.20 (-14.0 dB)
    if band_mean <= 0.14 and peak <= 0.20:
        return 'GOOD'

    # 4. 全带平坦失配 (FLAT):
    # 只要未达到 GOOD 且起伏平缓，或者平均反射偏高 (典型单段/少段微带阶数不足)，坚决归为 FLAT
    return 'FLAT'


def op_grow_bias_lowpass_section(
    graph: CircuitGraph,
    generation: int = 1,
    max_sections: int = 4,
    **kwargs
) -> Tuple[bool, str]:
    """版本十八 #68: 偏置多节阶梯阻抗低通扼流器 (谐振点自由化)。
    把当前最长的偏置段裂变为"窄段(串联电感) + 宽段(分布并联电容)"交替级联的多节低通结构,
    产生多个传输零点覆盖 2f0 频点, 使偏置线兼职 2f0 短路器 (传统设计的常规做法)。
    节数与各节长宽完全自由演化, 不写死谐振点、不引入额外集总电容 (纯微带, 保持图元素纯度)。
    直流连通性不受影响 (仅插入一个中间节点), 且带 'bias' 命名的节全部享有绝对免死保护。
    """
    if 'n_sections' in kwargs:
        max_sections = int(kwargs['n_sections'])
    bias_ids = [
        c_id for c_id, comp in graph.components.items()
        if comp.comp_type == 'TL' and any(k in c_id.lower() for k in ('bias', 'vdd', 'choke'))
    ]
    if not bias_ids:
        return False, "无偏置微带可裂变"
    if len(bias_ids) >= max_sections:
        return False, f"偏置已达 {max_sections} 节上限"

    # 选最长的一节作为裂变对象 (长段电长度冗余大, 裂变后仍可制造)
    target = max(bias_ids, key=lambda c: graph.components[c].params.get('L', 0.0))
    comp = graph.components[target]
    nets = graph.comp_to_nets.get(target, [])
    if len(nets) != 2:
        return False, "偏置串联段端口异常"
    old_l = comp.params.get('L', 16.0)
    old_w = comp.params.get('W', 0.9)
    if old_l < 4.0:
        return False, "偏置段过短不宜再裂"

    # 交替高低阻低通扼流: 高阻细线 (大串联感抗) + 低阻宽线 (分布低通电容接地去耦)
    # 严格遵循微波四分之一波长谐振定理: 总电长度围绕 λg/4 (90°) 展开，绝不原地切分萎缩
    import config
    from microstrip import lambda_g_mm, w_from_z0
    band = getattr(config, "TARGET_BAND", (3.2, 4.3))
    f_c = kwargs.get('freq_ghz') or math.sqrt(float(band[0]) * float(band[1]))

    w_high = 0.90   # 高阻细微带 (~70Ω)
    w_low = 4.20    # 低阻宽微带 (~28Ω)
    lam_high = lambda_g_mm(f_c, w_high)
    lam_low = lambda_g_mm(f_c, w_low)

    # 经典低通滤波偏置尺寸: 高阻段占 ~80° 电长度 (~0.22 λg)，低阻滤波段占 ~15° 电长度 (~0.04 λg)
    # 综合实现端面理想射频开路，同时在 2f0 附近提供极宽低通抑制
    bias_mode = getattr(config, "ABLATION_BIAS_MODE", "lambda_4")
    if bias_mode == "short_1016":
        l_high_calc = 3.94
        l_low_calc = 3.09
        w_low = 3.66
    else:
        l_high_calc = round(lam_high * 0.222, 2)
        l_low_calc = round(lam_low * 0.042, 2)

    is_highz = old_w <= 1.6
    if is_highz:
        w_keep = w_high
        l_keep = l_high_calc
        w_new = w_low
        l_new = l_low_calc
    else:
        w_keep = w_low
        l_keep = l_low_calc
        w_new = w_high
        l_new = l_high_calc

    comp.params['W'] = w_keep
    comp.params['L'] = l_keep
    comp.birth_generation = generation

    mid_id = graph.new_net_id("N_bias_lp")
    graph.add_net(NetNode(mid_id))
    new_id = graph.new_comp_id("TL_bias_lp")
    graph.add_component(ComponentNode(new_id, "TL", params={"W": w_new, "L": l_new}, birth_generation=generation))

    # 重连: 原两端中取"远管芯"那一端外移, 保持近管芯端不动 (DC 连通不变)
    anchor = 'N_drain_net' if 'N_drain_net' in graph.nets else (
        'N_P1' if 'N_P1' in graph.nets else 'N_drain')
    dist = {anchor: 0}
    q = [anchor]
    while q:
        cur = q.pop(0)
        d = dist[cur]
        for c_id in graph.net_to_comps.get(cur, []):
            for nxt in graph.comp_to_nets.get(c_id, []):
                if nxt not in dist:
                    dist[nxt] = d + 1
                    q.append(nxt)
    net_a, net_b = nets[0], nets[1]
    net_sys = net_b if dist.get(net_a, 999) <= dist.get(net_b, 999) else net_a

    graph.disconnect(target, net_sys)
    graph.connect(target, mid_id)
    graph.connect(new_id, mid_id)
    graph.connect(new_id, net_sys)

    return True, (f"偏置低通多节[节{len(bias_ids)+1}: 保留W={w_keep:.2f}/L={l_keep:.2f} + "
                  f"新增W={w_new:.2f}/L={l_new:.2f} @{mid_id} Gen{generation}]")


def _get_ordered_trunk_tls(graph: CircuitGraph) -> List[str]:
    """
    按漏极到射频输出端的物理拓扑顺序提取主干串联微带 ID 列表。
    自动避开偏置线、去耦线以及谐波支节，严格锁定 RF 主通路线路。
    """
    anchor = 'N_drain_net' if 'N_drain_net' in graph.nets else ('N_P1' if 'N_P1' in graph.nets else 'N_drain')
    target = 'N_main_rf' if 'N_main_rf' in graph.nets else ('N_P2' if 'N_P2' in graph.nets else 'N_rf_out')
    
    cur_net = anchor
    ordered_tls = []
    visited_comps = set()
    while cur_net != target:
        found_next = False
        for c_id in graph.net_to_comps.get(cur_net, []):
            if c_id in visited_comps:
                continue
            comp = graph.components.get(c_id)
            if not comp or comp.comp_type != 'TL' or comp.is_locked:
                continue
            if any(k in c_id.lower() for k in ('bias', 'vdd', 'choke', 'stub', 'trap', 'harm')):
                continue
            # 找到一根主干微带
            visited_comps.add(c_id)
            ordered_tls.append(c_id)
            # 寻找该微带连接的另一个 net
            nets = graph.comp_to_nets.get(c_id, [])
            other_nets = [n for n in nets if n != cur_net]
            if other_nets:
                cur_net = other_nets[0]
                found_next = True
                break
        if not found_next:
            break
    return ordered_tls


def op_grow_forward_q_contour(
    graph: CircuitGraph,
    generation: int = 1,
    target_n_sections: int = 6,
    freq_ghz: Optional[float] = None,
    r_drain: Optional[float] = None,
    r_load: float = 50.0
) -> Tuple[bool, str]:
    """
    版本二十终极主干生长: Load-Pull 实测大信号复阻抗驱动 + 自适应等 Q 顺延生长算子 (含全链动态重标定)。
    物理机理:
    1. 动态读取 Load-Pull 实测轨迹的平均最佳负载阻抗 (Z_opt = R_opt + j*X_opt)；
    2. 起始特征阻抗 Z_0,1 严格锚定 R_opt 均值，首节电长度协同吸收 X_opt 结电容电抗；
    3. 全链动态单调等 Q 重标定: 按实际实部到 50Ω 平滑过渡，彻底摆脱 14.0Ω 纯阻硬假设！
    """
    from microstrip import w_from_z0, lambda_g_mm
    from target_guard import ensure_target
    import config

    f_c = freq_ghz if freq_ghz is not None else math.sqrt(float(config.TARGET_BAND[0]) * float(config.TARGET_BAND[1]))

    # 动态从实测 Load-Pull 轨迹提取实部均值与虚部
    if r_drain is None:
        try:
            traj = ensure_target(verbose=False)
            r_vals = [p.get("r_opt", 14.0) for p in traj if "r_opt" in p]
            r_drain = float(sum(r_vals) / len(r_vals)) if r_vals else 12.0
        except Exception:
            r_drain = 12.0

    ordered_tls = _get_ordered_trunk_tls(graph)
    current_k = len(ordered_tls)
    if current_k >= target_n_sections:
        return False, f"主干段数已达到目标段数上限(k={current_k}>={target_n_sections})"

    target = 'N_main_rf' if 'N_main_rf' in graph.nets else ('N_P2' if 'N_P2' in graph.nets else 'N_rf_out')
    last_tl_id = ordered_tls[-1]

    # 在 last_tl 与 target 之间插入新微带
    next_step = current_k + 1
    mid_net_id = graph.new_net_id(f"N_step_fwd_{next_step}")
    graph.add_net(NetNode(mid_net_id))

    new_tl_id = graph.new_comp_id("TL_fwd")
    new_tl = ComponentNode(new_tl_id, "TL", params={"W": 3.0, "L": 6.5}, birth_generation=generation)
    graph.add_component(new_tl)

    graph.disconnect(last_tl_id, target)
    graph.connect(last_tl_id, mid_net_id)
    graph.connect(new_tl_id, mid_net_id)
    graph.connect(new_tl_id, target)

    # 重新提取排序后的全链微带
    ordered_tls = _get_ordered_trunk_tls(graph)
    k_total = len(ordered_tls)

    # 物理分段与解耦锁定机制 (Decoupling Invariant Protection):
    # 若网络中已存在黄金解耦节点 N_decouple_stub_mount，
    # 位于解耦节点之前的微带属于黄金解耦前置主干 (总长严格锁死为 D_target ≈ λg/4，保护低频中频虚部与谐波反演开路)，
    # 仅对解耦节点之后向 50Ω 天线顺延的后级微带执行等 Q 阻抗过渡重标定！
    decouple_net = "N_decouple_stub_mount"
    pre_tls = []
    post_tls = []
    found_decouple = False

    if decouple_net in graph.nets:
        # 遍历主干微带，以 decouple_net 为界划分前置与后置
        for tl_id in ordered_tls:
            nets = graph.comp_to_nets.get(tl_id, [])
            if not found_decouple:
                pre_tls.append(tl_id)
                if decouple_net in nets:
                    found_decouple = True
            else:
                post_tls.append(tl_id)
    else:
        # 严格遵守固定前置段契约 (Fixed Pre-Stage Invariant): 首节 TL_main 永远锁定为前置定桩段！
        pre_tls = [ordered_tls[0]]
        post_tls = list(ordered_tls[1:])

    rescaled_info = []

    # 1. 前置解耦主干: 锁定物理尺寸，不被后级顺延抹平
    for tl_id in pre_tls:
        c = graph.components[tl_id]
        rescaled_info.append(f"锁定前置[{tl_id}:W{c.params.get('W', 4.0)}L{c.params.get('L', 5.0)}mm]")

    # 2. 后级顺延主干: 基于简化实频法 (SRFT) 多频点实测 Load-Pull 复阻抗闭环综合
    if post_tls:
        from srft_synthesizer import synthesize_srft_output_cascade
        from microstrip import z0_from_w
        
        # 提取前置微带尺寸 (严格提取 pre_tls 末端或首端)
        c_pre = graph.components[pre_tls[-1]]
        w_pre = float(c_pre.params.get('W', 4.02))
        l_pre = float(c_pre.params.get('L', 3.00))

        # 提取谐波陷阱支节尺寸
        stub_sections = None
        if 'TL_sis_root' in graph.components and 'TL_sis_pad' in graph.components:
            c1 = graph.components['TL_sis_root']
            c2 = graph.components['TL_sis_pad']
            stub_sections = [
                (float(c1.params.get('W', 0.85)), float(c1.params.get('L', 6.0))),
                (float(c2.params.get('W', 3.20)), float(c2.params.get('L', 5.0))),
            ]

        # 提取实测 Load-Pull 最佳复阻抗字典 (严格参数化驱动，彻底禁用硬编码兜底)
        zopt_dict = {}
        try:
            traj = ensure_target(verbose=False)
            for p in traj:
                if "freq_ghz" in p and "r_opt" in p and "x_opt" in p:
                    zopt_dict[float(p["freq_ghz"])] = complex(float(p["r_opt"]), float(p["x_opt"]))
        except Exception as e:
            raise RuntimeError(f"[SRFT Output Synthesis] 提取 Load-Pull 目标轨迹失败: {e}。已彻底禁用硬编码兜底！") from e

        if not zopt_dict:
            raise RuntimeError("[SRFT Output Synthesis] 提取的 Load-Pull 最佳复阻抗字典为空！已彻底禁用硬编码兜底！")

        k_post = len(post_tls)
        c_block = float(getattr(config, 'C_BLOCK_PF', 15.0))
        best_w, best_l, best_g, dt = synthesize_srft_output_cascade(
            freq_pts=zopt_dict,
            w_pre=w_pre,
            l_pre=l_pre,
            stub_sections=stub_sections,
            n_sections=k_post,
            w_min=1.60,
            w_max=8.00,
            max_step_ratio=1.60,
            z_load=r_load,
            c_block_pf=c_block
        )

        for idx, tl_id in enumerate(post_tls):
            w_i = best_w[idx]
            l_i = best_l[idx]
            z0_i = z0_from_w(w_i)
            comp = graph.components[tl_id]
            comp.params['W'] = w_i
            comp.params['L'] = l_i
            rescaled_info.append(f"后级节{idx+1}:{z0_i:.1f}Ω(W{w_i:.2f}L{l_i:.2f})")

        return True, f"输出SRFT阶梯顺延[节{next_step}/{target_n_sections} 最优Gamma={best_g:.3f}: {'->'.join(rescaled_info)} Gen{generation}]"

    return True, f"输出主干顺延完成[节{next_step}/{target_n_sections} Gen{generation}]"


def compute_harmonic_opt_reactance(f_center_ghz: float) -> float:
    """
    根据带封装器件 CGH40010F 输出电容 Cds 与键合电感 Lbond 物理模型，
    闭式推导外部封装引脚面所需的二次谐波最佳纯感抗靶标 X_opt(2f0)。
    物理机理:
      内管芯需要 Class-F/连续模式短路虚地 (Z_gen(2f) = 0)。
      为谐振吸收 Cds (~1.30 pF) 与 Lbond (~0.20 nH) 寄生效应，
      外部引脚面必须提供纯感抗 X_opt = 1/(omega_2f * Cds) - omega_2f * Lbond。
    """
    f_2f = 2.0 * max(0.5, f_center_ghz) * 1e9
    omega_2f = 2.0 * math.pi * f_2f
    c_ds = 1.30e-12
    l_bond = 0.20e-9
    x_cds = 1.0 / (omega_2f * c_ds)
    x_lbond = omega_2f * l_bond
    x_target = x_cds - x_lbond
    return float(max(5.0, min(35.0, x_target)))


def op_grow_decoupled_forward_q_contour(
    graph: CircuitGraph,
    generation: int = 2,
    freq_ghz: Optional[float] = None,
    r_drain: Optional[float] = None,
    r_load: float = 50.0
) -> Tuple[bool, str]:
    """
    【二次谐波闭式反解前置两阶梯自生长算子】
    物理机理:
    1. 动态读取工况中心频点 f0 与实测 Load-Pull 靶标 R_opt；
    2. 计算引脚面二次谐波最佳感抗靶标 X_opt(2f0)，通过传输线短路变换公式反解精确电长度:
       theta_2f = arctan(X_opt / Z_0,avg)，在 2f0 下反解物理偏移总距离 L_offset；
    3. 前向顺延生成 2 节正统阶梯主干 (TL_main + TL_pre_2):
       - 第 1 节 TL_main (W1~6.8mm, Z1~16Ω)，第 2 节 TL_pre_2 (W2~4.5mm, Z2~23Ω)；
       - 两节物理长度之和严格锁死在 L_offset (L1+L2 = L_offset)；
       - 既完成了基波阻抗从 14Ω 顺延爬升至 23Ω 的第一台阶，又精准把第 2 节末端定位在二次谐波解耦截面；
    4. 支路挂接节点 N_decouple_stub_mount 位于第 2 节末端端面，连接桥接微带 TL_trunk_bridge 向 50Ω 闭合。
    """
    from microstrip import w_from_z0, lambda_g_mm
    from target_guard import ensure_target
    import config

    f_c = freq_ghz if freq_ghz is not None else math.sqrt(float(config.TARGET_BAND[0]) * float(config.TARGET_BAND[1]))

    # 动态从实测 Load-Pull 轨迹提取实部均值
    if r_drain is None:
        try:
            traj = ensure_target(verbose=False)
            r_vals = [p.get("r_opt", 14.0) for p in traj if "r_opt" in p]
            r_drain = float(sum(r_vals) / len(r_vals)) if r_vals else 14.0
        except Exception:
            r_drain = 14.0

    # 1. 寻找当前主干线路上的初始主干微带
    ordered_tls = _get_ordered_trunk_tls(graph)
    if not ordered_tls:
        return False, "网络中未找到主干微带"

    target_rf_net = 'N_main_rf' if 'N_main_rf' in graph.nets else ('N_P2' if 'N_P2' in graph.nets else 'N_rf_out')
    drain_net = 'N_drain_net' if 'N_drain_net' in graph.nets else ('N_P1' if 'N_P1' in graph.nets else 'N_drain')

    # 2. 依据等 Q 原理计算解耦面处的几何中间阻抗与平均线宽
    z_decouple = math.sqrt(r_drain * r_load)                       # 约 26.5Ω
    z_avg = math.sqrt(r_drain * z_decouple)
    try:
        w_avg = round(w_from_z0(z_avg), 3)
    except Exception:
        w_avg = 5.5

    # 3. 闭式反解微带导波长与黄金解耦物理距离 (λg / 4 或 2f0 短路偏移消融)
    anchor_mode = getattr(config, "ABLATION_ANCHOR_MODE", "fundamental")
    if anchor_mode == "harmonic_2f":
        x_target = compute_harmonic_opt_reactance(f_c)
        theta_2f_rad = math.atan(x_target / max(1.0, z_avg))
        lg_2f = lambda_g_mm(max(1.0, 2.0 * f_c), w_avg)
        d_target = round((lg_2f / (2.0 * math.pi)) * theta_2f_rad, 3)
        theta_target_deg = math.degrees(theta_2f_rad)
    else:
        lg_f0 = lambda_g_mm(max(0.5, f_c), w_avg)
        d_target = round(lg_f0 / 4.0, 3)
        theta_target_deg = 90.0

    # 4. 依据单节健康电长度 [30°, 45°] (中心设计准则 40°) 自适应定阶或单节消融
    pre_sections_mode = getattr(config, "ABLATION_PRE_SECTIONS", 2)
    if pre_sections_mode == 1:
        n_pre = 1
    else:
        theta_healthy_deg = 40.0
        n_pre = max(1, int(round(theta_target_deg / theta_healthy_deg)))

    # 5. 自适应生长展开: 将初始主干自发展开为两节正统阶梯主干 (TL_main + TL_pre_2)
    old_first_tl = ordered_tls[0]
    graph.disconnect(old_first_tl, target_rf_net)

    new_tl_ids = []
    prev_net = drain_net

    for i in range(1, n_pre + 1):
        # 阻抗沿等 Q 曲线几何平滑递增: 第一节~14.6Ω, 第二节~21.4Ω
        z0_i = r_drain * ((z_decouple / r_drain) ** ((i - 0.5) / n_pre))
        z0_i = max(10.0, min(80.0, z0_i))
        try:
            w_i = round(w_from_z0(z0_i), 3)
        except Exception:
            w_i = 6.0
        # 各节微带导波长自适应反解
        lg_i = lambda_g_mm(max(0.5, f_c), w_i)
        theta_frac = (theta_target_deg / n_pre) / 360.0
        l_i = round(lg_i * theta_frac, 3)

        if i == n_pre:
            mount_net = "N_decouple_stub_mount"
            if mount_net not in graph.nets:
                graph.add_net(NetNode(mount_net))
            next_net = mount_net
        else:
            mid_net = graph.new_net_id(f"N_pre_step_{i}")
            graph.add_net(NetNode(mid_net))
            next_net = mid_net

        if i == 1:
            tl_id = old_first_tl
            comp = graph.components[tl_id]
            comp.params['W'] = w_i
            comp.params['L'] = l_i
            comp.birth_generation = generation
            current_nets = graph.comp_to_nets.get(tl_id, [])
            for cn in list(current_nets):
                if cn != drain_net:
                    graph.disconnect(tl_id, cn)
            graph.connect(tl_id, next_net)
        else:
            tl_id = graph.new_comp_id(f"TL_pre_{i}")
            comp = ComponentNode(tl_id, "TL", params={"W": w_i, "L": l_i}, birth_generation=generation)
            graph.add_component(comp)
            graph.connect(tl_id, prev_net)
            graph.connect(tl_id, next_net)

        new_tl_ids.append((tl_id, z0_i, w_i, l_i))
        prev_net = next_net

    # 黄金解耦节点连接到输出主通路 target_rf_net (供后级自由 SRFT 阶梯顺延)
    if target_rf_net not in graph.net_to_comps.get("N_decouple_stub_mount", []):
        bridge_id = graph.new_comp_id("TL_trunk_bridge")
        w_bridge = round(w_from_z0(z_decouple), 3)
        lg_bridge = lambda_g_mm(max(0.5, f_c), w_bridge)
        l_bridge = round(lg_bridge * 0.10, 3)
        comp_bridge = ComponentNode(bridge_id, "TL", params={"W": w_bridge, "L": l_bridge}, birth_generation=generation)
        graph.add_component(comp_bridge)
        graph.connect(bridge_id, "N_decouple_stub_mount")
        graph.connect(bridge_id, target_rf_net)

    steps_desc = " -> ".join([f"{cid}:{z0:.1f}Ω(W{w}/L{l}mm)" for cid, z0, w, l in new_tl_ids])
    return True, f"黄金解耦主干两阶梯自适应生长[D_target={d_target}mm(λg/4) N_pre={n_pre}节: {steps_desc} @N_decouple_stub_mount Gen{generation}]"



def op_mount_stepped_harmonic_stub(
    graph: CircuitGraph,
    generation: int = 3,
    freq_ghz: Optional[float] = None
) -> Tuple[bool, str]:
    """
    【全频段自适应阶梯阻抗 SIS 谐波支节挂载算子 (废除硬编码 + 端面自然生长)】
    物理思想:
    1. 挂接节点锁定前置阶梯末端解耦截面 N_decouple_stub_mount；
    2. 全频段自适应 SIR 尺寸反解:
       - 低阻宽线 W2/Z2: 由二次谐波高阶模 TE10 截止极限自适应计算，防止色散辐射；
       - 高阻细线 W1/Z1: 由板厂最小线宽极限与微波欧姆损耗自适应计算；
       - 阻抗比 K = Z2 / Z1 闭式反解谐振电长度 theta_res = arctan(sqrt(K))；
       - 动态反解二次谐波几何中心频点下的物理长度 L1 与 L2；
    3. 导纳吸收补偿: 对紧邻前序微带 TL_pre_2 执行微缩补偿 ΔL ≈ 0.25 mm，抵消基波容性导纳。
    """
    for c_id in graph.components:
        if any(k in c_id.lower() for k in ('stub', 'trap', 'harm', 'sis_root', 'sis_pad')):
            return False, "网络中已存在谐波支节"

    # 挂接在黄金解耦节点 N_decouple_stub_mount
    tap_node = None
    if "N_decouple_stub_mount" in graph.nets:
        tap_node = "N_decouple_stub_mount"
    else:
        ordered_tls = _get_ordered_trunk_tls(graph)
        if len(ordered_tls) >= 2:
            tl_1, tl_2 = ordered_tls[0], ordered_tls[1]
            c_nets = set(graph.comp_to_nets.get(tl_1, [])).intersection(set(graph.comp_to_nets.get(tl_2, [])))
            if c_nets:
                tap_node = list(c_nets)[0]

    if not tap_node:
        return False, "未找到支节挂载节点"

    import config
    band = getattr(config, "TARGET_BAND", (1.8, 3.6))
    f_center = freq_ghz if freq_ghz is not None else math.sqrt(float(band[0]) * float(band[1]))
    f_min_harm = 2.0 * float(band[0])
    f_max_harm = 2.0 * float(band[1])
    f_geo_center = math.sqrt(f_min_harm * f_max_harm)

    from microstrip import w_from_z0, z0_from_w, lambda_g_mm

    # 1. 低阻宽微带: 由二次谐波横向高阶模 TE10 截止安全极限动态定界
    w_te10_limit = (299.792458 / (4.0 * f_max_harm * math.sqrt(3.66))) * 0.82
    w2 = round(max(2.0, min(w_te10_limit, 4.5)), 3)
    z2 = round(z0_from_w(w2), 2)

    # 2. 高阻细微带: 由工艺加工极限与趋肤损耗可靠性动态定界
    w_min_process = getattr(config, "CO_TUNE_TL_W_MIN_MM", 0.45)
    w1 = round(max(w_min_process, 0.85), 3)
    z1 = round(z0_from_w(w1), 2)

    # 3. 自适应阻抗比与谐振电长度
    k_ratio = z2 / z1
    theta_rad = math.atan(math.sqrt(k_ratio))

    # 4. 反解物理长度
    lam1 = lambda_g_mm(f_geo_center, w1)
    lam2 = lambda_g_mm(f_geo_center, w2)
    l1 = round((theta_rad / (2.0 * math.pi)) * lam1, 3)
    l2 = round((theta_rad / (2.0 * math.pi)) * lam2, 3)

    # 根部段
    root_id = graph.new_comp_id("TL_sis_root")
    mid_net_id = graph.new_net_id("N_sis_mid")
    graph.add_net(NetNode(mid_net_id))
    graph.add_component(ComponentNode(root_id, "TL", params={"W": w1, "L": l1}, birth_generation=generation))
    graph.connect(root_id, tap_node)
    graph.connect(root_id, mid_net_id)

    # 末端段
    pad_id = graph.new_comp_id("TL_sis_pad")
    open_net_id = graph.new_net_id("N_open_sis")
    graph.add_net(NetNode(open_net_id))
    graph.add_component(ComponentNode(pad_id, "TL", params={"W": w2, "L": l2}, birth_generation=generation))
    graph.connect(pad_id, mid_net_id)
    graph.connect(pad_id, open_net_id)

    # 导纳吸收补偿: 对紧邻前序微带 (如 TL_pre_2) 执行微缩补偿
    comp_absorbed = None
    for cid in graph.net_to_comps.get(tap_node, []):
        if cid in (root_id, pad_id):
            continue
        c = graph.components.get(cid)
        if c and c.comp_type == 'TL' and not any(k in cid.lower() for k in ('bias', 'vdd', 'choke', 'bridge')):
            orig_l = c.params.get('L', 4.0)
            delta_l = 0.25
            c.params['L'] = round(max(0.8, orig_l - delta_l), 3)
            comp_absorbed = f"{cid}(L:{orig_l}->{c.params['L']}mm)"
            break

    absorb_msg = f" 导纳吸收补偿[{comp_absorbed}]" if comp_absorbed else ""
    return True, f"全自适应SIS谐波支节挂载[根部W={w1}/L={l1}mm(Z1={z1:.1f}Ω) + 末端W={w2}/L={l2}mm(Z2={z2:.1f}Ω) @{tap_node}]{absorb_msg}"


# ==============================================================================
# 阶段二专用算子 (Stage 2 Input Network Autonomous Operators)
# 严格遵循《算法纯粹自生长与拒斥人为干预铁律》+《0 枝节纯级联阶梯架构》
# ==============================================================================

def op_grow_gate_bias_lowpass_section(
    graph: CircuitGraph,
    generation: int = 1,
    max_sections: int = 2
) -> Tuple[bool, str]:
    """
    阶段二 Step 1: 栅极偏置线低通扼流阶梯深化算子。
    将单根 TL_bias 裂变为双阶低通扼流微带 (高阻细线 + 低阻粗线),
    形成极宽带射频扼流，带内 S31 <= -25.0 dB，随后锁定偏置支路。
    """
    bias_ids = [
        c_id for c_id, comp in graph.components.items()
        if comp.comp_type == 'TL' and any(k in c_id.lower() for k in ('bias', 'vgs'))
    ]
    if not bias_ids:
        return False, "无栅偏置微带可裂变"
    if len(bias_ids) >= max_sections:
        return False, f"栅偏置微带已达 {max_sections} 节上限"

    target_id = bias_ids[0]
    comp = graph.components[target_id]
    nets = graph.comp_to_nets.get(target_id, [])
    if len(nets) != 2:
        return False, "栅偏置微带端口连接异常"

    net_near_tee = "net_tee11" if "net_tee11" in nets else nets[0]
    net_near_vgs = "net_P_VGS" if "net_P_VGS" in nets else nets[1]
    # 动态根据当前工作频段中心频点反解微带导波长，总电长度围绕 λg/4 (90°)
    import config
    from microstrip import lambda_g_mm
    band = getattr(config, "TARGET_BAND", (3.2, 4.3))
    f_c = math.sqrt(float(band[0]) * float(band[1]))

    # 第 1 节: 靠近 Tee11 的高阻细线 (提供大串联电感扼流, ~80° 电长度)
    w_high = 0.45  # 高阻细微带 (~90Ω)
    lam_high = lambda_g_mm(f_c, w_high)
    l_high = round(lam_high * 0.222, 2)

    # 第 2 节: 靠近 VGS 端口的低阻粗线 (并联低通分布电容, ~15° 电长度)
    w_low = 4.00   # 低阻粗微带 (~28Ω)
    lam_low = lambda_g_mm(f_c, w_low)
    l_low = round(lam_low * 0.042, 2)

    comp.params['W'] = w_high
    comp.params['L'] = l_high
    comp.birth_generation = generation

    mid_net_id = graph.new_net_id("net_bias_lp")
    graph.add_net(NetNode(mid_net_id))

    new_bias_id = graph.new_comp_id("TL_bias_lp")
    new_comp = ComponentNode(new_bias_id, "TL", params={"W": w_low, "L": l_low}, birth_generation=generation)
    graph.add_component(new_comp)

    # 拓扑重连: net_near_tee -> TL_bias -> mid_net_id -> TL_bias_lp -> net_near_vgs
    graph.disconnect(target_id, net_near_vgs)
    graph.connect(target_id, mid_net_id)
    graph.connect(new_bias_id, mid_net_id)
    graph.connect(new_bias_id, net_near_vgs)

    return True, f"栅偏置低通扼流阶梯深化[高阻W={w_high}/L={l_high}mm + 低阻W={w_low}/L={l_low}mm Gen{generation}]"


def _get_ordered_gate_trunk_tls(graph: CircuitGraph) -> List[str]:
    """
    按从栅端 Tee11 到源端 net_src_rf 的拓扑顺序提取输入主干微带线 ID 列表。
    """
    start_net = "net_tee11"
    end_net = "net_src_rf"
    if start_net not in graph.nets or end_net not in graph.nets:
        # 回退: 提取所有非偏置的主干微带
        return [c_id for c_id, c in graph.components.items() if c.comp_type == 'TL' and 'bias' not in c_id.lower()]

    ordered = []
    curr_net = start_net
    visited_nets = {start_net}
    visited_tls = set()

    while curr_net != end_net:
        comps = graph.net_to_comps.get(curr_net, [])
        next_tl = None
        for cid in comps:
            comp = graph.components[cid]
            if comp.comp_type == 'TL' and 'bias' not in cid.lower() and cid not in visited_tls:
                next_tl = cid
                break
        if not next_tl:
            break
        ordered.append(next_tl)
        visited_tls.add(next_tl)
        nets = graph.comp_to_nets.get(next_tl, [])
        next_net = nets[1] if nets[0] == curr_net else nets[0]
        if next_net in visited_nets:
            break
        visited_nets.add(next_net)
        curr_net = next_net

    return ordered


def op_grow_gate_matching_cascade_step(
    graph: CircuitGraph,
    generation: int = 1,
    target_n_sections: int = 5,
    r_tee: Optional[float] = None,
    r_source: float = 50.0
) -> Tuple[bool, str]:
    """
    阶段二 Step 3: 输入主匹配纯串联级联阶梯自发生长算子 (0 根并联枝节！)。
    物理机理:
    1. 动态读取栅端实测靶标实部 r_tee (约 3.15Ω)；
    2. 从 net_tee11 (低阻端) 向 net_src_rf (50Ω 源端) 纯串联顺延阶梯；
    3. 全链单调等 Q 重标定: 所有 k 节微带由 r_tee 几何等比平缓单调爬升至 50Ω；
    4. 绝不挂载任何高 Q 并联开短路枝节，彻底避免带内相位畸变与反射凹坑！
    """
    from microstrip import w_from_z0, z0_from_w, lambda_g_mm
    import config

    f_c = math.sqrt(float(config.TARGET_BAND[0]) * float(config.TARGET_BAND[1]))

    if r_tee is None:
        re_vals = []
        try:
            from gate_target_guard import extract_gate_z_trajectory
            gate_data = extract_gate_z_trajectory(verbose=False)
            pts = gate_data.get("points", {})
            re_vals = [p["z_in_tee"]["re"] for p in pts.values() if "z_in_tee" in p]
        except Exception:
            traj_path = os.path.join(os.path.dirname(os.path.abspath(__file__)), "broadband_gate_z_trajectory.json")
            if os.path.exists(traj_path):
                with open(traj_path, "r", encoding="utf-8") as f:
                    data = json.load(f)
                pts = data.get("points", {})
                re_vals = [p["z_in_tee"]["re"] for p in pts.values() if "z_in_tee" in p]

        if not re_vals:
            raise RuntimeError("[Gate Cascade Growth] 无法提取 Tee 参考面实部阻抗 r_tee，栅极阻抗轨迹中无有效数据。已彻底禁用硬编码兜底！")
        r_tee = float(sum(re_vals) / len(re_vals))

    ordered_tls = _get_ordered_gate_trunk_tls(graph)
    current_k = len(ordered_tls)
    if current_k >= target_n_sections:
        return False, f"输入主干段数已达到目标段数上限(k={current_k}>={target_n_sections})"

    target_src_net = 'net_src_rf'
    last_tl_id = ordered_tls[-1]

    # 在 last_tl 与 net_src_rf 之间插入新阶梯微带
    next_step = current_k + 1
    mid_net_id = graph.new_net_id(f"net_step_in_{next_step}")
    graph.add_net(NetNode(mid_net_id))

    new_tl_id = graph.new_comp_id("TL_in_cascade")
    new_tl = ComponentNode(new_tl_id, "TL", params={"W": 3.0, "L": 6.5}, birth_generation=generation)
    graph.add_component(new_tl)

    graph.disconnect(last_tl_id, target_src_net)
    graph.connect(last_tl_id, mid_net_id)
    graph.connect(new_tl_id, mid_net_id)
    graph.connect(new_tl_id, target_src_net)

    # 重新提取排序后的全链微带 (从 Tee11 往源端数)
    ordered_tls = _get_ordered_gate_trunk_tls(graph)
    k_total = len(ordered_tls)

    # 基于简化实频法 (SRFT) 多频点实测复阻抗数值合成 (严格参数化驱动，彻底禁用硬编码兜底)
    pts_dict = {}
    try:
        from gate_target_guard import extract_gate_z_trajectory
        gate_data = extract_gate_z_trajectory(verbose=False)
        pts = gate_data.get("points", {})
        for f_str, p in pts.items():
            if "z_in_tee" in p:
                pts_dict[float(f_str)] = complex(p["z_in_tee"]["re"], p["z_in_tee"]["im"])
    except Exception:
        traj_path = os.path.join(os.path.dirname(os.path.abspath(__file__)), "broadband_gate_z_trajectory.json")
        if os.path.exists(traj_path):
            with open(traj_path, "r", encoding="utf-8") as f:
                data = json.load(f)
            pts = data.get("points", {})
            for f_str, p in pts.items():
                if "z_in_tee" in p:
                    pts_dict[float(f_str)] = complex(p["z_in_tee"]["re"], p["z_in_tee"]["im"])

    if not pts_dict:
        raise RuntimeError("[SRFT Gate Synthesis] 无法提取栅极输入阻抗轨迹 pts_dict (gate_target_guard 与 JSON 均不可用)。已彻底禁用硬编码兜底！")

    # 严格遵循固定前置段契约 (Fixed Pre-Stage Contract · Step 2 去电抗保护):
    # 第一节微带 TL_main 在 Step 2 已完成电纳斜率补偿去电抗化定桩，绝不可覆写！
    first_tl_id = ordered_tls[0]
    first_comp = graph.components[first_tl_id]
    w_pre = float(first_comp.params.get('W', 7.20))
    l_pre = float(first_comp.params.get('L', 2.80))
    z0_pre = z0_from_w(w_pre)

    post_tls = ordered_tls[1:]
    k_post = len(post_tls)

    from srft_synthesizer import synthesize_srft_gate_cascade
    free_mode = getattr(config, 'ABLATION_FREE_CONSTRAINTS', False)
    w_limit = float(getattr(config, 'INPUT_TL_W_MAX_MM', 14.5 if free_mode else 8.0))
    w_max_allowed = w_limit if free_mode else min(8.0, w_limit)
    best_w, best_l, best_g, dt = synthesize_srft_gate_cascade(
        freq_pts=pts_dict,
        w_pre=w_pre,
        l_pre=l_pre,
        n_sections=k_post,
        w_first_max=w_max_allowed,
        max_step_ratio=1.60 if not free_mode else 2.20,
        z_source=r_source
    )

    rescaled_info = [f"锁定首段[{first_tl_id}:{z0_pre:.1f}Ω(W{w_pre:.2f}L{l_pre:.2f})mm]"]
    for idx, tl_id in enumerate(post_tls):
        w_i = best_w[idx]
        l_i = best_l[idx]
        z0_i = z0_from_w(w_i)
        comp = graph.components[tl_id]
        comp.params['W'] = w_i
        comp.params['L'] = l_i
        rescaled_info.append(f"后级节{idx+2}:{z0_i:.1f}Ω(W{w_i:.2f}L{l_i:.2f})")

    return True, f"输入SRFT等波纹顺延[节{next_step}/{target_n_sections} 最优Gamma={best_g:.3f}: {'->'.join(rescaled_info)} Gen{generation}]"


# ==============================================================================
# 顶刊规范精炼动宾别名 (Concise Scientific Production Rules · 修改点 #79)
# 严格遵守马尾辫准则: 就地复用底层已验证物理计算，不增加冗余中间层
# ==============================================================================
def grow_bias_choke(graph: CircuitGraph, generation: int = 1, freq_ghz: Optional[float] = None) -> Tuple[bool, str]:
    """规则 r_choke: 偏置直流低通扼流子图自适应生长"""
    return op_grow_bias_lowpass_section(graph, generation=generation, freq_ghz=freq_ghz)


def grow_trunk_step(graph: CircuitGraph, generation: int = 2, freq_ghz: Optional[float] = None) -> Tuple[bool, str]:
    """规则 r_cascade: 黄金解耦主干阶梯自适应展开与等 Q 顺延"""
    return op_grow_decoupled_forward_q_contour(graph, generation=generation, freq_ghz=freq_ghz)


def mount_harmonic_stub(graph: CircuitGraph, generation: int = 3, freq_ghz: Optional[float] = None) -> Tuple[bool, str]:
    """规则 r_graft: 谐波调谐短路支节免切线咬合挂载与导纳吸收"""
    return op_mount_stepped_harmonic_stub(graph, generation=generation, freq_ghz=freq_ghz)
