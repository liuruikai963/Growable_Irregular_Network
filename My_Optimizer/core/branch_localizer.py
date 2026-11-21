# -*- coding: utf-8 -*-
"""按各段主干比例、阶梯原生节点、已有 MTEE 升级 MCROSS 和末端延长范围生成支路，基于真实网络探针搜索最优尺寸，逐个交由统一评价。"""
import math
import time
import uuid

import config
from ads_simulator import PassiveBudgetExhausted, passive_budget_usage
from board_geometry import prepare_geometry_seed, validate_geometry
from microstrip import lambda_g_mm
from passive_growth_operators import split_trunk, attach_single_stub
from branch_predictor import search_optimal_branch_dimensions


def branch_candidates(graph, role, generation, ordered, evaluator, baseline, equivalent, on_event, *, search_options=None):
    """沿晶体管至外端依次遍历每段主干，利用真实网络探针搜索尺寸，返回全部可行候选。"""
    if not ordered:
        return
    from network_contract import port_net
    start = port_net(graph, 'gate' if role == 'in' else 'drain')
    current = start
    total = 0.0
    segments = []
    for cid in ordered:
        nodes = graph.comp_to_nets[cid]
        if role == 'in' and current not in nodes and 'R_Stab' in graph.components:
            rc_nodes=graph.comp_to_nets['R_Stab']
            if current in rc_nodes:
                current=next(n for n in rc_nodes if n != current)
        if current not in nodes:
            raise ValueError('主干顺序与晶体管参考面不连通')
        length = float(graph.components[cid].params['L'])
        if not math.isfinite(length) or length <= 0:
            raise ValueError('主干长度无效')
        forward = nodes[0] == current
        segments.append((cid, total, length, forward))
        current = nodes[1] if forward else nodes[0]
        total += length

    trials = []

    # 1. 阶梯交界原生节点 (Degree=2 -> Degree=3 MTEE) 与 已有 MTEE 升级 MCROSS (Degree=3 -> Degree=4 MCROSS)
    junction_nodes = []
    for i in range(len(ordered) - 1):
        c1, c2 = ordered[i], ordered[i + 1]
        shared = set(graph.comp_to_nets[c1]) & set(graph.comp_to_nets[c2])
        for n in shared:
            if n != start:
                junction_nodes.append((n, c1, c2))

    for n, c1, c2 in junction_nodes:
        tls_at_n = [c for c in graph.net_to_comps.get(n, []) if graph.components[c].comp_type == 'TL']
        existing_branches = [c for c in tls_at_n if any(k in c.lower() for k in ('bias', 'sis_root', 'stub', 'trap'))]
        idx2 = ordered.index(c2)
        pos = sum(float(graph.components[c].params['L']) for c in ordered[:idx2])

        if len(existing_branches) == 0:
            # 原生阶梯节点 (Degree=2)，零切分挂接首根支路升级为 MTEE 3 端口
            trials.append(('step_junction', n, pos, None, None))
        elif len(existing_branches) == 1:
            # 既有 MTEE 节点 (Degree=3)，允许在已有支路对面反向挂接第 2 根支路升级为 MCROSS 4 端口
            ex_side = int(graph.components[existing_branches[0]].params.get('layout_side', -1))
            opp_side = -ex_side
            trials.append(('cross_junction', n, pos, existing_branches[0], opp_side))
        else:
            # 已有 2 根支路 (Degree=4)，绝对硬性物理拦截（绝无 5 端口）
            continue

    # 2. 内部切分自适应动态剪枝 (短线跳过，中线切1/2，长线全开)
    for cid, offset, segment_length, direction in segments:
        if segment_length < 2.0:
            fractions = ()
        elif segment_length < 3.0:
            fractions = (0.5,)
        else:
            fractions = config.PASSIVE_BRANCH_SPLIT_FRACTIONS

        for f in fractions:
            if 0 < f < 1:
                trials.append(('internal', float(f), offset + float(f) * segment_length, cid, direction))

    # 3. 末端延伸黄金三点离散探索 (0.25, 0.50, 0.75 lambda_g)
    last = ordered[-1]
    center = math.sqrt(config.TARGET_BAND[0] * config.TARGET_BAND[1])
    upper = lambda_g_mm(center, float(graph.components[last].params['W'])) / 4
    lower = float(getattr(config, 'TL_MIN_LENGTH_MM', 1.00))
    if upper >= lower and not (role == 'in' and not graph.net_to_comps.get('net_src_rf')):
        trials += [('extension', lower + float(f) * (upper - lower),
                    total + lower + float(f) * (upper - lower), None, None)
                   for f in config.PASSIVE_BRANCH_EXTENSION_FRACTIONS if 0 <= f <= 1]

    for kind, value, position, component, direction in trials:
        tick = time.monotonic()
        calls = passive_budget_usage()[1]
        print(f'[{role}] 支路挂点：{kind} {position:.3f} mm，开始提取探针并搜索尺寸', flush=True)
        mode = 'geometry'
        geometry_started = tick
        geometry_sec = 0.0
        candidate_id = uuid.uuid4().hex

        def report(event):
            on_event(dict(event, generation=generation, location=kind, position_mm=position,
                          candidate_id=candidate_id))
        report(dict(action='branch_location_start', status='started'))
        try:
            candidate = graph.clone()
            if kind == 'internal':
                node, tail = split_trunk(candidate, component, value if direction else 1 - value, generation)
                validate_geometry(candidate, role)
                geometry_sec += time.monotonic() - geometry_started
                mode = 'solver'
                split_response = evaluator.evaluate(candidate)
                mode = 'geometry'
                geometry_started = time.monotonic()
                if not equivalent(baseline, split_response):
                    raise ValueError('拆分前后响应超差')
                tap_node = node
            elif kind in ('step_junction', 'cross_junction'):
                tap_node = value  # value 即节点名称
            else:
                # 末端延伸挂点：先在 candidate 上增加延伸线
                from circuit_graph import ComponentNode, NetNode
                from physics_guided_operators import _get_ordered_gate_trunk_tls, _get_ordered_trunk_tls
                ordered_tls = _get_ordered_gate_trunk_tls(candidate) if role == 'in' else _get_ordered_trunk_tls(candidate)
                end_net = 'net_src_rf' if role == 'in' else 'N_main_rf'
                last_comp = ordered_tls[-1]
                offset_start_net = candidate.new_net_id('N_offset_start')
                candidate.add_net(NetNode(offset_start_net))
                moved_cids = [last_comp] + [c for c in candidate.net_to_comps[end_net]
                                            if c != last_comp and candidate.components[c].comp_type == 'TL'
                                            and any(k in c.lower() for k in ('bias', 'sis_root', 'stub', 'trap'))]
                for c in moved_cids:
                    candidate.disconnect(c, end_net)
                    candidate.connect(c, offset_start_net)
                offset_tl_id = candidate.new_comp_id('TL_offset')
                candidate.add_component(ComponentNode(
                    offset_tl_id, 'TL',
                    {'W': float(candidate.components[last_comp].params['W']), 'L': float(value)},
                    birth_generation=generation
                ))
                candidate.connect(offset_tl_id, offset_start_net)
                candidate.connect(offset_tl_id, end_net)
                tap_node = end_net

            # 基于真实网络二端口探针数值搜索出该挂点的最佳物理尺寸起点
            geometry_sec += time.monotonic() - geometry_started
            mode = 'probe'
            options = dict(search_options, on_event=report) if search_options is not None else {}
            eval_target = getattr(evaluator, 'target', None)
            if eval_target is None:
                if role == 'in':
                    from gate_target_guard import extract_gate_z_trajectory
                    from network_contract import source_targets_at_gate
                    eval_target = source_targets_at_gate(extract_gate_z_trajectory(verbose=False)['trajectory'])
                else:
                    from target_guard import ensure_target
                    eval_target = ensure_target()
            dim_res = search_optimal_branch_dimensions(
                candidate, role, tap_node, eval_target,
                run_prefix=f"{role}_{kind}_{candidate_id[:12]}", **options)
            report(dict(action='branch_scan_complete', status='completed', scan=dim_res))
            mode = 'geometry'
            geometry_started = time.monotonic()
            w_s = dim_res.get("w_stub", dim_res.get("w_root"))
            l_s = dim_res.get("l_stub", dim_res.get("l_root"))
            print(f'[{role}]   -> 挂点 [{kind} {position:.3f} mm] 单段支路探针尺寸搜索完成: '
                  f'Wstub={w_s}mm, Lstub={l_s}mm | '
                  f'预测最差距离={dim_res["predicted_max_distance"]:.4f}, '
                  f'试算={dim_res["numeric_search_count"]}次, '
                  f'探针耗时={dim_res["probe_time_sec"]:.2f}s, 搜索耗时={dim_res["search_time_sec"]:.2f}s', flush=True)

            side_errors = []
            allowed_sides = (direction,) if kind == 'cross_junction' else (-1, 1)

            for side in allowed_sides:
                attempt = candidate.clone()
                try:
                    if kind == 'internal':
                        stub_id = attach_single_stub(attempt, tap_node, generation, side=side, dimensions=dim_res)
                        ids = [stub_id, component, tail]
                    elif kind == 'step_junction':
                        stub_id = attach_single_stub(attempt, tap_node, generation, side=side, dimensions=dim_res)
                        ids = [stub_id]
                    elif kind == 'cross_junction':
                        stub_id = attach_single_stub(attempt, tap_node, generation, side=side, dimensions=dim_res)
                        ids = [stub_id, component]
                    else:
                        stub_id = attach_single_stub(attempt, tap_node, generation, side=side, dimensions=dim_res)
                        ids = [stub_id, offset_tl_id]
                    prepare_geometry_seed(attempt, role)
                    validate_geometry(attempt, role)
                    break
                except ValueError as exc:
                    side_errors.append(f'{side}: {exc}')
                    continue
            else:
                raise ValueError('两侧支路均无法满足几何条件: ' + '; '.join(side_errors))

            report(dict(action='branch_location_ready', status='prepared', dimensions={'W': w_s, 'L': l_s},
                        solver_calls=passive_budget_usage()[1] - calls,
                        geometry_sec=geometry_sec + time.monotonic() - geometry_started))
            yield dict(graph=attempt, ids=ids, position=position, location=kind, candidate_id=candidate_id,
                       component=component,
                       fraction=value if kind == 'internal' else None,
                       offset_length=value if kind == 'extension' else None,
                       side=side, started=tick, calls_before=calls,
                       predicted_dimensions=dim_res,
                       predicted_max_distance=dim_res["predicted_max_distance"],
                       predicted_points=dim_res["predicted_points"])
        except PassiveBudgetExhausted:
            report(dict(action='branch_location_budget_stop', phase=mode))
            raise
        except Exception as exc:
            if mode != 'geometry' or not isinstance(exc, ValueError):
                report(dict(action='branch_location_error', status='error',
                            phase=mode, error_type=type(exc).__name__, error=str(exc)))
                raise
            print(f'[{role}] 支路候选被拒 [{kind} {position:.3f} mm]: {exc}', flush=True)
            report(dict(action='branch_location', success=False, status='geometry_rejected',
                          component=component, fraction=value if kind == 'internal' else None, detail=str(exc),
                          elapsed_sec=time.monotonic() - tick,
                          geometry_sec=geometry_sec + time.monotonic() - geometry_started,
                          solver_calls=passive_budget_usage()[1] - calls))
