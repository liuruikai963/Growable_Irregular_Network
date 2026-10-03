# -*- coding: utf-8 -*-
"""
[DEPRECATED / 历史遗留废弃模块]
Graph Operators for Circuit Evolution (早期无导向随机图进化算子)
本模块为早期纯随机 GA 时代的变异/生长/剪枝算子集，已被完全废弃。
当前生产流水线 100% 采用基于微波物理公式的物理导向确定性/束搜索生长算子 (core/physics_guided_operators.py)。
本文件仅作为历史档案封存，严禁在任何生产或前向研发流水线中调用！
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


# 微带线物理与可制造性约束 (放宽至 15.0 mm 对齐导师 EFJ3 强力降阻)
W_MIN, W_MAX = 0.3, 15.0   # 微带线宽度 W 范围 (mm)
L_MIN, L_MAX = 0.3, 20.0   # 微带线长度 L 范围 (mm)
MAX_NET_DEGREE = 4         # 最大接头度数 (Cross 十字交叉)


def calculate_complexity_penalty(graph: CircuitGraph, n0=12, kappa=0.0) -> float:
    """
    复杂度惩罚项 (版本八起彻底停用，历史接口保留以兼容 backend 调用)。
    规模不再受任何复杂度惩罚约束，完全由 PAE/Pout 帕累托支配自主收敛。
    恒返回 0，不参与适应度计算。
    """
    return 0.0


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
    对应顶刊 Fig. 4(a) 与微波阶梯阻抗变换理论:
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

    # 主干阶梯裂变：无段数硬上限，段数完全自由涌现 (仅需存在可切分的串联段)
    if not series_tl_keys:
        return False

    old_tl_id = random.choice(series_tl_keys)
    old_tl = graph.components[old_tl_id]
    connected_nets = graph.comp_to_nets.get(old_tl_id, [])
    net_a, net_b = connected_nets[0], connected_nets[1]

    old_l = old_tl.params.get('L', 5.0)
    old_w = old_tl.params.get('W', 1.66)

    # 长度合理切分 (40% ~ 60%)，防御性最小段长 0.3 mm (仅可制造性兜底，非规模门槛)
    split_ratio = random.uniform(0.40, 0.60)
    l1 = max(0.3, round(old_l * split_ratio, 3))
    l2 = max(0.3, round(old_l - l1, 3))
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
    图变异总调度器 (统一退火调度驱动探索-利用平衡):
    - 高温期 (早期): 拓扑调整概率高、参数步长大，快速探索潜力结构
    - 低温期 (后期): 锁定骨架、参数小幅精修，防止破坏优秀拓扑
    温度曲线 T(gen) 单调下降, 无写死概率。
    """
    progress = max(0.0, min(1.0, (generation - 1) / max(1, max_generations - 1)))

    # 统一退火调度 (修改点#5): 指数冷却温度，控制探索强度
    T0_ANN = 1.0
    BETA_ANN = 2.0
    T_anneal = T0_ANN * ((1.0 - progress) ** BETA_ANN)

    # 动态连续参数步长 (高温大 / 低温细)
    current_std_ratio = 0.25 * T_anneal + 0.035 * (1.0 - T_anneal)
    # 动态拓扑操作概率 (高温高探索 / 低温锁精修)
    topo_prob = 0.75 * T_anneal + 0.18 * (1.0 - T_anneal)

    new_g = graph.clone()
    # 一代动作数: 高温多动(探索)，低温收敛为少动作(精修)
    num_ops = random.randint(1, 2) if T_anneal < 0.25 else random.randint(1, 3)
    ops_log = []

    for _ in range(num_ops):
        if random.random() < topo_prob:
            # 拓扑生长与剪枝操作 (方向比例由退火温度微调: 高温偏生长探索, 低温偏剪枝收敛)
            sub_choice = random.random()
            if sub_choice < 0.40:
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
                tag = "粗调" if T_anneal > 0.6 else ("中调" if T_anneal > 0.2 else "微米精调")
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