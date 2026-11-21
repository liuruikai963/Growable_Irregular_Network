"""可重复生长的无源拓扑操作；评价与接纳由调用方完成。"""
import math

import config
from circuit_graph import ComponentNode, NetNode
from microstrip import lambda_g_mm, z0_from_w


def _component_id(graph, prefix):
    while True:
        candidate = graph.new_comp_id(prefix)
        if candidate not in graph.components:
            return candidate


def _net_id(graph, prefix):
    while True:
        candidate = graph.new_net_id(prefix)
        if candidate not in graph.nets:
            return candidate


def split_trunk(graph, component_id, fraction, generation):
    """在现有线段内部建节点；先仅分段，保持线宽及中心线总长。"""
    original = graph.components[component_id]
    nodes = list(graph.comp_to_nets[component_id])
    if original.is_locked or original.params.get('interface_role'):
        raise ValueError(f'固定接口不可拆分: {component_id}')
    if original.comp_type != 'TL' or len(nodes) != 2 or not 0 < fraction < 1:
        raise ValueError('主干分段对象或位置无效')
    length = float(original.params['L'])
    first, second = length * fraction, length * (1 - fraction)
    min_l = float(getattr(config, 'TL_MIN_LENGTH_MM', 1.00))
    if min(first, second) < min_l - 1e-9:
        raise ValueError(f'分段长度 {min(first, second):.4f} mm 小于工程物理下限 {min_l:.2f} mm')
    node = _net_id(graph, 'N_branch_tap')
    second_id = _component_id(graph, 'TL_split')
    graph.add_net(NetNode(node))
    graph.disconnect(component_id, nodes[1])
    graph.connect(component_id, node)
    original.params['L'] = first
    params = dict(original.params, L=second)
    graph.add_component(ComponentNode(second_id, 'TL', params, birth_generation=generation))
    graph.connect(second_id, node)
    graph.connect(second_id, nodes[1])
    return node, second_id


def attach_stepped_stub(graph, node, generation, side=-1, dimensions=None):
    """在已选主干节点接入新的两段开路支节，不覆盖已有支路。
    支持显式传入由真实网络探针搜索出的物理尺寸起点 (w_root, l_root, w_tip, l_tip)。"""
    if side not in (-1,1):
        raise ValueError('支路方向必须为 -1 或 1')
    if node not in graph.nets:
        raise ValueError('支节连接节点不存在')
    main = [cid for cid in graph.net_to_comps[node]
            if graph.components[cid].comp_type == 'TL'
            and not any(k in cid.lower() for k in ('bias', 'vgs', 'sis', 'stub', 'trap'))]
    branches = [cid for cid in graph.net_to_comps[node]
                if graph.components[cid].comp_type == 'TL' and cid not in main]
    has_terminal = any(graph.components[c].comp_type in ('Port','C','R') for c in graph.net_to_comps[node])
    if (len(main) != 2 and not (len(main) == 1 and has_terminal)) or branches:
        raise ValueError('挂接点须为主干节点且无现有支路')

    if dimensions:
        w_root = float(dimensions['w_root'])
        l_root = float(dimensions['l_root'])
        w_tip = float(dimensions['w_tip'])
        l_tip = float(dimensions['l_tip'])
    else:
        center = math.sqrt(float(config.TARGET_BAND[0]) * float(config.TARGET_BAND[1]))
        harmonic = 2 * center
        w_root = float(getattr(config, 'TL_MIN_WIDTH_MM', 1.00))
        cutoff = 299.792458 / (4 * (2 * config.TARGET_BAND[1]) * math.sqrt(config.SUB_ER)) * 0.82
        w_tip = max(2.0, min(cutoff, 4.5))
        theta = math.atan(math.sqrt(z0_from_w(w_tip) / z0_from_w(w_root)))
        l_root = theta * lambda_g_mm(harmonic, w_root) / (2 * math.pi)
        l_tip = theta * lambda_g_mm(harmonic, w_tip) / (2 * math.pi)

    root_id = _component_id(graph, 'TL_sis_root')
    tip_id = _component_id(graph, 'TL_sis_pad')
    mid = _net_id(graph, 'N_sis_mid')
    end = _net_id(graph, 'N_sis_open')
    for n in (mid, end):
        graph.add_net(NetNode(n))
    for cid, width, length, a, b in ((root_id, w_root, l_root, node, mid),
                                    (tip_id, w_tip, l_tip, mid, end)):
        graph.add_component(ComponentNode(cid, 'TL', {'W': width, 'L': length, 'layout_side':side},
                                          birth_generation=generation))
        graph.connect(cid, a)
        graph.connect(cid, b)
    return root_id, tip_id


def attach_single_stub(graph, node, generation, side=-1, dimensions=None):
    """在已选主干节点接入新的一段普通开路微带支路 (Ws, Ls)，替代两段阶梯结构。
    严格对齐《版本35计划》第 4.1 节。"""
    if side not in (-1, 1):
        raise ValueError('支路方向必须为 -1 或 1')
    if node not in graph.nets:
        raise ValueError('支节连接节点不存在')
    main = [cid for cid in graph.net_to_comps[node]
            if graph.components[cid].comp_type == 'TL'
            and not any(k in cid.lower() for k in ('bias', 'vgs', 'sis', 'stub', 'trap'))]
    branches = [cid for cid in graph.net_to_comps[node]
                if graph.components[cid].comp_type == 'TL' and cid not in main]
    has_terminal = any(graph.components[c].comp_type in ('Port', 'C', 'R') for c in graph.net_to_comps[node])
    if (len(main) != 2 and not (len(main) == 1 and has_terminal)) or len(branches) > 1:
        raise ValueError('挂接点须为可容纳支路的主干节点')
    if branches and (len(main) != 2 or side != -int(graph.components[branches[0]].params.get('layout_side', -1))):
        raise ValueError('第二根支路需接在两段主干交界处的对侧')

    if dimensions:
        w_stub = float(dimensions.get('w_stub', dimensions.get('w_root', 1.5)))
        l_stub = float(dimensions.get('l_stub', dimensions.get('l_root', 4.0)))
    else:
        w_stub = float(getattr(config, 'TL_MIN_WIDTH_MM', 1.00))
        center = math.sqrt(float(config.TARGET_BAND[0]) * float(config.TARGET_BAND[1]))
        l_stub = lambda_g_mm(center, w_stub) / 4.0

    # 命名仍使用 TL_sis 前缀，无缝兼容 board_geometry 的支路布局与触点识别
    stub_id = _component_id(graph, 'TL_sis_stub')
    end = _net_id(graph, 'N_sis_open')
    graph.add_net(NetNode(end))
    graph.add_component(ComponentNode(stub_id, 'TL', {'W': w_stub, 'L': l_stub, 'layout_side': side},
                                      birth_generation=generation))
    graph.connect(stub_id, node)
    graph.connect(stub_id, end)
    return stub_id


def append_offset_stub(graph, role, generation, length, side=-1, dimensions=None):
    """在末端新增偏移线与支路，保持已有支路连接到原主干端面。"""
    from physics_guided_operators import _get_ordered_gate_trunk_tls, _get_ordered_trunk_tls
    ordered = _get_ordered_gate_trunk_tls(graph) if role == 'in' else _get_ordered_trunk_tls(graph)
    if not ordered:
        raise ValueError('找不到可延长的主干')
    end = 'net_src_rf' if role == 'in' else 'N_main_rf'
    last = ordered[-1]
    if end not in graph.comp_to_nets[last]:
        raise ValueError('主干末端与外部接口不一致')
    mid = _net_id(graph,'N_offset_start')
    graph.add_net(NetNode(mid))
    moved = [last] + [cid for cid in graph.net_to_comps[end]
        if cid != last and graph.components[cid].comp_type == 'TL'
        and any(k in cid.lower() for k in ('sis_root','stub','trap'))]
    for cid in moved:
        graph.disconnect(cid,end)
        graph.connect(cid,mid)
    width = float(graph.components[last].params['W'])
    length = float(length)
    if not math.isfinite(length) or length <= 0:
        raise ValueError('偏移线长度必须为正')
    offset = _component_id(graph,'TL_offset')
    graph.add_component(ComponentNode(offset,'TL',{'W':width,'L':length},birth_generation=generation))
    graph.connect(offset,mid)
    graph.connect(offset,end)
    root,tip=attach_stepped_stub(graph,end,generation,side=side,dimensions=dimensions)
    return offset,root,tip
