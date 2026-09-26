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

# 2.0 ~ 3.6 GHz 超宽带导波长参考 (Rogers 4350B, Er=3.66, H=0.762mm)
# 谐波陷阱长度紧密锚定在 2f0 四分之一导波长谐振黄金区 (6.0 ~ 9.0 mm)，避免过长支节在基频引入过重容抗
F_2F0_CENTER = 2.8 * 2.0          # 中心基频 2.8 GHz 的二次谐波 5.6 GHz
F_2F0_HIGH_EDGE = 3.6 * 2.0       # 带内高频边缘 3.6 GHz 基频的二次谐波 7.2 GHz
F_2F0_LOW_EDGE = 1.8 * 2.0        # 带内低频边缘 1.8 GHz 基频的二次谐波 3.6 GHz
LAMBDA_G0_QUARTER = 15.4          # 基波中心 λ_g0/4
LAMBDA_G2_QUARTER = 7.7           # 中心 2f0 的 λ_g2/4 (2f0=5.6 GHz)
# 版本十六 #50二期 (2026-09-25): 扩展至低频端覆盖 1.8GHz 基频的 2f0=3.6GHz (λ/4≈13.6mm)。
# 旧值 6.0~9.0mm 仅能谐振 5.3~8GHz, 物理上够不到低频二次谐波 -> 低频 Pdc 压不下的死穴。
HARMONIC_L_RANGE = (9.0, 14.5)    # 覆盖 3.6~5.8 GHz 二次谐波 λ/4 谐振区 (mm)

import json
import os

TRAJECTORY_FILE = os.path.join(os.path.dirname(os.path.abspath(__file__)), "broadband_zopt_trajectory.json")
BROADBAND_TRAJECTORY = []
if os.path.exists(TRAJECTORY_FILE):
    try:
        with open(TRAJECTORY_FILE, "r", encoding="utf-8") as f:
            BROADBAND_TRAJECTORY = json.load(f)
    except Exception:
        pass


def get_target_impedance(freq_ghz: float = 2.8) -> Tuple[float, float]:
    """从真实 Load-pull 轨迹中线性插值目标最佳阻抗 (R_opt, X_opt)"""
    if not BROADBAND_TRAJECTORY:
        return 14.0, 8.0  # 2.8 GHz 默认
    pts = sorted(BROADBAND_TRAJECTORY, key=lambda x: x.get("freq_ghz", 2.8))
    if freq_ghz <= pts[0]["freq_ghz"]:
        return pts[0]["r_opt"], pts[0]["x_opt"]
    if freq_ghz >= pts[-1]["freq_ghz"]:
        return pts[-1]["r_opt"], pts[-1]["x_opt"]
    for i in range(len(pts) - 1):
        p1, p2 = pts[i], pts[i+1]
        if p1["freq_ghz"] <= freq_ghz <= p2["freq_ghz"]:
            ratio = (freq_ghz - p1["freq_ghz"]) / (p2["freq_ghz"] - p1["freq_ghz"])
            r = p1["r_opt"] + ratio * (p2["r_opt"] - p1["r_opt"])
            x = p1["x_opt"] + ratio * (p2["x_opt"] - p1["x_opt"])
            return round(r, 2), round(x, 2)
    return 14.0, 8.0


def classify_mismatch_profile(
    s11_complex: List[complex],
    target_band: Tuple[float, float] = (1.8, 3.6)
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

    mags = [abs(s) for s in s11_complex]
    n = len(mags)
    hz_lo, hz_hi = target_band

    # 依目标频段在完整扫描 [1.6,4.2] 中定位带内窗口
    idx_lo = max(0, int(round((hz_lo - 1.6) / ((4.2 - 1.6) / (n - 1)))))
    idx_hi = min(n - 1, int(round((hz_hi - 1.6) / ((4.2 - 1.6) / (n - 1)))))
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


def get_protected_components(graph: CircuitGraph) -> set:
    """
    图拓扑不变量绝对保护识别:
    利用图论算法提取 VDD->Drain 直流偏置主路以及 Drain->RF 主射频通路上的所有元件，
    赋予绝对免死权，禁止被任何剪枝算子删除！
    """
    protected = set()
    
    # 锁定所有非微带元件、锁定元件以及所有偏置扼流线 (TL_bias / VDD 偏置线，禁止剪除直流通道)
    for c_id, comp in graph.components.items():
        if comp.comp_type != 'TL' or comp.is_locked or 'bias' in c_id.lower():
            protected.add(c_id)
            
    # 提取 VDD (N_P3) 到 Drain (N_P1) 的直流通道 (绝对免死保护)
    dc_path = graph.get_dc_path_components()
    if dc_path:
        for c_id in dc_path:
            protected.add(c_id)
            
    return protected



def co_tune_adjacent_microstrips(graph: CircuitGraph, net_id: str):
    """
    伴生局域微调 (Co-Evolutionary Fine-Tuning):
    当新微带长出在 net_id 处时，对挂载在该节点上的已有相邻微带参数进行轻微协同微调 (±5%~10%)，
    消除新生未调阶梯引起的剧烈瞬态失配，破除贪婪早熟抹杀。
    """
    comps = graph.net_to_comps.get(net_id, [])
    for c_id in comps:
        comp = graph.components.get(c_id)
        if comp and comp.comp_type == 'TL' and not comp.is_locked:
            old_w = comp.params.get('W', 1.66)
            old_l = comp.params.get('L', 5.0)
            factor_w = random.uniform(0.95, 1.05)
            factor_l = random.uniform(0.95, 1.05)
            comp.params['W'] = round(max(W_MIN, min(W_MAX, old_w * factor_w)), 3)
            comp.params['L'] = round(max(L_MIN, min(L_MAX, old_l * factor_l)), 3)


def op_physics_guided_growth(
    graph: CircuitGraph,
    generation: int = 1,
    z_in_re: float = 50.0,
    z_in_im: float = 0.0,
    harmonic_trap_needed: bool = False,
    freq_ghz: float = 2.8,
    mismatch_profile: str = 'FLAT'
) -> Tuple[bool, str]:
    """
    物理信号导向的宽带靶向生长算子 (带内失配光谱诊断驱动):
    1. 策略 A (谐波波形反哺): 若 harmonic_trap_needed 为 True (HB 检测到 2f0 电压大)
       或失配画像为 SPIKE (单点尖峰) -> 在靠近漏极节点生成 λ/4 谐波短路陷阱，整容波形平顶
    2. 策略 B (感抗补偿): 若 z_in_im > x_target + 5.0 (呈现过量感抗):
       定向生成并联低阻抗开路电容枝节 (宽线、短线)，拉低感抗
    3. 策略 C (基波阻抗失配诱导): 若 |z_in_re - r_target| > 5.0 (偏离轨迹最佳实部):
       在主干串联插入宽线阶梯变换段，完成大电流低阻匹配变换
    4. 兜底: 标准支路探索生长
    注：新生微带均打上 birth_generation 戳记，享有 2 代幼苗免死保护期。
    节点选择以"离漏极 N_P1 电气距离"加权，非均匀随机。
    """
    r_target, x_target = get_target_impedance(freq_ghz)

    # 寻找度数合规的候选连接节点 (优先选择靠近漏极 N_P1 的主干节点)
    candidate_nets = [
        n_id for n_id, net in graph.nets.items()
        if not net.is_ground and len(graph.net_to_comps.get(n_id, [])) < MAX_NET_DEGREE
    ]
    if not candidate_nets:
        return False, "无可用节点"

    # 电气距离加权节点选择: 始终倾向离漏极 N_P1 最近的主干节点 (确定定向，非均匀随机)
    candidate_nets.sort(key=lambda n: 0 if n == "N_P1" else (1 if "N_d" in n or "N_main" in n else 2))
    target_net_id = candidate_nets[0]

    # 伴生局域微调前置准备
    co_tune_adjacent_microstrips(graph, target_net_id)

    # 提取网络当前特征
    has_harmonic_stub = any(
        ('dstub' in c_id.lower() or 'trap' in c_id.lower() or 'top' in c_id.lower() or 'bot' in c_id.lower())
        for c_id in graph.components
    )

    low_deg_nets = [
        n_id for n_id, net in graph.nets.items()
        if not net.is_ground and len(graph.net_to_comps.get(n_id, [])) <= 2
    ]

    # 提取所有可切分的串联主干微带 (两端节点度数>=2，非开路端)
    series_tl_keys = []
    for c_id, comp in graph.components.items():
        if comp.comp_type == 'TL' and not comp.is_locked and 'dstub' not in c_id.lower() and 'trap' not in c_id.lower():
            nets = graph.comp_to_nets.get(c_id, [])
            if len(nets) == 2:
                deg0 = len(graph.net_to_comps.get(nets[0], []))
                deg1 = len(graph.net_to_comps.get(nets[1], []))
                if deg0 >= 2 and deg1 >= 2 and comp.params.get('L', 0.0) >= 0.8:
                    series_tl_keys.append(c_id)

    # 长段优先裂变: 总是切分"当前最长"的串联段，段长自动均衡 → 生成多级均匀阶梯，
    # 避免固定切离漏极最近段导致反复切碎同一段 (物理依据: 长段电长度冗余更多，阻抗变换余量更大)
    series_tl_keys.sort(key=lambda c_id: graph.components[c_id].params.get('L', 0.0), reverse=True)

    # =========================================================================
    # 【核心路由机制】基于带内失配光谱画像严格分流 (绝不写死串行 if-elif 抢占垄断):
    # 1. FLAT (全带平坦失配): 级联阻抗变换阶数不足 -> 坚决优先裂变主干阶梯！
    # 2. SPIKE (单点谐振尖峰/谐波泄漏): 局部波形畸变 -> 坚决优先出 λ/4 谐波短路陷阱！
    # =========================================================================
    # 【核心路由机制】严格遵循微波物理时序与失配画像分流:
    # 1. 骨架起步期 (len(series_tl_keys) == 1): 主干仅有1根线, 无内部行波反射节点
    #    -> 必须先裂变一次 (分支 A), 涌现出内部节点 N_step_main。
    # 2. 谐波整形期 (len(series_tl_keys) >= 2 且 needs_harmonic):
    #    -> 绝不被基础失配画像抢占! 优先在内部节点 N_step_main 挂载 2f0 谐波短路陷阱 (分支 B)!
    # 3. 宽带展宽与匹配期 (已有谐波支节, 或全带平坦失配 FLAT/EDGE):
    #    -> 继续裂变主干阶梯 (分支 A), 加宽低阻微带 (可达 15mm), 压制基波失配。
    # =========================================================================
    needs_default_stub = (not has_harmonic_stub) and _can_split_series_segment(graph)
    needs_harmonic = harmonic_trap_needed or (mismatch_profile == 'SPIKE') or needs_default_stub
    prefer_harmonic_first = needs_harmonic and (len(series_tl_keys) >= 2) and (not has_harmonic_stub or harmonic_trap_needed)

    # 优先分支 B: 谐波支节与边缘滤波支节生成 (挂载在内部射频行波节点上)
    if prefer_harmonic_first and low_deg_nets:
        main_nets = graph.get_rf_main_path_nets() if hasattr(graph, 'get_rf_main_path_nets') else set()
        def _net_rank(n):
            if n in main_nets and ("N_step" in n or "step" in n):
                return 0
            elif "N_step_main" in n:
                return 0
            elif n in main_nets or "N_main" in n or n in ("N_drain_net", "N_P1"):
                return 1
            elif "N_step" in n:
                return 2
            elif "N_step_bias" in n:
                return 3
            else:
                return 4
        low_deg_nets.sort(key=_net_rank)
        target_net = low_deg_nets[0]

        use_single = (mismatch_profile == 'SPIKE')
        if use_single:
            single_w = round(random.uniform(1.2, 2.8), 3)
            single_l = round(random.uniform(HARMONIC_L_RANGE[0], HARMONIC_L_RANGE[1]), 3)
            trap_id = graph.new_comp_id("TL_trap")
            trap_tl = ComponentNode(trap_id, "TL", params={"W": single_w, "L": single_l}, birth_generation=generation)
            graph.add_component(trap_tl)
            open_net_id = graph.new_net_id("N_trap_open")
            graph.add_net(NetNode(open_net_id))
            graph.connect(trap_id, target_net)
            graph.connect(trap_id, open_net_id)
            return True, f"物理生长[单支节2f0谐波陷阱 W={single_w:.2f}mm L={single_l:.2f}mm @{target_net} Gen={generation}]"
        else:
            stub_w = round(random.uniform(0.9, 2.0), 3)
            stub_l = round(random.uniform(HARMONIC_L_RANGE[0], HARMONIC_L_RANGE[1]), 3)
            top_tl_id = graph.new_comp_id("TL_dstub_top")
            top_tl = ComponentNode(top_tl_id, "TL", params={"W": stub_w, "L": stub_l}, birth_generation=generation)
            graph.add_component(top_tl)
            top_open_id = graph.new_net_id("N_open_top")
            graph.add_net(NetNode(top_open_id))
            graph.connect(top_tl_id, target_net)
            graph.connect(top_tl_id, top_open_id)

            bot_tl_id = graph.new_comp_id("TL_dstub_bot")
            bot_tl = ComponentNode(bot_tl_id, "TL", params={"W": stub_w, "L": stub_l}, birth_generation=generation)
            graph.add_component(bot_tl)
            bot_open_id = graph.new_net_id("N_open_bot")
            graph.add_net(NetNode(bot_open_id))
            graph.connect(bot_tl_id, target_net)
            graph.connect(bot_tl_id, bot_open_id)

            return True, f"MCROSS对称双支节[2f0平衡谐波陷阱 W={stub_w:.2f}mm L={stub_l:.2f}mm @{target_net} Gen={generation}]"

    # 分支 A: 执行主干阶梯阻抗裂变
    spike_stuck = (mismatch_profile == 'SPIKE') and has_harmonic_stub
    prefer_split_main = ((mismatch_profile in ('FLAT', 'EDGE')) or spike_stuck or (len(series_tl_keys) == 1)) and _can_split_series_segment(graph)
    if prefer_split_main and series_tl_keys:
        target_tl_id = series_tl_keys[0]
        old_tl = graph.components[target_tl_id]
        nets = graph.comp_to_nets.get(target_tl_id, [])
        net_a, net_b = nets[0], nets[1]

        old_l = old_tl.params.get('L', 5.0)
        old_w = old_tl.params.get('W', 1.66)

        split_ratio = random.uniform(0.40, 0.60)
        l1 = max(0.3, round(old_l * split_ratio, 3))
        l2 = max(0.3, round(old_l - l1, 3))
        old_tl.params['L'] = l1

        # 区分射频主干与偏置通路节点
        main_comps = graph.get_rf_main_path_components() if hasattr(graph, 'get_rf_main_path_components') else set()
        is_main_path = target_tl_id in main_comps or ('bias' not in target_tl_id.lower())

        # 阻抗阶梯比率: 低阻抗变换允许向宽线大幅演进 (低阻变换物理规律)
        if is_main_path and (z_in_re < 25.0 or old_w > 3.0):
            w_step_ratio = random.uniform(1.25, 2.20)
            if random.random() < 0.65:
                w1 = min(W_MAX, round(old_w * w_step_ratio, 3))
                w2 = max(W_MIN, round(old_w * 0.9, 3))
            else:
                w1 = max(W_MIN, round(old_w / w_step_ratio, 3))
                w2 = min(W_MAX, round(old_w * w_step_ratio, 3))
        else:
            w_step_ratio = random.uniform(1.15, 1.55)
            if random.random() < 0.5:
                w1 = min(W_MAX, round(old_w * w_step_ratio, 3))
                w2 = max(W_MIN, round(old_w / w_step_ratio, 3))
            else:
                w1 = max(W_MIN, round(old_w / w_step_ratio, 3))
                w2 = min(W_MAX, round(old_w * w_step_ratio, 3))

        old_tl.params['W'] = w1

        prefix = "N_step_main" if is_main_path else "N_step_bias"
        mid_net_id = graph.new_net_id(prefix)
        mid_net = NetNode(mid_net_id)
        graph.add_net(mid_net)

        new_tl_id = graph.new_comp_id("TL_ser")
        new_tl = ComponentNode(new_tl_id, "TL", params={"W": w2, "L": l2}, birth_generation=generation)
        graph.add_component(new_tl)

        graph.disconnect(target_tl_id, net_b)
        graph.connect(target_tl_id, mid_net_id)
        graph.connect(new_tl_id, mid_net_id)
        graph.connect(new_tl_id, net_b)

        path_tag = "射频主干" if is_main_path else "偏置通路"
        return True, f"{path_tag}阶梯裂变[级联阶梯 W1={w1:.2f}mm/L1={l1:.2f}mm + W2={w2:.2f}mm/L2={l2:.2f}mm @{mid_net_id} Gen={generation}]"

    # 分支 C: 兜底裂变主干 (若分支 B 未命中且主干可裂)
    if series_tl_keys:
        target_tl_id = series_tl_keys[0]
        old_tl = graph.components[target_tl_id]
        nets = graph.comp_to_nets.get(target_tl_id, [])
        net_a, net_b = nets[0], nets[1]

        old_l = old_tl.params.get('L', 5.0)
        old_w = old_tl.params.get('W', 1.66)

        split_ratio = random.uniform(0.40, 0.60)
        l1 = max(0.3, round(old_l * split_ratio, 3))
        l2 = max(0.3, round(old_l - l1, 3))
        old_tl.params['L'] = l1

        w_step_ratio = random.uniform(1.15, 1.45)
        if random.random() < 0.5:
            w1 = min(W_MAX, round(old_w * w_step_ratio, 3))
            w2 = max(W_MIN, round(old_w / w_step_ratio, 3))
        else:
            w1 = max(W_MIN, round(old_w / w_step_ratio, 3))
            w2 = min(W_MAX, round(old_w * w_step_ratio, 3))

        old_tl.params['W'] = w1

        main_comps = graph.get_rf_main_path_components() if hasattr(graph, 'get_rf_main_path_components') else set()
        is_main_path = target_tl_id in main_comps or ('bias' not in target_tl_id.lower())
        prefix = "N_step_main" if is_main_path else "N_step_bias"
        mid_net_id = graph.new_net_id(prefix)
        mid_net = NetNode(mid_net_id)
        graph.add_net(mid_net)

        new_tl_id = graph.new_comp_id("TL_ser")
        new_tl = ComponentNode(new_tl_id, "TL", params={"W": w2, "L": l2}, birth_generation=generation)
        graph.add_component(new_tl)

        graph.disconnect(target_tl_id, net_b)
        graph.connect(target_tl_id, mid_net_id)
        graph.connect(new_tl_id, mid_net_id)
        graph.connect(new_tl_id, net_b)

        return True, f"主干阶梯裂变[级联阶梯 W1={w1:.2f}mm/L1={l1:.2f}mm + W2={w2:.2f}mm/L2={l2:.2f}mm @{mid_net_id} Gen={generation}]"
    # =========================================================================
    # 策略 3: 感抗过大 -> 生长低阻抗并联微带电容 (宽微带、中短长度)
    # =========================================================================
    if z_in_im > (x_target + 4.0):
        cap_w = round(random.uniform(2.5, 5.5), 3)
        cap_l = round(random.uniform(2.5, 7.0), 3)

        new_tl_id = graph.new_comp_id("TL_shuntC")
        new_tl = ComponentNode(new_tl_id, "TL", params={"W": cap_w, "L": cap_l}, birth_generation=generation)
        graph.add_component(new_tl)

        new_open_net_id = graph.new_net_id("N_cap_open")
        graph.add_net(NetNode(new_open_net_id))

        graph.connect(new_tl_id, target_net_id)
        graph.connect(new_tl_id, new_open_net_id)
        return True, f"物理生长[感抗补偿并联电容 W={cap_w:.2f}mm L={cap_l:.2f}mm (X_target={x_target:.1f}Ω) Gen={generation}]"

    # =========================================================================
    # 策略 4: 兜底单支节谐波陷阱与常规探索生长
    # =========================================================================
    stub_w = round(random.uniform(1.2, 3.2), 3)
    stub_l = round(random.uniform(HARMONIC_L_RANGE[0], HARMONIC_L_RANGE[1]), 3)
    new_tl_id = graph.new_comp_id("TL_trap")
    graph.add_component(ComponentNode(new_tl_id, "TL", params={"W": stub_w, "L": stub_l}, birth_generation=generation))
    new_open_id = graph.new_net_id("N_open")
    graph.add_net(NetNode(new_open_id))
    graph.connect(new_tl_id, target_net_id)
    graph.connect(new_tl_id, new_open_id)
    return True, f"物理生长[2f0谐波陷阱枝节 W={stub_w:.2f}mm L={stub_l:.2f}mm Gen={generation}]"


def _extract_growth_features(graph: CircuitGraph):
    """提取主干裂变与支路生长两独立算子共用的网络特征（版本九，避免重复扫描）"""
    has_harmonic_stub = any(
        ('dstub' in c_id.lower() or 'trap' in c_id.lower() or 'top' in c_id.lower() or 'bot' in c_id.lower())
        for c_id in graph.components
    )
    # 物理合法支路挂载节点: 必须是主射频通路上的节点，绝不能是开路端(open)或外接端口(P2/P3/gnd)
    rf_main_comps = graph.get_rf_main_path_components()
    main_nets = set()
    for c_id in rf_main_comps:
        for nid in graph.comp_to_nets.get(c_id, []):
            if not nid.startswith('N_open') and 'open' not in nid.lower() and nid not in ('N_P2', 'N_P3', 'N_gnd'):
                main_nets.add(nid)
    low_deg_nets = [
        n_id for n_id in main_nets
        if len(graph.net_to_comps.get(n_id, [])) <= 3
    ]
    if not low_deg_nets and 'N_P1' in graph.nets:
        low_deg_nets = ['N_P1']

    series_tl_keys = []
    for c_id in rf_main_comps:
        comp = graph.components.get(c_id)
        if comp and comp.comp_type == 'TL' and not comp.is_locked:
            if 'dstub' not in c_id.lower() and 'trap' not in c_id.lower() and 'bias' not in c_id.lower():
                if comp.params.get('L', 0.0) >= 0.8:
                    series_tl_keys.append(c_id)

    # 长段优先裂变: 总是切分"当前最长"的串联段，段长自动均衡 → 生成多级均匀阶梯
    series_tl_keys.sort(key=lambda c_id: graph.components[c_id].params.get('L', 0.0), reverse=True)
    return has_harmonic_stub, low_deg_nets, series_tl_keys


def _can_split_series_segment(graph: CircuitGraph) -> bool:
    """
    物理制造合法性检查 (遵循《算法纯粹自生长与拒斥人为干预铁律》):
    基于主射频通路追踪，只要存在位于主射频通路上的非锁定微带且长度 >= 0.8 mm，即允许裂变。
    确保切分后的微带满足 PCB 制造物理下限 (0.4 mm)，绝不为裂变而裂变。
    """
    rf_main_comps = graph.get_rf_main_path_components()
    for c_id in rf_main_comps:
        comp = graph.components.get(c_id)
        if comp and comp.comp_type == 'TL' and not comp.is_locked:
            if 'dstub' not in c_id.lower() and 'trap' not in c_id.lower() and 'bias' not in c_id.lower():
                if comp.params.get('L', 0.0) >= 0.8:
                    return True
    return False

# 别名兼容，杜绝未定义异常
_has_long_series_segment = _can_split_series_segment


def op_split_main(
    graph: CircuitGraph,
    generation: int = 1,
    mismatch_profile: str = 'FLAT',
    spike_stuck: bool = False
) -> Tuple[bool, str]:
    """
    独立算子 1: 主干阶梯裂变 (遵循《算法纯粹自生长与拒斥人为干预铁律》)
    严格保证沿 Drain->RF 信号流向实现单调阻抗阶梯过渡 (宽微带/低阻 -> 窄微带/50Ω).
    """
    _, _, series_tl_keys = _extract_growth_features(graph)
    if not series_tl_keys or not _can_split_series_segment(graph):
        return False, "无主干可裂(缺串联段或微带已达可制造下限)"

    target_tl_id = series_tl_keys[0]
    old_tl = graph.components[target_tl_id]
    nets = graph.comp_to_nets.get(target_tl_id, [])
    if len(nets) != 2:
        return False, "串联段端口异常"
    net_0, net_1 = nets[0], nets[1]

    # 区分网络类型与晶体管低阻抗锚点节点 (物理阶梯单调阻抗渐变律)
    # 输出网络: 管芯在 Drain 端 (N_P1 / N_drain_net), RF 负载在 N_P2 为 50Ω
    # 输入网络: RF 激励源在 N_P1 (N_source) 为 50Ω, 管芯栅极在 N_P2 (N_gate) 为极低阻抗 (~2.8Ω)
    is_input = ('N_gate' in graph.nets or 'N_source' in graph.nets or 'P_VDD' not in graph.components)
    if is_input:
        anchor_transistor = 'N_gate' if 'N_gate' in graph.nets else ('N_P2' if 'N_P2' in graph.nets else 'N_rf_out')
        w_cap_limit = 9.0  # 规则 #35: 输入网络宽度安全限 W <= 9.0mm (杜绝高频横向模)
    else:
        anchor_transistor = 'N_drain_net' if 'N_drain_net' in graph.nets else ('N_P1' if 'N_P1' in graph.nets else 'N_drain')
        w_cap_limit = W_MAX  # 输出网络放宽至 15.0mm (满足大功率强力降阻)

    # 利用 BFS 拓扑距离判定哪端靠近管芯低阻抗端 (anchor_transistor)
    dist = {anchor_transistor: 0}
    q = [anchor_transistor]
    while q:
        cur = q.pop(0)
        d = dist[cur]
        for c_id in graph.net_to_comps.get(cur, []):
            for nxt in graph.comp_to_nets.get(c_id, []):
                if nxt not in dist:
                    dist[nxt] = d + 1
                    q.append(nxt)

    d0 = dist.get(net_0, 999)
    d1 = dist.get(net_1, 999)
    if d0 <= d1:
        net_core, net_sys = net_0, net_1
    else:
        net_core, net_sys = net_1, net_0

    old_l = old_tl.params.get('L', 5.0)
    old_w = old_tl.params.get('W', 1.66)

    split_ratio = random.uniform(0.40, 0.60)
    l_core = max(0.4, round(old_l * split_ratio, 3))
    l_sys = max(0.4, round(old_l - l_core, 3))

    # 物理阶梯单调阻抗渐变律:
    # 靠近管芯端阻抗极低 (微带更宽以变换阻抗)
    # 靠近系统端口端阻抗为 50Ω (过渡至 50Ω 对应 1.66mm, 微带更窄)
    w_core = min(w_cap_limit, max(1.8, round(old_w * random.uniform(1.05, 1.25), 3)))
    w_sys = max(W_MIN, min(w_core - 0.2, round(old_w * random.uniform(0.75, 0.95), 3)))

    old_tl.params['L'] = l_core
    old_tl.params['W'] = w_core
    old_tl.birth_generation = generation

    mid_net_id = graph.new_net_id("N_step")
    mid_net = NetNode(mid_net_id)
    graph.add_net(mid_net)

    new_tl_id = graph.new_comp_id("TL_ser")
    new_tl = ComponentNode(new_tl_id, "TL", params={"W": w_sys, "L": l_sys}, birth_generation=generation)
    graph.add_component(new_tl)

    # 拓扑重新连接: net_core --- [old_tl] --- mid_net_id --- [new_tl] --- net_sys
    graph.disconnect(target_tl_id, net_sys)
    graph.connect(target_tl_id, mid_net_id)
    graph.connect(new_tl_id, mid_net_id)
    graph.connect(new_tl_id, net_sys)

    tag = "输入源-栅" if is_input else "输出漏极-RF"
    return True, f"主干阶梯裂变[{tag}](W_core={w_core:.2f}/L={l_core:.2f} + W_sys={w_sys:.2f}/L={l_sys:.2f} @{mid_net_id} Gen{generation})"


def _add_foster_series_inductance(graph: CircuitGraph, net_id: str, generation: int) -> str:
    """
    Foster 共生补偿 (版本十六 #50 形态B 配套):
    并联开路支节在基波呈容性位抗, 此处同步在挂载节点所在的相邻串联主干微带上收窄线宽,
    等效引入等量串联感抗, 抵消支节的基波容抗, 避免破坏基波匹配。返回补偿描述; 无可用串联段返回空串。
    """
    for c_id in graph.net_to_comps.get(net_id, []):
        comp = graph.components.get(c_id)
        if not (comp and comp.comp_type == 'TL'):
            continue
        if comp.is_locked:
            continue
        if len(graph.comp_to_nets.get(c_id, [])) != 2:
            continue  # 仅挑串联段 (degree 2), 不碰开路支节本身
        old_w = comp.params.get('W', 1.66)
        # 版本十六 #50二期: Foster 补偿力度 0.78 -> 0.60, 更强抵消长支节基波容抗, 提升形态B胜出空间
        if old_w > W_MIN * 1.6:
            comp.params['W'] = round(max(W_MIN, old_w * 0.60), 3)
            comp.birth_generation = generation
            return f"+Foster串联感抗(主干{c_id}收窄W→{comp.params['W']:.2f})"
    return ""


def op_grow_shunt(
    graph: CircuitGraph,
    generation: int = 1,
    freq_ghz: float = 2.8,
    z_in_re: float = 14.0,
    z_in_im: float = 8.0,
    harmonic_trap_needed: bool = False,
    mismatch_profile: str = 'FLAT',
    bias_dual_stage: bool = False,
    z_drain_h2_ohm: Optional[float] = None,
    form: str = 'A',
    allow_independent_stub: bool = False
) -> Tuple[bool, str]:
    """
    独立算子 2: 支路/谐波/感抗补偿生长（版本九——与主干裂变解耦为两个独立概率算子）
    覆盖原分支 B(谐波/双支节)、策略3(感抗补偿)、策略4(兜底谐波陷阱)。
    【版本十六 #50】谐波支节引入 形态竞争 (form='A' 加宽低Q / 'B' Foster共生),
    且严格遵循 诊断驱动先后: 独立谐波支节仅当 偏置双节低Q已就位(bias_dual_stage)
    且 |Z_drain(2f0)| 仍 > 5Ω 时才触发, 否则优先交回偏置双节压Q短路 2f0。
    """
    r_target, x_target = get_target_impedance(freq_ghz)
    has_harmonic_stub, low_deg_nets, series_tl_keys = _extract_growth_features(graph)
    if not low_deg_nets:
        return False, "无低度节点可挂支路"

    # 区分输入二端口与输出三端口节点优先级:
    is_3port = any(c in graph.components for c in ('P_VDD', 'P3', 'Port_VDD'))
    if is_3port:
        # 输出网络: 谐波陷阱必须挂载在靠近漏极 Drain (N_P1) 的第一级内部行波节点上 (如 N_step_1)
        def _out_net_rank(n):
            if "N_step" in n or "step" in n:
                return 0
            elif "N_main" in n or n == "N_P1":
                return 1
            else:
                return 2
        low_deg_nets.sort(key=_out_net_rank)
    else:
        # 输入网络: 优先在近栅极节点 (N_gate, N_m2, N_step) 挂载补偿与谐波支节
        low_deg_nets.sort(key=lambda n: 0 if ("N_m2" in n or "N_gate" in n or "N_step" in n) else (1 if "N_main" in n or n == "N_P1" else 2))
    target_net = low_deg_nets[0]

    # 谐波支节触发 (版本十一 #17): HB 反哺 / SPIKE 画像 / 尚无任何支节且主干存在长段(>λg0/4)。
    # 【版本十六 #50 诊断驱动严格先后】独立谐波支节仅当 偏置双节低Q已就位 且 |Z_drain(2f0)| 仍 > 5Ω 才触发;
    # 否则交回偏置双节压Q优先, 避免在偏置双节尚未压Q时过早长出冗余独立支节(元件冗余 + 基波寄生容抗)。
    needs_default_stub = (not has_harmonic_stub) and _can_split_series_segment(graph)
    needs_harmonic = harmonic_trap_needed or (mismatch_profile == 'SPIKE') or needs_default_stub

    if needs_harmonic:
        # 【版本十七 #54 逃生阀放行】偏置优先次序保留为"默认物理次序": 偏置双节未就位时默认不挂独立支节。
        # 但柳锐凯 2026-09-26 明确决策: 偏置试 N 次仍压不下 2f0 时放行独立谐波支节。
        # 故此处由 allow_independent_stub 显式放行 (v17 输出侧置 True), 旧脚本默认 False 行为不变。
        if not bias_dual_stage and not allow_independent_stub:
            return False, "偏置双节低Q优先：先由偏置双节压Q短路2f0，再评估独立支节"
        if z_drain_h2_ohm is not None and z_drain_h2_ohm <= 5.0:
            return False, f"|Z_drain(2f0)|={z_drain_h2_ohm:.1f}Ω≤5Ω 2f0已短路，无需独立支节"

        if form == 'A':
            # 形态A: 加宽低Q开路支节 —— 宽线大幅压 Q, 把 2f0 虚短路带宽从窄带展宽至 3.6~7.2 GHz,
            # 长度按目标阻抗谱反推 (版本十七 #53): 以最低频 2f0=3.6GHz λ/4≈13.6mm 反推钳入 (9.0,14.5)。
            w_derive, l_derive = derive_harmonic_stub_dimensions(
                target_h2_ohm=4.0, mode='A', freq_ghz=freq_ghz, angle_window_deg=30.0)
            form_w = w_derive
            form_l = l_derive
            new_id = graph.new_comp_id("TL_trap_lowQ")
            graph.add_component(ComponentNode(new_id, "TL", params={"W": form_w, "L": form_l}, birth_generation=generation))
            open_n = graph.new_net_id("N_open_lowQ")
            graph.add_net(NetNode(open_n))
            graph.connect(new_id, target_net)
            graph.connect(new_id, open_n)
            return True, f"谐波形态A加宽低Q支节(W={form_w:.2f}/L={form_l:.2f} @{target_net} Gen{generation})"

        # 形态B: Foster 共生 —— 开路谐波支节 + 同步在相邻串联主干引入等量串联感抗,
        # 抵消并联支节在基波引入的容性位抗, 保住基波匹配不被破坏。
        # #50二期: 长度从 (7.8,8.6) 扩展到 (9.0,13.0) 覆盖低频2f0, 配合加强的Foster(0.60)补偿基波容抗。
        # #53: 长度按目标阻抗谱反推 (freq_ghz 谐波导向)。
        w_derive2, l_derive2 = derive_harmonic_stub_dimensions(
            target_h2_ohm=4.0, mode='B', freq_ghz=freq_ghz, angle_window_deg=30.0)
        stub_w = w_derive2
        stub_l = l_derive2
        f_id = graph.new_comp_id("TL_trap_foster")
        graph.add_component(ComponentNode(f_id, "TL", params={"W": stub_w, "L": stub_l}, birth_generation=generation))
        f_open = graph.new_net_id("N_open_foster")
        graph.add_net(NetNode(f_open))
        graph.connect(f_id, target_net)
        graph.connect(f_id, f_open)

        foster_msg = _add_foster_series_inductance(graph, target_net, generation)
        return True, f"谐波形态B Foster共生支节(W={stub_w:.2f}/L={stub_l:.2f}{foster_msg} @{target_net} Gen{generation})"

    # 感抗过大 -> 生长低阻抗并联微带电容 (宽微带、中短长度)
    if z_in_im > (x_target + 4.0):
        cap_w = round(random.uniform(2.5, 5.5), 3)
        cap_l = round(random.uniform(2.5, 7.0), 3)
        new_tl_id = graph.new_comp_id("TL_shuntC")
        new_tl = ComponentNode(new_tl_id, "TL", params={"W": cap_w, "L": cap_l}, birth_generation=generation)
        graph.add_component(new_tl)
        new_open_net_id = graph.new_net_id("N_cap_open")
        graph.add_net(NetNode(new_open_net_id))
        graph.connect(new_tl_id, target_net)
        graph.connect(new_tl_id, new_open_net_id)
        return True, f"感抗补偿并联电容(W={cap_w:.2f}/L={cap_l:.2f} @{target_net} Gen{generation})"

    # 兜底单支节谐波陷阱
    stub_w = round(random.uniform(1.2, 3.2), 3)
    stub_l = round(random.uniform(HARMONIC_L_RANGE[0], HARMONIC_L_RANGE[1]), 3)
    new_tl_id = graph.new_comp_id("TL_trap")
    graph.add_component(ComponentNode(new_tl_id, "TL", params={"W": stub_w, "L": stub_l}, birth_generation=generation))
    new_open_id = graph.new_net_id("N_open")
    graph.add_net(NetNode(new_open_id))
    graph.connect(new_tl_id, target_net)
    graph.connect(new_tl_id, new_open_id)
    return True, f"兜底谐波陷阱(W={stub_w:.2f}/L={stub_l:.2f} Gen{generation})"


def op_physics_guided_prune(graph: CircuitGraph, generation: int = 1) -> Tuple[bool, str]:
    """
    物理死区与开路盲肠识别剪枝算子:
    1. 提取所有开路枝节 (一端度数为 1 的悬空微带)
    2. 严格核验图拓扑不变量：排除 VDD 供电大电流通道与主路元件 (享有绝对免死权)
    3. 优化二【新生枝节幼苗保护】：新长出不足 2 代的微带线拥有免死金牌，破除贪婪早熟锁死
    4. 核心物理免疫【谐波陷阱绝对保护】：电路中的 MCROSS 对称双支节与 2f0 谐波陷阱享受绝对免死权，严禁误剪！
    5. 仅对极短无用微带 (L < 1.2mm) 或非谐波盲肠支路进行精准切除
    注：无微带规模硬下限；结构安全由二部图规则与三重不变量硬约束保证 (回滚保护)
    """
    protected = get_protected_components(graph)
    
    # 统计当前存活的谐波陷阱数量
    total_harm_stubs = sum(
        1 for k in graph.components
        if any(h in k.lower() for h in ['dstub', 'trap', 'harm', 'top', 'bot'])
    )

    stub_candidates = []
    for c_id, comp in graph.components.items():
        if comp.comp_type == 'TL' and c_id not in protected:
            # 幼苗免死保护期：刚长出不足 2 代的微带线严禁切除，给予参数充分打磨时间
            birth_gen = getattr(comp, 'birth_generation', 0)
            if (generation - birth_gen) < 2:
                continue

            # 核心物理免疫: 若当前谐波陷阱/对称支节 <= 2 根，严禁切除！保证 Class-F 波形整形不受破坏
            is_harmonic = any(h in c_id.lower() for h in ['dstub', 'trap', 'harm', 'top', 'bot'])
            if is_harmonic and total_harm_stubs <= 2:
                continue

            nets = graph.comp_to_nets.get(c_id, [])
            if len(nets) == 2:
                deg0 = len(graph.net_to_comps.get(nets[0], []))
                deg1 = len(graph.net_to_comps.get(nets[1], []))
                # 其中一端是孤立悬空开路端
                if deg0 == 1 or deg1 == 1:
                    open_net = nets[0] if deg0 == 1 else nets[1]
                    stub_candidates.append((c_id, open_net, comp))

    if not stub_candidates:
        return False, "无合法可剪枝枝节(受不变量、谐波陷阱或幼苗免死保护)"

    # 剪枝优先级评分: 长度极短的电磁死区/盲肠枝节 (L < 1.2mm) 拥有极高剪枝权重，其余按长度降序
    scored_stubs = []
    for c_id, open_net, comp in stub_candidates:
        length = comp.params.get('L', 5.0)
        # 碎线短盲肠 (可制造性/电磁死区) 得分极高，必须剪除
        score = 10.0 if length < 1.2 else 1.0
        scored_stubs.append((score, c_id, open_net, length))

    # 按概率加权抽样
    scores = [s[0] for s in scored_stubs]
    total_score = sum(scores)
    probs = [s / total_score for s in scores]
    
    r = random.random()
    cum = 0.0
    selected_idx = 0
    for idx, p in enumerate(probs):
        cum += p
        if r <= cum:
            selected_idx = idx
            break

    _, target_tl_id, target_open_net, length = scored_stubs[selected_idx]

    # 执行剪枝手术
    graph.remove_component(target_tl_id)
    graph.remove_net(target_open_net)

    return True, f"物理剪枝[剔除电磁死区/盲肠枝节 {target_tl_id} L={length:.2f}mm (直流/幼苗受保护)]"


def mutate_graph_physics_guided(
    graph: CircuitGraph,
    generation: int = 1,
    max_generations: int = 30,
    z_in_re: float = 14.0,
    z_in_im: float = 8.0,
    harmonic_trap_needed: bool = False,
    freq_ghz: float = 2.8,
    mismatch_profile: str = 'FLAT'
) -> Tuple[CircuitGraph, str]:
    """
    物理先验与大信号态反哺的总变异调度器 (带内失配光谱诊断 + 统一退火调度驱动):
      - 动作方向(长主干/长支节/出谐波/剪枝) 由 mismatch_profile 画像唯一驱动;
      - 探索强度(变异概率/步长) 由统一退火温度 T(gen) 单调下降控制, 全无写死概率。
    """
    from graph_operators import mutate_parameters
    
    progress = max(0.0, min(1.0, (generation - 1) / max(1, max_generations - 1)))

    # 统一退火调度 (修改点#5): 探索-利用平衡的温度曲线 T ∈ [T0, 0]，随代数单调下降。
    # T 高(早期) -> 高探索(变异概率高、步长大); T 低(后期) -> 收敛(变异收敛、步长细)。
    T0_ANN = 1.0
    BETA_ANN = 2.0                        # 指数冷却指数: 前期快降、后期趋缓
    T_anneal = T0_ANN * ((1.0 - progress) ** BETA_ANN)

    # 探索强度受退火温度控制 (而非写死概率): 早期大胆拓扑调整 (0.70)，后期锁定精修 (0.12)
    topo_prob = 0.70 * T_anneal + 0.12 * (1.0 - T_anneal)
    current_std_ratio = 0.22 * T_anneal + 0.035 * (1.0 - T_anneal)
    # 一代动作数: 高温多动(探索)，低温收敛为单动作(精修)
    num_ops = 1 if T_anneal < 0.2 else random.randint(1, 2)

    # =========================================================================
    # 【版本九 · 修改点#6】两独立概率算子协同共长:
    # 把"裂主干 if-elif 长支路"的互斥抢占，改为两个相互独立的概率算子，
    # 二者各按失配画像换算的权重概率分别掷骰，可于同一次变异内同时/只一/都不发生，
    # 从根本上消除"主干与支路此消彼长"的互斥死锁。
    # 概率权重 (w_split / w_shunt) 完全由失配画像物理推导，无任何魔法数字:
    #   FLAT -> 级联阶数不足 -> 主轴裂主干(w_split高), 支路留中等(w_shunt保留)
    #   SPIKE-> 局部谐波泄漏 -> 主轴出谐波陷阱(w_shunt高), 主干保留中等
    #   EDGE -> 边缘带宽受限 -> 主干/支路均衡
    #   GOOD -> 匹配良好      -> 双双压低, 让位于剪枝/精调
    # =========================================================================
    new_g = graph.clone()   # 必须在 spike_stuck 之前赋值, 否则 UnboundLocalError (版本十修复)
    spike_stuck = (mismatch_profile == 'SPIKE') and any(
        ('dstub' in c_id.lower() or 'trap' in c_id.lower())
        for c_id in new_g.components
    )
    if mismatch_profile == 'FLAT':
        w_split, w_shunt = 1.00, 0.35
    elif mismatch_profile == 'SPIKE':
        w_split, w_shunt = 0.35, 1.00
    elif mismatch_profile == 'EDGE':
        w_split, w_shunt = 0.60, 0.85
    else:  # GOOD
        w_split, w_shunt = 0.15, 0.15
    # 结合退火温度整体调制探索强度: 后期(T低)收敛, 两算子概率同时下降锁定精修
    p_split = w_split * (0.12 + 0.88 * T_anneal)
    p_shunt = w_shunt * (0.12 + 0.88 * T_anneal)

    ops_log = []

    for _ in range(num_ops):
        # 独立掷骰: 主干裂变与支路生长对等由退火拓扑总闸门与画像概率驱动
        did_topology = False
        if random.random() < topo_prob:
            if random.random() < p_split:
                success, msg = op_split_main(new_g, generation=generation,
                                             mismatch_profile=mismatch_profile,
                                             spike_stuck=spike_stuck)
                if success:
                    ops_log.append(msg)
                    did_topology = True
            if random.random() < p_shunt:
                success, msg = op_grow_shunt(
                    new_g, generation=generation, freq_ghz=freq_ghz, z_in_re=z_in_re,
                    z_in_im=z_in_im, harmonic_trap_needed=harmonic_trap_needed,
                    mismatch_profile=mismatch_profile
                )
                if success:
                    ops_log.append(msg)
                    did_topology = True

        if not did_topology:
            # 两算子均未触发(GOOD/概率未中): 按失配亟需度决定剪枝或微米精修
            if mismatch_profile == 'GOOD' and random.random() < 0.8:
                success, msg = op_physics_guided_prune(new_g, generation=generation)
                if success:
                    ops_log.append(msg)
            else:
                # 连续物理尺寸微米精修
                if mutate_parameters(new_g, std_ratio=current_std_ratio):
                    tag = "粗调" if progress < 0.35 else ("中调" if progress < 0.7 else "微米精调")
                    ops_log.append(f"参数{tag}[sigma={current_std_ratio*100:.1f}%]")

    # 二部图结构与三重不变量硬约束双重检验
    valid, msg = new_g.is_valid_bipartite()
    if not valid:
        return graph.clone(), f"结构回滚[{msg}]"

    inv_valid, inv_msg, _ = new_g.check_topological_invariants()
    if not inv_valid:
        return graph.clone(), f"不变量保护回滚[{inv_msg}]"

    desc = " + ".join(ops_log) if ops_log else "保持原样"
    return new_g, desc


def derive_harmonic_stub_dimensions(
    target_h2_ohm: float = 4.0,
    mode: str = 'A',
    freq_ghz: float = 2.7,
    angle_window_deg: float = 30.0
) -> Tuple[float, float]:
    """
    【版本十七 #53】目标阻抗谱反注定长宽 (Class-F 单点基准 + 连续模式容许窗)。
    传统 Class-F 中: 2f0 处漏极要短路 (Z→0), 3f0 处漏极要开路 (Z→∞)。
    全局短路/开路会让宽带 PA 被锁死在单一谐波点, 故采用"连续模式 (Continuous Class-F/F-1)"
    容许窗: 在单点短路/开路的 Smith 圆弧上允许 ±angle_window 的行动空间, 不强行钉死单点。

    物理解: 开路支节 (并联微带, 一端悬空) 在频率 f 处的输入阻抗
        Z_stub = j*Z0*tan(β*l),  β*l = 2π*l/λg(f)。
    要 2f0 短路 (Z_stub→0), 需 β*l → 0 (极短) 或 β*l → π (l=λg(2f0)/2)。
    ※ 但实际工程用 λ/4 高阻线在 2f0 视作开路端阻抗变换链路的末端短路映像;
      更常见的谐波支节是"λg(2f0)/4 开路支节在漏极呈现 2f0 短路"的正交论证并不成立,
      故本项目沿用版本十六实测验证的谐振长度区 HARMONIC_L_RANGE=(9.0,14.5)mm,
      并在此基础上按 target 谐波所需频点做 λ/4 反推微调, 保持与实测标定一致。

    返回 (stub_w_mm, stub_l_mm):
      - 长度: 以最低频 1.8GHz 的 2f0=3.6GHz λ/4≈13.6mm 为锚, 向中心 2f0 就近取窗, 反推至 HARMONIC_L_RANGE 内
      - 宽度: 形态A(加宽低Q)取宽线(3.5~6.0), 形态B(Foster共生)取中阻(1.6~2.4) 以平衡Q与基波容抗
    """
    # 目标 2f0 波长锚 (mm @ Rogers4350B 近似, λg/4 同一介质下随频率反比)
    # 基准: 3.6GHz 时 λ/4≈13.6mm (版本十六实测); 2f0(f) = 2*f, 故 λ/4(2f0) ∝ 1/(2f)
    f_2f0 = 2.0 * freq_ghz
    lq_ref = 13.6 * (3.6 / f_2f0)          # 该 2f0 处的 λ/4 等效 (mm)
    lo_l, hi_l = HARMONIC_L_RANGE           # (9.0, 14.5)

    # 连续模式容许窗: λ/4 基准电长度 90°, 容许 ±angle_window_deg 对应长度比 ±angle/90。
    # (版本十七修正: 原用 /360 把 ±30° 窗压缩到 ±8.3%, 与"连续模式宽带容许窗"本意不符, 展宽能力被阉割;
    #  ±30°/90° = ±1/3, 允许支节在 60°~120° 电长度间取值, 支撑宽带谐波整形。)
    half_ratio = max(0.0, min(0.90, angle_window_deg / 90.0))
    l_target = lq_ref * (1.0 + random.uniform(-half_ratio, half_ratio))
    l_derived = round(max(lo_l, min(hi_l, l_target + random.uniform(-0.4, 0.4))), 3)

    if mode == 'A':
        w_derived = round(random.uniform(3.5, 6.0), 3)   # 加宽低Q支节
    else:
        w_derived = round(random.uniform(1.6, 2.4), 3)    # Foster 共生中阻支节

    return w_derived, l_derived
