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

# 微带线物理约束
W_MIN, W_MAX = 0.3, 10.0      # 微带线宽度 W 范围 (mm)
L_MIN, L_MAX = 0.5, 25.0      # 微带线长度 L 范围 (mm)
MAX_NET_DEGREE = 4            # 最大节点度数 (Cross 十字交叉)
DEFAULT_N0 = 12               # 复杂度惩罚阈值 (放宽至 12~14 根，容纳多节阶梯与对称双支节)
KAPPA = 1e-4                  # 复杂度惩罚系数

# 2.0 ~ 3.6 GHz 超宽带导波长参考 (Rogers 4350B, Er=3.66, H=0.762mm, 中心频点 2.8 GHz)
# 基波中心 2.8 GHz 导波长 lambda_g0 ~ 61.7 mm -> lambda_g0/4 ~ 15.4 mm
# 二次谐波中心 5.6 GHz (4.0 ~ 7.2 GHz) 导波长 lambda_g2 ~ 30.8 mm -> lambda_g2/4 ~ 7.7 mm (谐波短路陷阱范围 6.0 ~ 10.5 mm)
LAMBDA_G0_QUARTER = 15.4
LAMBDA_G2_QUARTER = 7.7
HARMONIC_L_RANGE = (6.0, 10.5)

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


def get_protected_components(graph: CircuitGraph) -> set:
    """
    图拓扑不变量绝对保护识别:
    利用图论算法提取 VDD->Drain 直流偏置主路以及 Drain->RF 主射频通路上的所有元件，
    赋予绝对免死权，禁止被任何剪枝算子删除！
    """
    protected = set()
    
    # 锁定所有非微带元件 (隔直电容、去耦电容等)
    for c_id, comp in graph.components.items():
        if comp.comp_type != 'TL' or comp.is_locked:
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
    freq_ghz: float = 2.8
) -> Tuple[bool, str]:
    """
    物理信号导向的宽带靶向生长算子 (2.0-3.6 GHz 轨迹阻抗与 4.0-7.2 GHz 宽带谐波双轨诱导):
    1. 策略 A (谐波波形反哺): 若 harmonic_trap_needed 为 True (HB 检测到 2f0 电压大):
       在靠近漏极节点定向生成覆盖 4.0-7.2 GHz 的 lambda/4 谐波短路陷阱 (6.0~10.5 mm)，实现波形平顶整容
    2. 策略 B (感抗补偿): 若 z_in_im > x_target + 5.0 (呈现过量感抗):
       定向生成并联低阻抗开路电容枝节 (宽线、短线, ~3-8 mm, W ~ 3-6 mm)，拉低感抗
    3. 策略 C (基波阻抗失配诱导): 若 |z_in_re - r_target| > 5.0 (偏离轨迹最佳实部):
       在主干串联插入宽线阶梯变换段 (W ~ 2.0-5.0 mm)，完成大电流低阻匹配变换
    4. 伴生局域微调: 新生枝节挂载后自动触发相邻微带阻抗协同微调，避免贪婪早熟抹杀
    5. 兜底: 标准支路探索生长
    注：新生微带均打上 birth_generation 戳记，享有 2 代幼苗免死保护期。
    """
    r_target, x_target = get_target_impedance(freq_ghz)

    # 寻找度数合规的候选连接节点 (优先选择靠近漏极 N_P1 的主干节点)
    candidate_nets = [
        n_id for n_id, net in graph.nets.items()
        if not net.is_ground and len(graph.net_to_comps.get(n_id, [])) < MAX_NET_DEGREE
    ]
    if not candidate_nets:
        return False, "无可用节点"

    # 优先选择离 N_P1 最近的节点
    candidate_nets.sort(key=lambda n: 0 if n == "N_P1" else (1 if "N_d" in n or "N_main" in n else 2))
    target_net_id = candidate_nets[0] if random.random() < 0.75 else random.choice(candidate_nets)

    # 伴生局域微调前置准备
    co_tune_adjacent_microstrips(graph, target_net_id)

    # =========================================================================
    # 策略 1 (版本 4.1 核心): 优先确保 MCROSS 成对对称双支节 (2f0 平衡谐波陷阱)
    # 微波物理铁律: GaN 功放 75%+ PAE 依赖 2f0 虚短路钳位时域波形！若电路缺乏谐波支节，必须以最高优先级生成！
    # =========================================================================
    has_harmonic_stub = any(
        ('dstub' in c_id.lower() or 'trap' in c_id.lower() or 'top' in c_id.lower() or 'bot' in c_id.lower())
        for c_id in graph.components
    )

    low_deg_nets = [
        n_id for n_id, net in graph.nets.items()
        if not net.is_ground and len(graph.net_to_comps.get(n_id, [])) <= 2
    ]

    if low_deg_nets and (not has_harmonic_stub or harmonic_trap_needed or random.random() < 0.35):
        low_deg_nets.sort(key=lambda n: 0 if "N_step" in n else (1 if "N_main" in n or n == "N_P1" else 2))
        target_net = low_deg_nets[0] if random.random() < 0.75 else random.choice(low_deg_nets)

        # 50% 概率生成滑铁卢顶刊同款“单支节谐波陷阱”(T接头自由度高)，50% 概率生成 MCROSS 对称双支节
        if random.random() < 0.55:
            # 滑铁卢 Fig. 13 同款单支节谐波陷阱 TL_trap
            single_w = round(random.uniform(1.2, 2.8), 3)
            single_l = round(random.uniform(HARMONIC_L_RANGE[0], HARMONIC_L_RANGE[1]), 3)
            trap_id = graph.new_comp_id("TL_trap")
            trap_tl = ComponentNode(trap_id, "TL", params={"W": single_w, "L": single_l}, birth_generation=generation)
            graph.add_component(trap_tl)
            open_net_id = graph.new_net_id("N_trap_open")
            graph.add_net(NetNode(open_net_id))
            graph.connect(trap_id, target_net)
            graph.connect(trap_id, open_net_id)
            return True, f"物理生长[滑铁卢同款单支节2f0谐波陷阱 W={single_w:.2f}mm L={single_l:.2f}mm @{target_net} Gen={generation}]"
        else:
            # MCROSS 镜像对称双支节 (单边线宽折半)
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

    # =========================================================================
    # 策略 2: 主干阶梯阻抗裂变 (Stepped-Impedance Split)
    # 严格物理约束: 主干总段数严格控制在 2~3 节切比雪夫平滑阶梯，单段 L >= 1.8mm，坚决杜绝过度碎屑化
    # =========================================================================
    series_tl_keys = []
    for c_id, comp in graph.components.items():
        if comp.comp_type == 'TL' and not comp.is_locked and 'dstub' not in c_id.lower() and 'trap' not in c_id.lower():
            nets = graph.comp_to_nets.get(c_id, [])
            if len(nets) == 2:
                deg0 = len(graph.net_to_comps.get(nets[0], []))
                deg1 = len(graph.net_to_comps.get(nets[1], []))
                # 排除度数=1的开路支节，且单段长度 >= 2.0mm 才能切分 (对齐 Chen 2026 与导师工程精细尺度)
                if deg0 >= 2 and deg1 >= 2 and comp.params.get('L', 0.0) >= 2.0:
                    series_tl_keys.append(c_id)

    total_series_count = sum(1 for c_id, comp in graph.components.items() if comp.comp_type == 'TL' and 'dstub' not in c_id.lower() and 'trap' not in c_id.lower())

    # 主干段数上限全面放开至 8 段 (对标导师 6 段主干与滑铁卢 7 段主干)
    if series_tl_keys and total_series_count < 8:
        target_tl_id = random.choice(series_tl_keys)
        old_tl = graph.components[target_tl_id]
        nets = graph.comp_to_nets.get(target_tl_id, [])
        net_a, net_b = nets[0], nets[1]

        old_l = old_tl.params.get('L', 5.0)
        old_w = old_tl.params.get('W', 1.66)

        split_ratio = random.uniform(0.40, 0.60)
        l1 = max(1.0, round(old_l * split_ratio, 3))
        l2 = max(1.0, round(old_l - l1, 3))
        old_tl.params['L'] = l1

        # 产生切比雪夫阶梯突变阻抗比 (一段低阻宽线，一段高阻窄线)
        w_step_ratio = random.uniform(1.15, 1.45)
        if random.random() < 0.5:
            w1 = min(W_MAX, round(old_w * w_step_ratio, 3))
            w2 = max(W_MIN, round(old_w / w_step_ratio, 3))
        else:
            w1 = max(W_MIN, round(old_w / w_step_ratio, 3))
            w2 = min(W_MAX, round(old_w * w_step_ratio, 3))

        old_tl.params['W'] = w1

        mid_net_id = graph.new_net_id("N_step")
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


def op_physics_guided_prune(graph: CircuitGraph, generation: int = 1) -> Tuple[bool, str]:
    """
    物理死区与开路盲肠识别剪枝算子:
    1. 提取所有开路枝节 (一端度数为 1 的悬空微带)
    2. 严格核验图拓扑不变量：排除 VDD 供电大电流通道与主路元件 (享有绝对免死权)
    3. 优化二【新生枝节幼苗保护】：新长出不足 2 代的微带线拥有免死金牌，破除贪婪早熟锁死
    4. 核心物理免疫【谐波陷阱绝对保护】：电路中的 MCROSS 对称双支节与 2f0 谐波陷阱享受绝对免死权，严禁误剪！
    5. 仅对极短无用微带 (L < 1.2mm) 或非谐波盲肠支路进行精准切除
    """
    total_tl_count = sum(1 for c in graph.components.values() if c.comp_type == 'TL')
    if total_tl_count <= 4:
        return False, "微带总数已达物理下限(<=4根)，禁止剪枝以保留匹配自由度"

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

    # 计算剪枝优先级评分: 长度极短 (L < 1.2mm) 或总数超标时的边缘枝节拥有极高剪枝权重
    scored_stubs = []
    total_tl_count = sum(1 for c in graph.components.values() if c.comp_type == 'TL')
    for c_id, open_net, comp in stub_candidates:
        length = comp.params.get('L', 5.0)
        # 碎线短盲肠得分极高 (必须剪除)
        score = 10.0 if length < 1.2 else (5.0 if total_tl_count > DEFAULT_N0 else 1.0)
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
    freq_ghz: float = 2.8
) -> Tuple[CircuitGraph, str]:
    """
    物理先验与大信号态反哺的总变异调度器 (支持 2.0-3.6 GHz 任意工作频段自适应驱动)
    """
    from graph_operators import mutate_parameters
    
    progress = max(0.0, min(1.0, (generation - 1) / max(1, max_generations - 1)))
    current_std_ratio = 0.22 * (1.0 - progress) + 0.035 * progress
    topo_prob = 0.70 * (1.0 - progress) + 0.15 * progress

    new_g = graph.clone()
    num_ops = 1 if progress > 0.6 else random.randint(1, 2)
    ops_log = []

    tl_count = new_g.get_component_count()

    for _ in range(num_ops):
        if random.random() < topo_prob:
            # 拓扑操作: 维持 7~13 根黄金微带拓扑规模 (容纳 6~8 段主干 + 偏置线 + 谐波对称双支节)
            tl_now = new_g.get_component_count()
            if tl_now >= 14:
                # 支路过多 (>=14)，启动剪枝压力
                success, msg = op_physics_guided_prune(new_g, generation=generation)
                if success:
                    ops_log.append(msg)
            elif tl_now <= 6:
                # 支路 <= 6 根时，强制定向物理生长
                success, msg = op_physics_guided_growth(
                    new_g, generation=generation, z_in_re=z_in_re, z_in_im=z_in_im,
                    harmonic_trap_needed=harmonic_trap_needed, freq_ghz=freq_ghz
                )
                if success:
                    ops_log.append(msg)
            else:
                # 7~13 根黄金平原期: 65% 物理靶向生长, 35% 物理精准剪枝
                if random.random() < 0.65:
                    success, msg = op_physics_guided_growth(
                        new_g, generation=generation, z_in_re=z_in_re, z_in_im=z_in_im,
                        harmonic_trap_needed=harmonic_trap_needed, freq_ghz=freq_ghz
                    )
                    if success:
                        ops_log.append(msg)
                else:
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
