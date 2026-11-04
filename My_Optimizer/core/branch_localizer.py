"""按各段主干比例和末端延长范围生成支路，基于真实网络探针搜索最优尺寸，逐个交由统一评价。"""
import math
import time

import config
from ads_simulator import PassiveBudgetExhausted, passive_budget_usage
from board_geometry import prepare_geometry_seed, validate_geometry
from microstrip import lambda_g_mm
from passive_growth_operators import split_trunk, attach_single_stub, attach_stepped_stub, append_offset_stub
from branch_predictor import search_optimal_branch_dimensions


def branch_candidates(graph, role, generation, ordered, evaluator, baseline, equivalent, on_event):
    """沿晶体管至外端依次遍历每段主干，利用真实网络探针搜索尺寸，返回全部可行候选。"""
    if not ordered:
        return
    start = 'net_tee11' if role == 'in' else 'N_drain'
    if start not in graph.nets:
        from network_contract import port_net
        start = port_net(graph, 'gate' if role == 'in' else 'drain')
    current = start
    total = 0.0
    segments = []
    for cid in ordered:
        nodes = graph.comp_to_nets[cid]
        if current not in nodes:
            raise ValueError('主干顺序与晶体管参考面不连通')
        length = float(graph.components[cid].params['L'])
        if not math.isfinite(length) or length <= 0:
            raise ValueError('主干长度无效')
        forward = nodes[0] == current
        segments.append((cid, total, length, forward))
        current = nodes[1] if forward else nodes[0]
        total += length
    last = ordered[-1]
    center = math.sqrt(config.TARGET_BAND[0] * config.TARGET_BAND[1])
    upper = lambda_g_mm(center, float(graph.components[last].params['W'])) / 4
    lower = max(config.TL_MIN_WIDTH_MM, 0.85) + config.TL_DIMENSION_RESOLUTION_MM
    trials = [('internal', float(f), offset + float(f) * segment_length, cid, direction)
              for cid, offset, segment_length, direction in segments
              for f in config.PASSIVE_BRANCH_SPLIT_FRACTIONS if 0 < f < 1]
    if upper >= lower:
        trials += [('extension', lower + float(f) * (upper-lower),
                    total + lower + float(f) * (upper-lower), None, None)
                   for f in config.PASSIVE_BRANCH_EXTENSION_FRACTIONS if 0 <= f <= 1]
    for kind, value, position, component, direction in trials:
        tick = time.monotonic()
        calls = passive_budget_usage()[1]
        print(f'[{role}] 支路挂点：{kind} {position:.3f} mm，开始提取探针并搜索尺寸', flush=True)
        try:
            candidate = graph.clone()
            if kind == 'internal':
                node, tail = split_trunk(candidate, component, value if direction else 1-value, generation)
                validate_geometry(candidate, role)
                if not equivalent(baseline, evaluator.evaluate(candidate)):
                    raise ValueError('拆分前后响应超差')
                tap_node = node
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
                                            and any(k in c.lower() for k in ('sis_root', 'stub', 'trap'))]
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
            dim_res = search_optimal_branch_dimensions(
                candidate, role, tap_node, evaluator.target,
                run_prefix=f"{role}_{kind}_{int(position*10)}"
            )
            w_s = dim_res.get("w_stub", dim_res.get("w_root"))
            l_s = dim_res.get("l_stub", dim_res.get("l_root"))
            print(f'[{role}]   -> 挂点 [{kind} {position:.3f} mm] 单段支路探针尺寸搜索完成: '
                  f'Wstub={w_s}mm, Lstub={l_s}mm | '
                  f'预测最差距离={dim_res["predicted_max_distance"]:.4f}, '
                  f'试算={dim_res["numeric_search_count"]}次, '
                  f'探针耗时={dim_res["probe_time_sec"]:.2f}s, 搜索耗时={dim_res["search_time_sec"]:.2f}s', flush=True)

            side_errors = []
            for side in (-1, 1):
                attempt = candidate.clone()
                try:
                    if kind == 'internal':
                        stub_id = attach_single_stub(attempt, tap_node, generation, side=side, dimensions=dim_res)
                        ids = [stub_id, component, tail]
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

            yield dict(graph=attempt, ids=ids, position=position, location=kind,
                       component=component,
                       fraction=value if kind == 'internal' else None,
                       offset_length=value if kind == 'extension' else None,
                       side=side, started=tick, calls_before=calls,
                       predicted_dimensions=dim_res,
                       predicted_max_distance=dim_res["predicted_max_distance"],
                       predicted_points=dim_res["predicted_points"],
                       search_stats=dim_res)
        except PassiveBudgetExhausted:
            raise
        except ValueError as exc:
            print(f'[{role}] 支路候选被拒 [{kind} {position:.3f} mm]: {exc}', flush=True)
            on_event(dict(action='branch_location', success=False, location=kind,
                          component=component, fraction=value if kind == 'internal' else None,
                          position_mm=position, detail=str(exc),
                          elapsed_sec=time.monotonic()-tick,
                          solver_calls=passive_budget_usage()[1]-calls))
