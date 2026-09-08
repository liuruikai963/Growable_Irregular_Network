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
DEFAULT_N0 = 9                # 复杂度惩罚阈值 (超过 9 根微带开始增加剪枝压力)
KAPPA = 1e-4                  # 复杂度惩罚系数

# 2.4 GHz 与 4.8 GHz 微带波长参考 (Er=3.66, H=0.762mm)
# 基波 2.4 GHz 导波长 lambda_g0 ~ 72 mm -> lambda_g0/4 ~ 18 mm, lambda_g0/8 ~ 9 mm
# 二次谐波 4.8 GHz 导波长 lambda_g2 ~ 35 mm -> lambda_g2/4 ~ 8.7 mm (谐波短路陷阱黄金尺寸)
LAMBDA_G0_QUARTER = 18.0
LAMBDA_G2_QUARTER = 8.7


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


def op_physics_guided_growth(
    graph: CircuitGraph,
    z_in_re: float = 50.0,
    z_in_im: float = 0.0,
    harmonic_trap_needed: bool = False
) -> Tuple[bool, str]:
    """
    物理信号导向的靶向生长算子:
    1. 若 harmonic_trap_needed 为 True (HB 检测到 2f0 电压大):
       在靠近漏极的节点靶向生成针对 4.8 GHz 的 lambda/4 谐波短路陷阱 (~8.7 mm)
    2. 若 z_in_im > 15.0 (呈现过度感抗):
       靶向生成并联低阻抗开路电容枝节 (宽线、短线, ~4-8 mm, W ~ 3-5 mm)，下拉感抗
    3. 若 z_in_re 失配严重 (<12 或 >28):
       在主干上串联插入阻抗变换阶梯微带线
    4. 兜底: 标准支路生长
    """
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

    # 策略 A: 谐波波形反哺 —— Class-F 二次谐波陷阱生长
    if harmonic_trap_needed or random.random() < 0.25:
        stub_w = round(random.uniform(1.5, 3.5), 3)
        # 精准匹配 4.8 GHz 四分之一波长 (~8.7 mm +/- 1.2 mm)
        stub_l = round(random.gauss(LAMBDA_G2_QUARTER, 0.8), 3)
        stub_l = max(L_MIN, min(L_MAX, stub_l))
        
        new_tl_id = graph.new_comp_id("TL_trap2f0")
        new_tl = ComponentNode(new_tl_id, "TL", params={"W": stub_w, "L": stub_l})
        graph.add_component(new_tl)
        
        new_open_net_id = graph.new_net_id("N_trap_open")
        graph.add_net(NetNode(new_open_net_id))
        
        graph.connect(new_tl_id, target_net_id)
        graph.connect(new_tl_id, new_open_net_id)
        return True, f"物理生长[2f0谐波陷阱 Stub L={stub_l:.2f}mm W={stub_w:.2f}mm @{target_net_id}]"

    # 策略 B: 阻抗感抗过大 -> 生长低阻抗并联微带电容 (宽微带、中短长度)
    elif z_in_im > 15.0:
        cap_w = round(random.uniform(3.0, 6.0), 3)   # 低特征阻抗 (等效大电容)
        cap_l = round(random.uniform(3.0, 8.0), 3)   # 容性电长度
        
        new_tl_id = graph.new_comp_id("TL_shuntC")
        new_tl = ComponentNode(new_tl_id, "TL", params={"W": cap_w, "L": cap_l})
        graph.add_component(new_tl)
        
        new_open_net_id = graph.new_net_id("N_cap_open")
        graph.add_net(NetNode(new_open_net_id))
        
        graph.connect(new_tl_id, target_net_id)
        graph.connect(new_tl_id, new_open_net_id)
        return True, f"物理生长[感抗补偿低阻开路电容枝节 W={cap_w:.2f}mm L={cap_l:.2f}mm]"

    # 策略 C: 实部阻抗失配 -> 阶梯微带变换插入
    elif abs(z_in_re - 18.0) > 8.0:
        tl_keys = [k for k, v in graph.components.items() if v.comp_type == 'TL' and not v.is_locked]
        if tl_keys:
            target_tl_id = random.choice(tl_keys)
            old_tl = graph.components[target_tl_id]
            nets = graph.comp_to_nets.get(target_tl_id, [])
            if len(nets) == 2:
                old_l = old_tl.params.get('L', 6.0)
                old_tl.params['L'] = max(L_MIN, round(old_l * 0.5, 3))
                
                mid_net_id = graph.new_net_id("N_trans")
                graph.add_net(NetNode(mid_net_id))
                
                new_w = round(random.uniform(1.2, 4.0), 3)
                new_l = max(L_MIN, round(old_l * 0.5, 3))
                new_tl_id = graph.new_comp_id("TL_trans")
                graph.add_component(ComponentNode(new_tl_id, "TL", params={"W": new_w, "L": new_l}))
                
                net_b = nets[1]
                graph.disconnect(target_tl_id, net_b)
                graph.connect(target_tl_id, mid_net_id)
                graph.connect(new_tl_id, mid_net_id)
                graph.connect(new_tl_id, net_b)
                return True, f"物理生长[阻抗变换阶梯微带线 W={new_w:.2f}mm L={new_l:.2f}mm]"

    # 兜底常规探索性支路生长
    init_w = round(random.uniform(1.0, 4.5), 3)
    init_l = round(random.uniform(2.0, 10.0), 3)
    new_tl_id = graph.new_comp_id("TL_stub")
    graph.add_component(ComponentNode(new_tl_id, "TL", params={"W": init_w, "L": init_l}))
    new_open_id = graph.new_net_id("N_open")
    graph.add_net(NetNode(new_open_id))
    graph.connect(new_tl_id, target_net_id)
    graph.connect(new_tl_id, new_open_id)
    return True, f"物理生长[自适应探索枝节 W={init_w:.2f}mm L={init_l:.2f}mm]"


def op_physics_guided_prune(graph: CircuitGraph) -> Tuple[bool, str]:
    """
    物理死区与开路盲肠识别剪枝算子:
    1. 提取所有开路枝节 (一端度数为 1 的悬空微带)
    2. 严格核验图拓扑不变量：排除 VDD 供电大电流通道与主路元件 (享有绝对免死权)
    3. 识别极短无用微带 (L < 1.0mm) 或微带线数超标时的盲肠支路进行高概率精准切除
    """
    protected = get_protected_components(graph)
    
    stub_candidates = []
    for c_id, comp in graph.components.items():
        if comp.comp_type == 'TL' and c_id not in protected:
            nets = graph.comp_to_nets.get(c_id, [])
            if len(nets) == 2:
                deg0 = len(graph.net_to_comps.get(nets[0], []))
                deg1 = len(graph.net_to_comps.get(nets[1], []))
                # 其中一端是孤立悬空开路端
                if deg0 == 1 or deg1 == 1:
                    open_net = nets[0] if deg0 == 1 else nets[1]
                    stub_candidates.append((c_id, open_net, comp))

    if not stub_candidates:
        return False, "无合法可剪枝枝节(受不变量保护)"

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

    return True, f"物理剪枝[剔除电磁死区/盲肠枝节 {target_tl_id} L={length:.2f}mm (直流通道受保护)]"


def mutate_graph_physics_guided(
    graph: CircuitGraph,
    generation: int = 1,
    max_generations: int = 30,
    z_in_re: float = 18.0,
    z_in_im: float = 8.0,
    harmonic_trap_needed: bool = False
) -> Tuple[CircuitGraph, str]:
    """
    物理先验与大信号态反哺的总变异调度器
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
            # 拓扑操作: 根据微带线数量智能决定偏向生长还是剪枝
            if tl_count >= DEFAULT_N0 + 2:
                # 支路过多，强制剪枝为主
                success, msg = op_physics_guided_prune(new_g)
                if success:
                    ops_log.append(msg)
            elif tl_count <= 5:
                # 支路过少，强制生长
                success, msg = op_physics_guided_growth(
                    new_g, z_in_re=z_in_re, z_in_im=z_in_im, harmonic_trap_needed=harmonic_trap_needed
                )
                if success:
                    ops_log.append(msg)
            else:
                # 平衡期: 60% 物理生长, 40% 物理剪枝
                if random.random() < 0.60:
                    success, msg = op_physics_guided_growth(
                        new_g, z_in_re=z_in_re, z_in_im=z_in_im, harmonic_trap_needed=harmonic_trap_needed
                    )
                    if success:
                        ops_log.append(msg)
                else:
                    success, msg = op_physics_guided_prune(new_g)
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
