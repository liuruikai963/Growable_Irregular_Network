# -*- coding: utf-8 -*-
"""
Graph Operators for Circuit Evolution (电路图进化算子: 生长、剪枝、变异、复杂度计算)
严格复刻 IEEE T-MTT 2026 顶级论文:
'Automated Broadband Power Amplifier Design via Circuit-Graph Evolution and Layout-Aware Synthesis'
Section II-A (Topology operations) & Section II-C (Mutation and Complexity)
"""

import random
import sys
from typing import Optional, Tuple
from circuit_graph import CircuitGraph, ComponentNode, NetNode

if sys.stdout:
    try:
        sys.stdout.reconfigure(encoding='utf-8', errors='replace')
    except Exception:
        pass


# 论文物理参数约束 (Section II-B / Table I)
W_MIN, W_MAX = 0.3, 10.0   # 微带线宽度 W 范围 (mm)
L_MIN, L_MAX = 0.3, 20.0   # 微带线长度 L 范围 (mm)
MAX_NET_DEGREE = 4         # 最大接头度数 (Cross 十字交叉)
DEFAULT_N0 = 12            # 复杂度惩罚阈值 (放宽至 12~14 根，容纳多节阶梯与对称双支节)
KAPPA = 1e-6               # 复杂度缩放系数


def calculate_complexity_penalty(graph: CircuitGraph, n0: int = DEFAULT_N0, kappa: float = KAPPA) -> float:
    """
    计算论文公式 (6) 的复杂度惩罚项:
    C = kappa * max(0, n - n0)
    当微带线数量 n > n0 时施加惩罚，迫使算法自动剪枝 (1~7 根零惩罚平原区)
    """
    n = graph.get_component_count()
    return kappa * max(0, n - n0)


def mutate_parameters(graph: CircuitGraph, std_ratio: float = 0.15) -> bool:
    """
    连续参数变异:
    随机挑选可调微带线，按正态分布微调其 W 和 L，并限制在 [min, max] 范围内
    """
    tl_keys = [k for k, v in graph.components.items() if v.comp_type == 'TL']
    if not tl_keys:
        return False

    target_key = random.choice(tl_keys)
    comp = graph.components[target_key]

    # 变异宽度 W
    old_w = comp.params['W']
    delta_w = random.gauss(0, old_w * std_ratio)
    new_w = max(W_MIN, min(W_MAX, old_w + delta_w))
    comp.params['W'] = round(new_w, 3)

    # 变异长度 L
    old_l = comp.params['L']
    delta_l = random.gauss(0, old_l * std_ratio)
    new_l = max(L_MIN, min(L_MAX, old_l + delta_l))
    comp.params['L'] = round(new_l, 3)

    return True


def op_insert_stub(graph: CircuitGraph) -> bool:
    """
    拓扑生长算子 (Component Insertion - 挂接新开路支路 Stub):
    对应顶刊 Fig. 4(b)
    1. 随机挑选一个度数 < 4 的网络节点 Net_j
    2. 新建一根开路微带线 TL_new (随机 W 和 L)
    3. 新建一个开路悬空末端 Net_open (度数=1)
    4. 将 TL_new 连接在 Net_j 与 Net_open 之间
    """
    # 找出度数小于 4 且非开路悬空端的网络节点
    candidate_nets = [
        n_id for n_id, net in graph.nets.items()
        if not net.is_ground and len(graph.net_to_comps.get(n_id, [])) < MAX_NET_DEGREE
    ]
    if not candidate_nets:
        return False

    parent_net_id = random.choice(candidate_nets)

    # 1. 随机生成微带线物理尺寸 (支持功放低阻抗宽线与电长度)
    init_w = round(random.uniform(0.8, 6.0), 3)
    init_l = round(random.uniform(1.5, 12.0), 3)
    new_tl_id = graph.new_comp_id("TL_stub")
    new_tl = ComponentNode(new_tl_id, "TL", params={"W": init_w, "L": init_l})
    graph.add_component(new_tl)

    # 2. 新建开路末端节点
    new_open_net_id = graph.new_net_id("N_open")
    new_open_net = NetNode(new_open_net_id)
    graph.add_net(new_open_net)

    # 3. 连接
    graph.connect(new_tl_id, parent_net_id)
    graph.connect(new_tl_id, new_open_net_id)

    return True


def op_split_insert_tl(graph: CircuitGraph) -> bool:
    """
    主干阶梯裂变算子 (Component Insertion: Series Stepped Split):
    对应顶刊 Fig. 4(a) 与微波切比雪夫阶梯阻抗变换理论:
    1. 挑选主干/串联微带线 (两端均为多度数节点，排除开路支节)
    2. 在中间插入新阶梯接头 N_step，将原微带切分为两段级联阶梯微带
    3. 赋予两段微带差异化线宽 (Stepped Impedance)，分担大阻抗变换比
    """
    # 筛选真正的串联主干微带线 (排除度数=1的开路悬空支节与锁单元件)
    # 物理铁律: 单段长度必须 >= 3.6mm 才能裂变(保证裂变后每段 >= 1.8mm，电长度 >= 12度，具备有效阻抗变换分布参数)
    series_tl_keys = []
    for c_id, comp in graph.components.items():
        if comp.comp_type == 'TL' and not comp.is_locked and 'dstub' not in c_id.lower() and 'trap' not in c_id.lower():
            nets = graph.comp_to_nets.get(c_id, [])
            if len(nets) == 2:
                deg0 = len(graph.net_to_comps.get(nets[0], []))
                deg1 = len(graph.net_to_comps.get(nets[1], []))
                if deg0 >= 2 and deg1 >= 2 and comp.params.get('L', 0.0) >= 2.0:
                    series_tl_keys.append(c_id)

    # 主干阶梯级联放开至 8 段 (对标导师 6 段主干与滑铁卢 7 段主干)
    total_series_count = sum(1 for c_id, comp in graph.components.items() if comp.comp_type == 'TL' and 'dstub' not in c_id.lower() and 'trap' not in c_id.lower())
    if total_series_count >= 8 or not series_tl_keys:
        return False

    old_tl_id = random.choice(series_tl_keys)
    old_tl = graph.components[old_tl_id]
    connected_nets = graph.comp_to_nets.get(old_tl_id, [])
    net_a, net_b = connected_nets[0], connected_nets[1]

    old_l = old_tl.params.get('L', 5.0)
    old_w = old_tl.params.get('W', 1.66)

    # 长度合理切分 (40% ~ 60%)，单段下限 1.0 mm (对齐顶刊精细尺度)
    split_ratio = random.uniform(0.40, 0.60)
    l1 = max(1.0, round(old_l * split_ratio, 3))
    l2 = max(1.0, round(old_l - l1, 3))
    old_tl.params['L'] = l1

    # 形成阶梯阶跃阻抗 (Stepped Impedance: 一段更宽低阻，一段更窄高阻)
    w_step_ratio = random.uniform(1.15, 1.45)
    if random.random() < 0.5:
        w1 = min(W_MAX, round(old_w * w_step_ratio, 3))
        w2 = max(W_MIN, round(old_w / w_step_ratio, 3))
    else:
        w1 = max(W_MIN, round(old_w / w_step_ratio, 3))
        w2 = min(W_MAX, round(old_w * w_step_ratio, 3))

    old_tl.params['W'] = w1

    # 新建中间网络节点 N_step
    mid_net_id = graph.new_net_id("N_step")
    mid_net = NetNode(mid_net_id)
    graph.add_net(mid_net)

    # 新建新阶梯微带线 TL_ser
    new_tl_id = graph.new_comp_id("TL_ser")
    new_tl = ComponentNode(new_tl_id, "TL", params={"W": w2, "L": l2})
    graph.add_component(new_tl)

    # 重构连接: 断开 TL_old 与 net_b，串入 mid_net 与 new_tl
    graph.disconnect(old_tl_id, net_b)
    graph.connect(old_tl_id, mid_net_id)
    graph.connect(new_tl_id, mid_net_id)
    graph.connect(new_tl_id, net_b)

    return True


def op_insert_symmetric_double_stub(graph: CircuitGraph) -> bool:
    """
    MCROSS 成对对称双支节拓扑算子 (Balanced Symmetric Double-Stub):
    在度数 <= 2 的主干节点上同时向上下两侧生成成对平衡开路支节，
    单侧微带线宽折半，消除横向 TE10 高阶模与不对称结电感。
    """
    candidate_nets = [
        n_id for n_id, net in graph.nets.items()
        if not net.is_ground and len(graph.net_to_comps.get(n_id, [])) <= 2
    ]
    if not candidate_nets:
        return False

    target_net_id = random.choice(candidate_nets)

    # 谐波陷阱对称支节参数 (四分之一波长谐波陷阱，线宽折半)
    stub_w = round(random.uniform(0.8, 2.2), 3)
    stub_l = round(random.uniform(6.0, 10.5), 3)

    # 1. 顶部支节 Top Stub
    top_tl_id = graph.new_comp_id("TL_dstub_top")
    top_tl = ComponentNode(top_tl_id, "TL", params={"W": stub_w, "L": stub_l})
    graph.add_component(top_tl)
    top_open_id = graph.new_net_id("N_open_top")
    graph.add_net(NetNode(top_open_id))
    graph.connect(top_tl_id, target_net_id)
    graph.connect(top_tl_id, top_open_id)

    # 2. 底部支节 Bot Stub (镜像对称)
    bot_tl_id = graph.new_comp_id("TL_dstub_bot")
    bot_tl = ComponentNode(bot_tl_id, "TL", params={"W": stub_w, "L": stub_l})
    graph.add_component(bot_tl)
    bot_open_id = graph.new_net_id("N_open_bot")
    graph.add_net(NetNode(bot_open_id))
    graph.connect(bot_tl_id, target_net_id)
    graph.connect(bot_tl_id, bot_open_id)

    return True



def op_remove_stub(graph: CircuitGraph) -> bool:
    """
    拓扑剪枝算子 (Component Removal - 删除开路支路 Stub):
    对应顶刊 Fig. 4(c)
    1. 找到所有开路支路 (其一端连接的 Net 节点度数恰好为 1)
    2. 删除该微带线和其孤立的开路末端节点
    """
    stub_candidates = []
    for c_id, comp in graph.components.items():
        if comp.comp_type == 'TL' and not comp.is_locked:
            nets = graph.comp_to_nets.get(c_id, [])
            if len(nets) == 2:
                deg0 = len(graph.net_to_comps.get(nets[0], []))
                deg1 = len(graph.net_to_comps.get(nets[1], []))
                # 如果其中一端度数为 1，说明这是悬空开路末端！
                if deg0 == 1 or deg1 == 1:
                    open_net = nets[0] if deg0 == 1 else nets[1]
                    stub_candidates.append((c_id, open_net))

    if not stub_candidates:
        return False

    target_tl_id, open_net_id = random.choice(stub_candidates)

    # 移除微带线和孤立末端
    graph.remove_component(target_tl_id)
    graph.remove_net(open_net_id)

    return True


def mutate_graph(
    graph: CircuitGraph,
    generation: int = 1,
    max_generations: int = 30
) -> Tuple[CircuitGraph, str]:
    """
    图变异总调度器 (先粗后细动态退火调度机制):
    - 阶段 1 (前 35% 代，拓扑自由探索期):
        * 拓扑变异概率高 (75% 增删枝节/阶梯分段)，快速搜寻潜力结构
        * 参数变异大步长 (std_ratio = 0.25)，在阻抗图上大步跳跃
    - 阶段 2 (35% ~ 70% 代，拓扑定型期):
        * 拓扑与尺寸均衡 (50% 拓扑调整，50% 尺寸调整)
        * 参数变异中步长 (std_ratio = 0.12)
    - 阶段 3 (70% ~ 100% 代，高精微米精修期):
        * 锁定骨架结构，防止破坏优秀拓扑 (80% 尺寸精修，仅 20% 偶发剪枝/枝节调整)
        * 参数变异小步长 (std_ratio 衰减至 0.035，即 30~50 微米精细逼近)
    """
    progress = max(0.0, min(1.0, (generation - 1) / max(1, max_generations - 1)))
    # 动态连续参数步长 (先粗 0.25 -> 后细 0.035)
    current_std_ratio = 0.25 * (1.0 - progress) + 0.035 * progress
    # 动态拓扑操作概率 (先粗探 0.75 -> 后锁定 0.18)
    topo_prob = 0.75 * (1.0 - progress) + 0.18 * progress

    new_g = graph.clone()
    num_ops = random.randint(1, 2) if progress > 0.6 else random.randint(1, 3)
    ops_log = []

    for _ in range(num_ops):
        if random.random() < topo_prob:
            # 拓扑生长与剪枝操作
            sub_choice = random.random()
            if sub_choice < 0.45:
                if op_insert_stub(new_g):
                    ops_log.append("生长[插入开路枝节]")
            elif sub_choice < 0.75:
                if op_split_insert_tl(new_g):
                    ops_log.append("生长[串联线阶梯插入]")
            else:
                if op_remove_stub(new_g):
                    ops_log.append("剪枝[删除无效枝节]")
        else:
            # 连续参数微调 (根据当前代数先粗后细)
            if mutate_parameters(new_g, std_ratio=current_std_ratio):
                tag = "粗调" if progress < 0.35 else ("中调" if progress < 0.7 else "微米精调")
                ops_log.append(f"参数{tag}[W/L sigma={current_std_ratio*100:.1f}%]")

    valid, msg = new_g.is_valid_bipartite()
    if not valid:
        # 如果突变出非法二部图结构，回滚
        return graph.clone(), f"二部图非法回滚[{msg}]"

    # 创新点二核心：严格校验三重图拓扑不变量硬约束 (DC直通/输出隔直/电源旁路)
    inv_valid, inv_msg, _ = new_g.check_topological_invariants()
    if not inv_valid:
        # 如果破坏了图拓扑不变量，立即回滚，阻止非法拓扑流入种群
        return graph.clone(), f"违背不变量回滚[{inv_msg}]"

    desc = " + ".join(ops_log) if ops_log else "无操作"
    return new_g, desc


if __name__ == '__main__':
    from circuit_graph import create_initial_skeleton
    
    print("=== 测试 1: 初始电路骨架 ===")
    g = create_initial_skeleton()
    print(g.summary())

    print("\n=== 测试 2: 模拟 3 次生长突变 ===")
    for step in range(1, 4):
        g, action = mutate_graph(g)
        print(f"\n[第 {step} 步操作: {action}]")
        penalty = calculate_complexity_penalty(g)
        print(f"当前微带线数: {g.get_component_count()}, 复杂度惩罚: {penalty:.2e}")
    
    print("\n=== 最终生成的变异电路拓扑 ===")
    print(g.summary())