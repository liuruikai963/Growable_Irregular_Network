"""按各段主干比例和末端延长范围生成支路，逐个交由统一评价。"""
import math
import time

import config
from ads_simulator import PassiveBudgetExhausted, passive_budget_usage
from board_geometry import prepare_geometry_seed, validate_geometry
from microstrip import lambda_g_mm
from passive_growth_operators import split_trunk, attach_stepped_stub, append_offset_stub


def branch_candidates(graph, role, generation, ordered, evaluator, baseline, equivalent, on_event):
    """沿晶体管至外端依次遍历每段主干，返回全部可行候选。"""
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
        print(f'[{role}] 支路候选：{kind} {position:.3f} mm，开始构建', flush=True)
        try:
            candidate = graph.clone()
            if kind == 'internal':
                node, tail = split_trunk(candidate, component, value if direction else 1-value, generation)
                validate_geometry(candidate, role)
                if not equivalent(baseline, evaluator.evaluate(candidate)):
                    raise ValueError('拆分前后响应超差')
            for side in (-1, 1):
                attempt = candidate.clone()
                try:
                    if kind == 'internal':
                        root, tip = attach_stepped_stub(attempt, node, generation, side=side)
                        ids = [component, tail, root, tip]
                    else:
                        offset, root, tip = append_offset_stub(attempt, role, generation, value, side=side)
                        ids = [offset, root, tip]
                    prepare_geometry_seed(attempt, role)
                    validate_geometry(attempt, role)
                    break
                except ValueError:
                    continue
            else:
                raise ValueError('两侧支路均无法满足几何条件')
            yield dict(graph=attempt, ids=ids, position=position, location=kind,
                       component=component,
                       fraction=value if kind == 'internal' else None,
                       offset_length=value if kind == 'extension' else None,
                       side=side, started=tick, calls_before=calls)
        except PassiveBudgetExhausted:
            raise
        except ValueError as exc:
            on_event(dict(action='branch_location', success=False, location=kind,
                          component=component, fraction=value if kind == 'internal' else None,
                          position_mm=position, detail=str(exc),
                          elapsed_sec=time.monotonic()-tick,
                          solver_calls=passive_budget_usage()[1]-calls))
