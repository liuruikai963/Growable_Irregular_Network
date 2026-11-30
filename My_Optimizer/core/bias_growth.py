"""逐段偏置：探针快速筛选，完整网络 ADS 验证。"""
import math
import time
import uuid

import numpy as np
import config
from ads_simulator import passive_budget_usage
from board_geometry import validate_geometry
from branch_predictor import extract_branch_probe_2port_s_parameters
from circuit_graph import ComponentNode, NetNode
from microstrip import lambda_g_mm, z0_from_w
from network_contract import prepare_junction_geometry
from target_guard import region_distance


def _line(z, f, w, length):
    z0 = z0_from_w(w)
    theta = 2 * math.pi * length / lambda_g_mm(f, w)
    c, s = math.cos(theta), math.sin(theta)
    den = z0*c + 1j*z*s
    if abs(den) < 1e-12:
        return complex(1e12, 0)
    return z0*(z*c + 1j*z0*s)/den


def _bias_cost(metrics):
    r = metrics.get('dc_feed_resistance_ohm')
    return (not metrics['dc_connected'], float('inf') if r is None else max(0.0, r-config.R_DC_MAX),
            max(0.0, metrics['isolation_db']-config.IN_S31_ISOLATION_MIN_DB),
            metrics['max_distance'], -metrics['min_matched_transfer_db'])


def _insert(graph, role, width, length, second=False):
    graph = graph.clone()
    start = 'net_tee11' if role == 'in' else 'N_main_rf'
    end = 'net_P_VGS' if role == 'in' else 'N_vdd_in'
    if second:
        middle = graph.new_net_id('N_bias_lp')
        graph.add_net(NetNode(middle))
        graph.disconnect('TL_bias', end)
        graph.connect('TL_bias', middle)
        cid = graph.new_comp_id('TL_bias_lp')
        start = middle
    else:
        cid = 'TL_bias'
    graph.add_component(ComponentNode(cid, 'TL', params={'W': float(width), 'L': float(length)}))
    graph.connect(cid, start)
    graph.connect(cid, end)
    prepare_junction_geometry(graph)
    return graph


def grow_bias(graph, role, target, evaluator, tune_bias, on_event=None):
    """最多两段；不达标返回最优可用网络和明确状态，不伪装达标。"""
    started = time.monotonic()
    calls_before = (passive_budget_usage() or (0, 0))[1]
    tap = 'net_tee11' if role == 'in' else 'N_main_rf'
    freqs = [float(p['freq_ghz']) for p in target]
    fixed_bias=[c for c in graph.components.values() if c.params.get('interface_role') == f'{role}_bias_interface']
    if len(fixed_bias)!=1:
        raise ValueError(f'{role}: 偏置快速搜索需要唯一固定偏置接口')
    pad=fixed_bias[0]
    bypass=[c for c in graph.components.values() if c.params.get('interface_role') == f'{role}_bypass_interface']
    caps=[c for cid,c in graph.components.items() if c.comp_type=='C' and 'bypass' in cid.lower()]
    if len(bypass)!=1 or len(caps)!=1:
        raise ValueError(f'{role}: 偏置搜索需要唯一的去耦接口和电容')
    lengths = np.linspace(config.PASSIVE_BIAS_LENGTH_MIN_MM, config.PASSIVE_BIAS_LENGTH_MAX_MM,
                          config.PASSIVE_BIAS_LENGTH_POINTS)
    probes = {}
    probe_sec = 0.0
    for w in config.PASSIVE_BIAS_WIDTHS_MM:
        if on_event:
            on_event(dict(action='bias_probe', width_mm=w, status='started'))
        data, elapsed = extract_branch_probe_2port_s_parameters(graph, role, tap, w,
                                      run_prefix='bias_'+uuid.uuid4().hex[:12],probe_prefix='TL_bias_probe')
        if any(round(f, 2) not in data for f in freqs):
            raise ValueError('偏置探针缺少目标频点')
        probes[float(w)] = data
        probe_sec += elapsed
        if on_event:
            on_event(dict(action='bias_probe', width_mm=w, status='completed', elapsed_sec=elapsed))

    def search(widths, previous=None, base=None):
        ranked = []
        scan_start = time.monotonic()
        for index, w in enumerate(widths, 1):
            p = probes[float(w if previous is None else previous[0])]
            for length in lengths:
                errors, loading = [], []
                for item in target:
                    f = float(item['freq_ghz'])
                    z = _line(0j, f, float(pad.params['W']), float(pad.params['L']))
                    zcap = complex(0, -1/(2*math.pi*f*1e9*float(caps[0].params['C'])*1e-12))
                    zcap = _line(zcap, f, float(bypass[0].params['W']), float(bypass[0].params['L']))
                    z = 1/(1/z + 1/zcap) if abs(z)>1e-12 and abs(zcap)>1e-12 else 0j
                    z = _line(z, f, w, float(length))
                    if previous is not None:
                        z = _line(z, f, previous[0], previous[1])
                    gamma = (z-50)/(z+50)
                    s11,s12,s21,s22 = p[round(f, 2)]
                    den = 1-s22*gamma
                    if abs(den) < 1e-12:
                        break
                    gin = s11+s12*s21*gamma/den
                    if abs(1-gin) < 1e-12:
                        break
                    zin = 50*(1+gin)/(1-gin)
                    errors.append(region_distance(zin,item['region']))
                    loading.append(50/max(abs(z), 1e-12))
                if len(errors) == len(target):
                    score = (max(loading), max(errors), sum(errors)/len(errors))
                    ranked.append((score, float(w), float(length)))
            if on_event:
                on_event(dict(action='bias_scan', stage=1 if previous is None else 2,
                    width_mm=w, widths_completed=index, widths_planned=len(widths),
                    grid_points_completed=index*len(lengths), grid_points_planned=len(widths)*len(lengths)))
        for best in sorted(ranked):
            try:
                validate_geometry(_insert(base or graph, role, best[1], best[2], second=previous is not None), role)
                return best, time.monotonic()-scan_start
            except ValueError:
                continue
        raise ValueError('偏置尺寸搜索未产生几何合法、频点完整的候选')

    events = []
    first, scan_sec = search(config.PASSIVE_BIAS_WIDTHS_MM)
    candidate = _insert(graph, role, first[1], first[2])
    metrics = evaluator.evaluate(candidate)
    first_response = metrics.get('response')
    candidate, metrics = tune_bias(candidate, metrics, evaluator, role)
    # 已合格时也有限校正偏置，改善目标距离；任何退化都回退。
    def refine_valid(g, m):
        if _bias_cost(m)[:3] != (False, 0.0, 0.0):
            return g, m
        from srft_synthesizer import refine_complete_network
        trial = g.clone()
        ids = [k for k,c in trial.components.items() if c.comp_type == 'TL' and 'bias' in k.lower() and not c.is_locked]
        residual = refine_complete_network(trial, role, target, component_ids=ids,
                                          max_evals=config.PASSIVE_GROWTH_LOCAL_MAX_EVALS,
                                          run_prefix=uuid.uuid4().hex[:12])
        if math.isfinite(residual):
            updated = evaluator.evaluate(trial)
            if _bias_cost(updated) < _bias_cost(m):
                return trial, updated
        return g, m
    candidate, metrics = refine_valid(candidate, metrics)
    first_event = dict(action='bias_growth', stage=1, dimensions={'W':first[1], 'L':first[2]},
        ads_initial_response=first_response,
        final_dimensions={k:dict(W=c.params['W'],L=c.params['L']) for k,c in candidate.components.items() if c.comp_type == 'TL' and 'bias' in k.lower()},
        metrics={k:v for k,v in metrics.items() if k != 's_parameters'}, probe_calls=len(probes),
        probe_sec=probe_sec, scan_sec=scan_sec, scan_count=len(probes)*len(lengths),
        solver_calls=(passive_budget_usage() or (0, 0))[1]-calls_before,elapsed_sec=time.monotonic()-started)
    events.append(first_event)
    print(f'[{role}] 偏置第1段 W={first[1]:.3f} L={first[2]:.3f} mm 隔离={metrics["isolation_db"]:.2f} dB',flush=True)
    if on_event: on_event(first_event)
    # 以无偏置加载的同一探针开路响应为参考，判断偏置是否使基波目标偏差显著增加。
    baseline = []
    first_probe = probes[first[1]]
    for item in target:
        s11,s12,s21,s22 = first_probe[round(float(item['freq_ghz']),2)]
        if abs(1-s22) < 1e-12:
            raise ValueError('偏置开路基线响应奇异')
        gamma = s11+s12*s21/(1-s22)
        if abs(1-gamma) < 1e-12:
            raise ValueError('偏置开路基线阻抗奇异')
        baseline.append(region_distance(50*(1+gamma)/(1-gamma),item['region']))
    loading_excess = metrics['max_distance']-max(baseline)
    decision = dict(action='bias_decision', baseline_max_distance=max(baseline),
                    loaded_max_distance=metrics['max_distance'],loading_excess=loading_excess,
                    reason=('馈电或隔离未达标' if _bias_cost(metrics)[:3] != (False,0.0,0.0)
                            else '偏置加载使目标偏差增加' if loading_excess > config.PASSIVE_RANK_DISTANCE_TOLERANCE
                            else '单段满足偏置条件'))
    events.append(decision)
    if on_event: on_event(decision)
    print(f'[{role}] 偏置判断: {decision["reason"]}，加载偏差变化={loading_excess:.5f}',flush=True)
    calls_before = (passive_budget_usage() or (0, 0))[1]
    previous = (float(candidate.components['TL_bias'].params['W']), float(candidate.components['TL_bias'].params['L']))
    # 微调后的第一段宽度可能不在已提取网格；重新提取匹配参考面。
    if previous[0] not in probes:
        if on_event:
            on_event(dict(action='bias_probe', stage=2, width_mm=previous[0], status='started'))
        probes[previous[0]], elapsed = extract_branch_probe_2port_s_parameters(graph, role, tap, previous[0],
                                                run_prefix='bias2_'+uuid.uuid4().hex[:12],probe_prefix='TL_bias_probe')
        probe_sec = elapsed
        probe_calls = 1
        if on_event:
            on_event(dict(action='bias_probe', stage=2, width_mm=previous[0], status='completed', elapsed_sec=elapsed))
    else:
        probe_sec = 0.0
        probe_calls = 0
    second, scan_sec = search(config.PASSIVE_BIAS_SECOND_WIDTHS_MM, previous, candidate)
    trial = _insert(candidate, role, second[1], second[2], second=True)
    new_metrics = evaluator.evaluate(trial)
    second_response = new_metrics.get('response')
    trial, new_metrics = tune_bias(trial, new_metrics, evaluator, role)
    trial, new_metrics = refine_valid(trial, new_metrics)
    accepted = _bias_cost(new_metrics) < _bias_cost(metrics)
    labels=('dc_connected','dc_feed_resistance','isolation','max_target_distance','matched_transfer')
    old_cost,new_cost=_bias_cost(metrics),_bias_cost(new_metrics)
    changed=next((name for name,a,b in zip(labels,old_cost,new_cost) if a != b),None)
    comparison = dict(decisive_metric=changed, reason=('improved' if accepted else 'worse' if changed else 'equal'),
        first_max_distance=metrics['max_distance'], second_max_distance=new_metrics['max_distance'],
        first_min_transfer_db=metrics['min_matched_transfer_db'], second_min_transfer_db=new_metrics['min_matched_transfer_db'])
    if 'response' in metrics and 'response' in new_metrics:
        from passive_growth import branch_response_comparison
        comparison['network_response']=branch_response_comparison(role,metrics,new_metrics)
    for field in ('isolation_points_db','matched_transfer_points_db'):
        first_points={round(float(p['freq_ghz']),9):p['value_db'] for p in metrics.get(field,[])}
        comparison[field]=[dict(freq_ghz=p['freq_ghz'],before_db=first_points[round(float(p['freq_ghz']),9)],
            after_db=p['value_db'],delta_db=p['value_db']-first_points[round(float(p['freq_ghz']),9)])
            for p in new_metrics.get(field,[]) if round(float(p['freq_ghz']),9) in first_points]
    event = dict(action='bias_growth',stage=2,comparison=comparison,dimensions={'W':second[1],'L':second[2]},
        ads_initial_response=second_response,
        final_dimensions={k:dict(W=c.params['W'],L=c.params['L']) for k,c in trial.components.items() if c.comp_type == 'TL' and 'bias' in k.lower()},
        metrics={k:v for k,v in new_metrics.items() if k != 's_parameters'},selected=accepted,
        probe_calls=probe_calls,probe_sec=probe_sec,scan_sec=scan_sec,
        scan_count=len(config.PASSIVE_BIAS_SECOND_WIDTHS_MM)*len(lengths),
        solver_calls=(passive_budget_usage() or (0, 0))[1]-calls_before,elapsed_sec=time.monotonic()-started)
    events.append(event)
    if on_event: on_event(event)
    print(f'[{role}] 偏置第2段 W={second[1]:.3f} L={second[2]:.3f} mm 隔离={new_metrics["isolation_db"]:.2f} dB '
          f'{"保留" if accepted else "回退单段"}',flush=True)
    if accepted: candidate,metrics=trial,new_metrics
    if _bias_cost(metrics)[:3] != (False,0.0,0.0):
        print(f'[{role}] 偏置初始网络未达标，候选进入轮末硬筛: 隔离={metrics["isolation_db"]:.2f} dB',flush=True)
    return candidate, metrics, events
