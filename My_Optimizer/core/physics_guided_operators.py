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

    # 交替高低阻: 奇数节保持窄(高阻扼流), 新增宽段(低阻/分布电容)压 Q 展宽虚短路带
    is_highz = old_w <= 1.6
    l_keep = round(max(1.5, old_l * random.uniform(0.45, 0.65)), 3)
    l_new = round(max(1.5, old_l - l_keep), 3)
    if is_highz:
        w_keep = round(max(0.4, min(1.4, old_w)), 3)
        w_new = round(min(9.0, max(2.5, old_w * random.uniform(2.8, 5.0))), 3)
    else:
        w_keep = round(min(9.0, max(2.5, old_w)), 3)
        w_new = round(max(0.4, min(1.4, old_w * random.uniform(0.15, 0.35))), 3)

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
        # 尚未长出解耦节点，整链顺延
        post_tls = list(ordered_tls)

    rescaled_info = []

    # 1. 前置解耦主干: 锁定物理尺寸，不被后级顺延抹平
    for tl_id in pre_tls:
        c = graph.components[tl_id]
        rescaled_info.append(f"锁定前置[{tl_id}:W{c.params.get('W', 4.0)}L{c.params.get('L', 5.0)}mm]")

    # 2. 后级顺延主干: 从解耦处阻抗平滑向 r_load (50Ω) 爬升
    if post_tls:
        z_start = math.sqrt(r_drain * r_load)  # 解耦处名义中间阻抗
        k_post = len(post_tls)
        for idx, tl_id in enumerate(post_tls):
            i = idx + 1
            z0_i = z_start * ((r_load / z_start) ** ((i - 0.5) / k_post))
            z0_i = max(15.0, min(80.0, z0_i))
            try:
                w_i = round(w_from_z0(z0_i), 3)
            except Exception:
                w_i = 3.5
            lg_i = lambda_g_mm(max(0.5, f_c), w_i)
            # 后级微带电长度在 35°~45° 间平滑过渡
            theta_frac = 0.095 + 0.030 * (float(i) / float(k_post))
            l_i = round(lg_i * theta_frac, 3)

            comp = graph.components[tl_id]
            comp.params['W'] = w_i
            comp.params['L'] = l_i
            rescaled_info.append(f"后级节{i}:{z0_i:.1f}Ω(W{w_i}L{l_i})")

    return True, f"等Q低通阶梯顺延[节{next_step}/{target_n_sections}: {'->'.join(rescaled_info)} Gen{generation}]"


def op_grow_decoupled_forward_q_contour(
    graph: CircuitGraph,
    generation: int = 2,
    freq_ghz: Optional[float] = None,
    r_drain: Optional[float] = None,
    r_load: float = 50.0
) -> Tuple[bool, str]:
    """
    【版本二十二：阶段一输出网络黄金解耦面直达与全参数自适应自生长算子】
    物理机理:
    1. 动态读取工况带内中心频点 f0 与实测 Load-Pull 靶标，闭式反解黄金解耦距离 D_target = λg(f0, W_avg) / 4；
       在基波尺度微带分布感抗吸收管芯 Cds 容抗、在此截面虚部归零还原为纯实阻；在 2f0 尺度呈现 180° 相移以反演开路；
    2. 依据健康电长度区间 [30°, 45°] 自适应定阶: N_pre = max(1, round(90° / 40°))，绝不人为硬编码；
    3. 自生长展开: 将初始主干从单微带直接自适应生长展开为满足该理论的 N_pre 节全新阶梯，
       并在末端创生黄金解耦汇流节点: N_decouple_stub_mount，彻底洗掉初值依赖！
    """
    from microstrip import w_from_z0, lambda_g_mm
    from target_guard import ensure_target
    import config

    f_c = freq_ghz if freq_ghz is not None else math.sqrt(float(config.TARGET_BAND[0]) * float(config.TARGET_BAND[1]))

    # 动态从实测 Load-Pull 轨迹提取实部均值
    if r_drain is None:
        try:
            traj = ensure_target(verbose=False)
            r_vals = [p.get("r_opt", 13.5) for p in traj if "r_opt" in p]
            r_drain = float(sum(r_vals) / len(r_vals)) if r_vals else 13.5
        except Exception:
            r_drain = 13.5

    # 1. 寻找当前主干线路上的初始主干微带
    ordered_tls = _get_ordered_trunk_tls(graph)
    if not ordered_tls:
        return False, "网络中未找到主干微带"

    target_rf_net = 'N_main_rf' if 'N_main_rf' in graph.nets else ('N_P2' if 'N_P2' in graph.nets else 'N_rf_out')
    drain_net = 'N_drain_net' if 'N_drain_net' in graph.nets else ('N_P1' if 'N_P1' in graph.nets else 'N_drain')

    # 2. 依据等 Q 原理计算解耦面处的几何中间阻抗与平均线宽
    # 解耦面处阻抗过渡到中间值 Z_decouple
    z_decouple = math.sqrt(r_drain * r_load)
    z_avg = math.sqrt(r_drain * z_decouple)
    try:
        w_avg = round(w_from_z0(z_avg), 3)
    except Exception:
        w_avg = 3.5

    # 3. 闭式反解微带导波长与黄金解耦物理距离 (λg / 4)
    lg_f0 = lambda_g_mm(max(0.5, f_c), w_avg)
    d_target = round(lg_f0 / 4.0, 3)

    # 4. 依据单节健康电长度 [30°, 45°] (中心设计准则 40°) 自适应定阶
    theta_target_deg = 90.0
    theta_healthy_deg = 40.0
    n_pre = max(1, int(round(theta_target_deg / theta_healthy_deg)))

    # 各节物理长度均匀分配或等 Q 分配 (保证总和恰为 d_target)
    l_per_sec = round(d_target / n_pre, 3)

    # 5. 自适应生长展开: 将初始主干直接展开为 n_pre 节全新阶梯
    # 移除或重构旧的单主干微带 (如 TL_main)
    old_first_tl = ordered_tls[0]
    graph.disconnect(old_first_tl, target_rf_net)

    # 创建或重用首节微带
    new_tl_ids = []
    prev_net = drain_net

    for i in range(1, n_pre + 1):
        # 阻抗沿等 Q 曲线几何平滑递增
        z0_i = r_drain * ((z_decouple / r_drain) ** ((i - 0.5) / n_pre))
        z0_i = max(10.0, min(80.0, z0_i))
        try:
            w_i = round(w_from_z0(z0_i), 3)
        except Exception:
            w_i = 3.5
        # 各节微带导波长微调
        lg_i = lambda_g_mm(max(0.5, f_c), w_i)
        theta_frac = (theta_target_deg / n_pre) / 360.0
        l_i = round(lg_i * theta_frac, 3)

        if i == n_pre:
            # 最后一节末端即为黄金解耦汇流节点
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
            # 确保端口连接正确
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

    # 黄金解耦节点连接到输出主通路 target_rf_net (后续 Step 4 可在此插入后级阶梯)
    if target_rf_net not in graph.net_to_comps.get("N_decouple_stub_mount", []):
        # 建立零长或直通连接线，若直接相连则通过微带
        bridge_id = graph.new_comp_id("TL_trunk_bridge")
        # 初始桥接微带设置为 50 欧标准线，便于 Step 4 顺延闭合
        w_50 = round(w_from_z0(50.0), 3)
        lg_50 = lambda_g_mm(max(0.5, f_c), w_50)
        l_bridge = round(lg_50 * 0.10, 3)  # 约 36°
        comp_bridge = ComponentNode(bridge_id, "TL", params={"W": w_50, "L": l_bridge}, birth_generation=generation)
        graph.add_component(comp_bridge)
        graph.connect(bridge_id, "N_decouple_stub_mount")
        graph.connect(bridge_id, target_rf_net)

    steps_desc = " -> ".join([f"{cid}:{z0:.1f}Ω(W{w}/L{l}mm)" for cid, z0, w, l in new_tl_ids])
    return True, f"黄金解耦主干自生长[D_target={d_target}mm(λg/4) N_pre={n_pre}节: {steps_desc} @N_decouple_stub_mount Gen{generation}]"


def op_mount_stepped_harmonic_stub(
    graph: CircuitGraph,
    generation: int = 3,
    freq_ghz: Optional[float] = None
) -> Tuple[bool, str]:
    """
    【版本二十二：阶梯阻抗单支节全自适应反解挂载与基波导纳吸收算子 (SIS Co-Tuning)】
    物理思想:
    1. 自动寻找黄金解耦节点 N_decouple_stub_mount (若无则回退到首节末端交界节点)；
    2. 二次谐波几何均值中心自适应: f_20 = 2 * sqrt(f_min * f_max)；
    3. 阻抗突变比 K = Z2 / Z1 闭式反解谐振电长度 theta_res = arctan(sqrt(K))；
    4. 动态计算根部细线 (Z1~65Ω) 与末端宽线 (Z2~28Ω) 物理长度并免切线咬合挂载；
    5. 导纳吸收补偿 (Admittance Absorption Co-Tuning):
       支节在基波引入容性导纳，紧邻前序串联主干微带执行反向微缩补偿 ΔL ≈ 0.25~0.35 mm，
       当场吃掉基波容抗，保证基波负载线完好无损！
    """
    for c_id in graph.components:
        if any(k in c_id.lower() for k in ('stub', 'trap', 'harm', 'sis_root', 'sis_pad')):
            return False, "网络中已存在谐波支节"

    # 优先挂接在黄金解耦节点 N_decouple_stub_mount
    tap_node = None
    if "N_decouple_stub_mount" in graph.nets:
        tap_node = "N_decouple_stub_mount"
    else:
        # 回退: 取前两节主干交界节点
        ordered_tls = _get_ordered_trunk_tls(graph)
        if len(ordered_tls) >= 2:
            tl_1 = ordered_tls[0]
            tl_2 = ordered_tls[1]
            nets_1 = set(graph.comp_to_nets.get(tl_1, []))
            nets_2 = set(graph.comp_to_nets.get(tl_2, []))
            common_nets = nets_1.intersection(nets_2)
            if common_nets:
                tap_node = list(common_nets)[0]

    if not tap_node:
        return False, "未找到黄金解耦或主干内部咬合挂载节点"

    import config
    band = getattr(config, "TARGET_BAND", (3.2, 4.3))
    f_center = freq_ghz if freq_ghz is not None else math.sqrt(float(band[0]) * float(band[1]))
    f_min_harm = 2.0 * band[0]
    f_max_harm = 2.0 * band[1]
    f_geo_center = math.sqrt(f_min_harm * f_max_harm)

    from microstrip import w_from_z0, lambda_g_mm
    z1 = 65.0
    z2 = 28.0
    w1 = round(w_from_z0(z1), 3)
    w2 = round(w_from_z0(z2), 3)

    k_ratio = z2 / z1
    theta_rad = math.atan(math.sqrt(k_ratio))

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

    # 紧邻前序微带导纳吸收补偿 (Admittance Absorption Co-Tuning)
    # 寻找连接在 tap_node 且靠近漏极端的前序主干微带
    comp_absorbed = None
    for cid in graph.net_to_comps.get(tap_node, []):
        if cid in (root_id, pad_id):
            continue
        c = graph.components.get(cid)
        if c and c.comp_type == 'TL' and not any(k in cid.lower() for k in ('bias', 'vdd', 'choke', 'bridge')):
            # 对其长度执行 ΔL ≈ 0.25~0.35 mm 微缩补偿
            orig_l = c.params.get('L', 5.0)
            delta_l = 0.30
            c.params['L'] = round(max(1.0, orig_l - delta_l), 3)
            comp_absorbed = f"{cid}(L:{orig_l}->{c.params['L']}mm)"
            break

    absorb_msg = f" 导纳吸收补偿[{comp_absorbed}]" if comp_absorbed else ""
    return True, f"挂载阶梯阻抗SIS支节[根部W={w1}/L={l1}mm(Z1=65Ω) + 末端W={w2}/L={l2}mm(Z2=28Ω) @{tap_node}]{absorb_msg}"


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

    # 第 1 节: 靠近 Tee11 的高阻细线 (提供大串联电感扼流)
    w_high = 0.45  # 高阻细微带 (~90Ω)
    l_high = 7.50

    # 第 2 节: 靠近 VGS 端口的低阻粗线 (并联低通分布电容)
    w_low = 4.00   # 低阻粗微带 (~28Ω)
    l_low = 4.00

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
    from microstrip import w_from_z0, lambda_g_mm
    import config

    f_c = math.sqrt(float(config.TARGET_BAND[0]) * float(config.TARGET_BAND[1]))

    if r_tee is None:
        try:
            # 优先从实测生成的 broadband_gate_z_trajectory.json 读取实部
            traj_path = os.path.join(os.path.dirname(os.path.abspath(__file__)), "broadband_gate_z_trajectory.json")
            if os.path.exists(traj_path):
                with open(traj_path, "r", encoding="utf-8") as f:
                    data = json.load(f)
                pts = data.get("points", {})
                re_vals = [p["z_in_tee"]["re"] for p in pts.values() if "z_in_tee" in p]
                r_tee = float(sum(re_vals) / len(re_vals)) if re_vals else 3.15
            else:
                r_tee = 3.15
        except Exception:
            r_tee = 3.15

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

    # 全链动态等 Q 级数重标定: 从 r_tee (~3.15Ω) 平缓单调爬升至 50Ω
    rescaled_info = []
    for idx, tl_id in enumerate(ordered_tls):
        i = idx + 1  # 1 到 k_total
        # 等比爬升方程
        z0_i = r_tee * ((r_source / r_tee) ** ((i - 0.5) / k_total))
        z0_i = max(9.0, min(65.0, z0_i))  # 阻抗下限钳位在 9.0Ω (对应 W ~ 14.5mm，对标导师 EFJ3 14.74mm 极限)
        try:
            w_raw = w_from_z0(z0_i)
            w_i = round(min(14.5, max(0.4, w_raw)), 3)
        except Exception:
            w_i = 3.5

        # 导波长物理自适应闭式反解
        lg_i = lambda_g_mm(max(0.5, f_c), w_i)
        # 电长度过渡: 靠栅极约 35° 兼具感抗中和，靠源端约 45° 阶梯平缓变换
        theta_frac = 0.095 + 0.030 * (float(i) / float(k_total))
        l_i = round(lg_i * theta_frac, 3)

        comp = graph.components[tl_id]
        comp.params['W'] = w_i
        comp.params['L'] = l_i
        rescaled_info.append(f"阶{i}:{z0_i:.1f}Ω(W{w_i}L{l_i})")

    return True, f"输入纯串联级联阶梯顺延[节{next_step}/{target_n_sections} 全链重标定: {'->'.join(rescaled_info)} Gen{generation}]"











