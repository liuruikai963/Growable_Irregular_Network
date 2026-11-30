"""版本32输入/输出共享的无源生长评价；不调用整机 HB。"""
import hashlib
import math
import os
import uuid
import heapq
import json
import time

import config
from ads_simulator import ADSSimulator, PassiveBudgetExhausted, set_passive_budget, passive_budget_usage, extend_passive_budget
from board_geometry import validate_geometry, geometry_step, prepare_geometry_seed
from circuit_graph import create_3port_input_skeleton, create_3port_skeleton
from network_contract import output_region_response, port_net, source_region_response, validate_graph_junctions
from physical_growth_dispatch import normalized_region_deficit, smith_search_priority, worst_frequency_direction
from physics_guided_operators import (_get_ordered_gate_trunk_tls, _get_ordered_trunk_tls,
    op_grow_forward_q_contour, op_grow_gate_matching_cascade_step)
from srft_synthesizer import refine_complete_network
from target_guard import region_distance


def topology_fingerprint(graph):
    """按节点连接和端口角色识别结构，不依赖动态节点编号或 W/L。"""
    labels = {('n', n): 'ground' if node.is_ground else 'net' for n, node in graph.nets.items()}
    for cid, c in graph.components.items():
        labels['c', cid] = c.comp_type + (':' + cid if c.comp_type == 'Port' else '')
    for _ in range(len(labels)):
        updated = {}
        for (kind, name), label in labels.items():
            neighbors = (graph.net_to_comps[name] if kind == 'n' else graph.comp_to_nets[name])
            values = sorted(labels[('c' if kind == 'n' else 'n', n)] for n in neighbors)
            updated[kind, name] = hashlib.sha256((label + '|' + '|'.join(values)).encode()).hexdigest()
        labels = updated
    return hashlib.sha256(''.join(sorted(labels.values())).encode()).hexdigest()


def dc_feed_resistance(graph, role):
    """返回馈电路径铜箔电阻；固定栅极稳定电阻只判连通，不计入铜箔。"""
    start = port_net(graph, 'bias')
    end = port_net(graph, 'gate' if role == 'in' else 'drain')
    queue, best = [(0.0,start)], {start:0.0}
    sheet=1.0/(config.COPPER_COND*config.COPPER_T_MM*1e-3)
    while queue:
        resistance,node = heapq.heappop(queue)
        if resistance > best[node]:
            continue
        if node == end:
            return resistance
        for cid in graph.net_to_comps[node]:
            c = graph.components[cid]
            if c.comp_type not in ('TL', 'R'):
                continue
            cost=sheet*float(c.params['L'])/float(c.params['W']) if c.comp_type=='TL' else 0.0
            for other in graph.comp_to_nets[cid]:
                value=resistance+cost
                if not graph.nets[other].is_ground and value < best.get(other,float('inf')):
                    best[other]=value
                    heapq.heappush(queue,(value,other))
    return None


def dc_connected(graph, role):
    return dc_feed_resistance(graph,role) is not None


def matched_transfer_db(sp, target, response, role):
    """50 Ω 外端、目标阻抗共轭终接下的无源传输增益，偏置按目标参考条件端接。"""
    values=[]
    for point, measured in zip(target,response['points']):
        f=float(point['freq_ghz'])
        i=min(range(len(sp.freqs_ghz)),key=lambda j:abs(sp.freqs_ghz[j]-f))
        if abs(sp.freqs_ghz[i]-f)>1e-5:
            raise ValueError('传输评价缺少频点')
        raw=measured.get('z_source',measured.get('z_actual'))
        z=complex(*raw); actual=(z-50)/(z+50)
        samples=[complex(s['r'],s['x']) for s in point['region']]
        nearest=min(samples,key=lambda s:abs(actual-(s-50)/(s+50)))
        gamma=((nearest-50)/(nearest+50)).conjugate()
        reflection=sp.s22_complex[i] if role=='in' else sp.s11_complex[i]
        denominator=abs(1-reflection*gamma)**2
        power=(1-abs(gamma)**2)*abs(sp.s21_complex[i])**2/denominator if denominator else 0
        if not math.isfinite(power) or power<=0:
            raise ValueError('无源传输增益非有限或非正')
        values.append(10*math.log10(power))
    return values


class PassiveEvaluator:
    def __init__(self, role, target):
        if role == 'in' and target and target[0].get('reference_plane') != 'gate_after_stabilizer':
            from network_contract import source_targets_at_gate
            target = source_targets_at_gate(target)
        self.role, self.target = role, target
        freqs = config.target_freqs()
        opts = dict(ads_root=config.ADS_ROOT, f_start_ghz=freqs[0], f_stop_ghz=freqs[-1],
                    f_step_ghz=(freqs[-1]-freqs[0])/(len(freqs)-1), target_band=config.TARGET_BAND,
                    z_port1=50, z_port2=50, clean_temp=not bool(os.environ.get('MY_OPT_EXPERIMENT_GROUP')))
        self.physical = ADSSimulator(**opts)
        self.target_sim = ADSSimulator(**opts)
        self.target_sim.translator.bias_rf_short = True
        hfreqs = [2*f for f in freqs]
        harmonic_opts = dict(opts, f_start_ghz=hfreqs[0], f_stop_ghz=hfreqs[-1],
            f_step_ghz=(hfreqs[-1]-hfreqs[0])/(len(hfreqs)-1),
            target_band=(hfreqs[0],hfreqs[-1]))
        self.harmonic_sim = ADSSimulator(**harmonic_opts)
        self.harmonic_sim.translator.bias_rf_short = True

    def evaluate(self, graph):
        validate_geometry(graph, self.role)
        validate_graph_junctions(graph)
        tag = uuid.uuid4().hex[:16]
        sp = self.physical.simulate(graph, run_id='passive_'+tag)
        if not sp.success:
            raise RuntimeError('无源三端口 ADS 求解失败：'+sp.error_msg)
        if self.role == 'in':
            saved = []
            response = source_region_response(graph, self.target,
                lambda g: saved.append(self.target_sim.simulate(g, run_id='target_'+tag)) or saved[-1])
            target_sp = saved[0]
            isolation = sp.s32_complex
        else:
            target_sp = self.target_sim.simulate(graph, run_id='target_'+tag)
            response = output_region_response(target_sp,self.target)
            isolation = sp.s31_complex
        response['ads_run_id'] = 'target_'+tag
        if len(isolation) != len(config.target_freqs()) or any(z is None for z in isolation):
            raise ValueError('无源偏置隔离结果缺失')
        harmonic_points = [dict(freq_ghz=2*f,region=[dict(r=50.0,x=0.0)]) for f in config.target_freqs()]
        if self.role == 'in':
            if self.target[0].get('reference_plane') == 'gate_after_stabilizer':
                for p in harmonic_points: p['reference_plane'] = 'gate_after_stabilizer'
            harmonic_response = source_region_response(graph,harmonic_points,
                lambda g: self.harmonic_sim.simulate(g,run_id='harmonic_'+tag))['points']
        else:
            hs = self.harmonic_sim.simulate(graph,run_id='harmonic_'+tag)
            if not hs.success:
                raise RuntimeError('无源谐波响应 ADS 求解失败：'+hs.error_msg)
            harmonic_response=[]
            for p in harmonic_points:
                i=min(range(len(hs.freqs_ghz)),key=lambda j:abs(hs.freqs_ghz[j]-p['freq_ghz']))
                if abs(hs.freqs_ghz[i]-p['freq_ghz'])>1e-5 or abs(1-hs.s11_complex[i])<1e-15:
                    raise ValueError('谐波频点缺失或阻抗非有限')
                z=50*(1+hs.s11_complex[i])/(1-hs.s11_complex[i])
                harmonic_response.append(dict(freq_ghz=p['freq_ghz'],z_actual=[z.real,z.imag]))
        iso_db = [20*math.log10(max(abs(z),1e-15)) for z in isolation]
        deficit = normalized_region_deficit(response['points'], self.target, config.PULL_FINE_STEP_OHM)
        distances = [p['distance'] for p in response['points']]
        transfer=matched_transfer_db(target_sp,self.target,response,self.role)
        r_dc=dc_feed_resistance(graph,self.role)
        reference = config.PASSIVE_HARMONIC_REFERENCE_OHM
        harmonic_error = None
        if reference is not None:
            targets = reference.get(self.role, {})
            errors = []
            for p in harmonic_response:
                f = float(p['freq_ghz'])
                match = next((v for k,v in targets.items() if abs(float(k)-f) < 1e-5), None)
                if match is None:
                    raise ValueError(f'缺少 {self.role} {f:g} GHz 谐波参考')
                z = complex(*p.get('z_source',p.get('z_actual')))
                zref = complex(match)
                errors.append(abs((z-50)/(z+50)-(zref-50)/(zref+50)))
            harmonic_error = max(errors)
        return dict(response=response, max_distance=max(distances), mean_distance=sum(distances)/len(distances),
                    normalized_excess=deficit['max_normalized_excess'],
                    dc_connected=r_dc is not None, dc_feed_resistance_ohm=r_dc, isolation_db=max(iso_db),
                     isolation_points_db=[dict(freq_ghz=float(f), value_db=v) for f,v in zip(config.target_freqs(),iso_db)],
                    harmonic_response=harmonic_response, harmonic_reference_error=harmonic_error,
                    isolation_parameter='S32' if self.role == 'in' else 'S31',
                    min_s21_db=min(sp.s21_db), min_matched_transfer_db=min(transfer),
                    matched_transfer_points_db=[dict(freq_ghz=float(p['freq_ghz']), value_db=v) for p,v in zip(self.target,transfer)], s_parameters=dict(
                        s11=sp.s11_complex, s21=sp.s21_complex, s22=sp.s22_complex, s31=sp.s31_complex,
                        s32=sp.s32_complex, s33=sp.s33_complex))


def branch_response_comparison(role, before, after):
    """记录同参考面完整网络响应；不把支路入口预测与器件目标直接比较。"""
    def pair(old, new, include_distance=False):
        prior = {round(float(p['freq_ghz']), 9): p for p in old}
        rows = []
        for point in new:
            f = float(point['freq_ghz'])
            prev = prior.get(round(f, 9))
            if prev is None:
                continue
            z0 = prev.get('z_source', prev.get('z_actual'))
            z1 = point.get('z_source', point.get('z_actual'))
            row = dict(freq_ghz=f, before_ohm=z0, after_ohm=z1)
            if z0 is not None and z1 is not None:
                row['delta_ohm'] = [z1[0]-z0[0], z1[1]-z0[1]]
            if include_distance:
                row.update(before_distance=prev.get('distance'), after_distance=point.get('distance'))
                if prev.get('distance') is not None and point.get('distance') is not None:
                    row['delta_distance'] = point['distance']-prev['distance']
            rows.append(row)
        return rows
    before_f, after_f = before['response'], after['response']
    return dict(
        reference_plane=after_f.get('reference_plane', 'output_network_drain_port'),
        termination='RF 50 ohm; bias RF short; passive network',
        distance_definition='nearest target sample in reflection coefficient plane; dimensionless',
        fundamental=pair(before_f['points'], after_f['points'], True),
        harmonic_reference_plane=after_f.get('reference_plane', 'output_network_drain_port'),
        harmonic_target_distance_status='not calculated: target reference plane and provenance require validation',
        second_harmonic=pair(before.get('harmonic_response', []), after.get('harmonic_response', [])))


def summarize_candidate_events(events, pool, selected_ids):
    """分类统计独立尝试；耗时含内部子步骤，求解次数是预算计数。"""
    categories = {}
    for event in events:
        action = event.get('action')
        if action == 'trunk' and 'success' in event:
            kind = 'trunk'
        elif action in ('branch','branch_location') and 'success' in event and event.get('location'):
            kind = event['location']
        else:
            continue
        item = categories.setdefault(kind,dict(attempted=0,geometry_passed=None if kind=='trunk' else 0,evaluated=0,selected=0,elapsed_sec=0.0,solver_calls=0))
        item['attempted'] += 1
        if action == 'branch': item['geometry_passed'] += 1
        if event.get('success'): item['evaluated'] += 1
        item['elapsed_sec'] += event.get('elapsed_sec',0.0)
        item['solver_calls'] += event.get('solver_calls',0)
    for candidate in pool:
        if id(candidate) in selected_ids and candidate['action'] in ('trunk','branch'):
            kind = 'trunk' if candidate['action'] == 'trunk' else candidate['location']
            if kind in categories: categories[kind]['selected'] += 1
    return categories


def split_equivalent(before, after):
    """比较未加支路时的无源三端口 S 响应。"""
    for name, values in before['s_parameters'].items():
        other = after['s_parameters'][name]
        if len(values) != len(other) or any(a is None or b is None or
            abs(a-b) > config.PASSIVE_SPLIT_EQUIV_TOLERANCE for a,b in zip(values,other)):
            return False
    return True


def rank(result):
    r_dc=result.get('dc_feed_resistance_ohm')
    valid = (result['dc_connected'] and r_dc is not None and 0.0 <= r_dc <= config.R_DC_MAX
             and result['isolation_db'] <= config.IN_S31_ISOLATION_MIN_DB)
    return (not valid, result['max_distance'], result['mean_distance'], -result['min_matched_transfer_db'])


def _select_near(candidates):
    """按已声明的容差依次比较平均匹配、传输和可选谐波参考。"""
    mean = min(c['metrics']['mean_distance'] for c in candidates)
    candidates = [c for c in candidates if c['metrics']['mean_distance'] <= mean+config.PASSIVE_RANK_MEAN_TOLERANCE]
    transfer = max(c['metrics']['min_matched_transfer_db'] for c in candidates)
    candidates = [c for c in candidates if c['metrics']['min_matched_transfer_db'] >= transfer-config.PASSIVE_RANK_TRANSFER_TOLERANCE_DB]
    return min(candidates,key=lambda c:(c['metrics'].get('harmonic_reference_error')
        if c['metrics'].get('harmonic_reference_error') is not None else 0.0,
        c['metrics']['max_distance'],c['metrics']['mean_distance'], -c['metrics']['min_matched_transfer_db']))


def _better(candidate, current):
    a, b = rank(candidate), rank(current)
    if a[0] != b[0]: return not a[0]
    if abs(a[1]-b[1]) > config.PASSIVE_RANK_DISTANCE_TOLERANCE: return a[1] < b[1]
    return _select_near([{'metrics':current},{'metrics':candidate}])['metrics'] is candidate


def tune_bias(graph, metrics, evaluator, role):
    """隔离不足时仅对已有偏置线做有限无源尺寸校正。"""
    from microstrip import parameter_bounds
    current, best = graph, metrics
    ids=[cid for cid,c in graph.components.items() if c.comp_type=='TL' and 'bias' in cid.lower() and not c.is_locked]
    bounds={(cid,p):parameter_bounds(float(graph.components[cid].params[p]), p, comp_id=cid)
            for cid in ids for p in ('W','L')}
    if not rank(best)[0]:
        return current,best
    def bias_cost(m):
        r=m.get('dc_feed_resistance_ohm')
        return (float('inf') if r is None else max(0.0,r-config.R_DC_MAX),
                max(0.0,m['isolation_db']-config.IN_S31_ISOLATION_MIN_DB),
                m['max_distance'])
    for fraction in config.SYNTH_STEP_FRACTIONS:
        for cid in ids:
            for param in ('W','L'):
                for direction in (-1,1):
                    trial=current.clone()
                    lo,hi=bounds[cid,param]
                    value=float(trial.components[cid].params[param])*(1+direction*fraction)
                    trial.components[cid].params[param]=min(hi,max(lo,value))
                    trial=geometry_step(current,trial,role)
                    if trial is None:
                        continue
                    result=evaluator.evaluate(trial)
                    if bias_cost(result) < bias_cost(best):
                        current,best=trial,result
    return current,best


def choose_candidates(candidates, width):
    """距离接近时优先保留不同拓扑；明显变差的候选不予保留。"""
    ordered = sorted((c for c in candidates if not rank(c['metrics'])[0]), key=lambda c: rank(c['metrics']))
    if not ordered:
        return []
    best_distance = ordered[0]['metrics']['max_distance']
    near = [c for c in ordered if c['metrics']['max_distance'] <= best_distance+config.PASSIVE_RANK_DISTANCE_TOLERANCE]
    best = _select_near(near)
    chosen = [best]
    seen = {topology_fingerprint(best['graph'])}
    for candidate in ordered:
        if len(chosen) >= width:
            break
        if any(id(candidate) == id(x) for x in chosen):
            continue
        if candidate['metrics']['max_distance'] > best_distance + config.PASSIVE_GROWTH_DIVERSITY_TOLERANCE:
            continue
        sig = topology_fingerprint(candidate['graph'])
        if sig not in seen:
            chosen.append(candidate)
            seen.add(sig)
    return chosen


def _grow(role, target, evaluator=None, on_event=None, replay_path=None, smith_mode=None, direction_calibration=None):
    """每轮分别尝试主干和支路；返回末端候选及完整决策记录。"""
    if role not in ('in', 'out') or not target:
        raise ValueError('无效生长方向或空目标')
    if role == 'in' and target[0].get('reference_plane') != 'gate_after_stabilizer':
        from network_contract import source_targets_at_gate
        target = source_targets_at_gate(target)
    started = time.monotonic()
    evaluator = evaluator or PassiveEvaluator(role, target)
    from trunk_predictor import search_first_trunk_dimensions
    if len({round(float(p['freq_ghz']), 2) for p in target}) != len(target) or any(not p.get('region') for p in target):
        raise ValueError('首段主干目标频点重复或目标区域为空')
    graph = create_3port_input_skeleton(False, (1.6,1.6)) if role == 'in' else create_3port_skeleton(False, (1.6,1.6))
    # 接口属于固定外置骨架，首段和偏置探针均需看到其实际终接。
    from circuit_graph import add_fixed_interfaces
    graph=add_fixed_interfaces(graph,role)
    set_passive_budget(config.PASSIVE_GROWTH_MAX_SOLVER_CALLS-config.PASSIVE_GROWTH_TERMINAL_RESERVE)
    mode = smith_mode or config.PASSIVE_SMITH_SEARCH_MODE
    if mode not in ('exhaustive', 'order_only', 'verified_pruning'):
        raise ValueError(f'未知的 Smith 搜索模式 {mode!r}')
    grid_checks = {} if mode == 'verified_pruning' else None
    if mode == 'order_only':
        grid_checks = dict.fromkeys(('first_trunk','extended_trunk','branch'), False)

    def seed_event(event):
        if on_event:
            on_event(dict(event, generation=0, parent=None))
    seed_event(dict(action='seed_probe', status='started', solver_usage=passive_budget_usage()[1]))
    seed = search_first_trunk_dimensions(graph, role, target, evaluator.target_sim,
                                         checks=grid_checks,
                                         on_event=seed_event, replay_path=replay_path)
    seed_event(dict(action='seed_probe', status='completed', probe_sec=seed['probe_sec'],
                    probe_calls=seed['probe_calls'], solver_usage=passive_budget_usage()[1]))
    dims = (seed['best_w'], seed['best_l'])
    print(f'[{role}] 首段主干多频搜索 W={dims[0]:.4f} L={dims[1]:.4f} mm '
          f'最差距离={seed["predicted_max_distance"]:.5f} 试算={seed["numeric_search_count"]} '
          f'耗时={seed["search_elapsed_sec"]:.3f}s', flush=True)
    graph.components['TL_main'].params.update(W=dims[0],L=dims[1])
    seed_run = 'seed_verify_'+uuid.uuid4().hex[:12]
    def simulate_seed(model):
        return evaluator.target_sim.simulate(model, run_id=seed_run)
    seed_record = dict(action='seed_search', generation=0, topology=topology_fingerprint(graph),
        dimensions={'W':dims[0], 'L':dims[1]}, numeric_search_count=seed['numeric_search_count'],
        predicted_max_distance=seed['predicted_max_distance'], probe_calls=seed['probe_calls'],
        probe_sec=seed['probe_sec'], elapsed_sec=seed['search_elapsed_sec'], scan=seed, ads_run_id=seed_run)
    try:
        seed_response = (source_region_response(graph, target, simulate_seed) if role=='in'
                         else output_region_response(simulate_seed(graph), target))
    except (Exception, KeyboardInterrupt) as exc:
        seed_event(dict(seed_record, status='ads_failed', error=str(exc)))
        raise
    seed_record.update(status='ads_completed', ads_response=seed_response,
                       ads_max_distance=seed_response['max_distance'])
    seed_event(seed_record)
    print(f'[{role}] 首段 ADS 验证：最差距离={seed_response["max_distance"]:.5f}',flush=True)
    from bias_growth import grow_bias
    graph,first,bias_events = grow_bias(graph, role, target, evaluator, tune_bias, seed_event)
    first=evaluator.evaluate(graph)
    # 首段主干在偏置形成后按完整网络重新校正，保留较好的结果。
    trial = graph.clone()
    ids = [cid for cid,c in trial.components.items() if c.comp_type == 'TL' and
           (cid == 'TL_main' or 'bias' in cid.lower()) and not c.is_locked]
    residual = refine_complete_network(trial, role, target, component_ids=ids,
                                      max_evals=config.BIAS_TUNE_MAX_EVALS,
                                      run_prefix=uuid.uuid4().hex[:12])
    correction = None
    if math.isfinite(residual):
        corrected = evaluator.evaluate(trial)
        accepted = _better(corrected, first)
        correction = dict(action='initial_refine', generation=0, selected=accepted,
            topology=topology_fingerprint(trial), metrics={k:v for k,v in corrected.items() if k!='s_parameters'})
        if accepted:
            graph,first = trial,corrected
    beam = [dict(graph=graph, metrics=first, action='bias', parent=None)]
    class History(list):
        def append(self, event):
            super().append(event)
            if on_event: on_event(event)
    history = History([seed_record,*bias_events])
    if correction is not None:
        history.append(correction)
    from ads_translator import ADSNetlistTranslator
    translator = ADSNetlistTranslator()
    def net_sha(model):
        return hashlib.sha256(translator.generate_sparam_netlist(model).encode('utf8')).hexdigest()
    history.append(dict(action='growth_start', generation=0, smith_mode=mode, sha256=net_sha(graph),
                        topology=topology_fingerprint(graph), metrics={k:v for k,v in first.items() if k!='s_parameters'},
                        solver_usage=passive_budget_usage()[1]))
    completed_bias_scans = [event for event in bias_events if event['action']=='bias_growth']
    time_breakdown = {
        "probe_extraction_sec": seed['probe_sec'] + sum(event['probe_sec'] for event in completed_bias_scans),
        "algebraic_search_sec": seed['search_elapsed_sec'] + sum(event['scan_sec'] for event in completed_bias_scans),
        "geometry_check_sec": 0.0,
        "full_eval_sec": 0.0,
        "local_tune_sec": 0.0,
        "terminal_tune_sec": 0.0,
        "total_growth_sec": 0.0
    }
    ordered_tls = _get_ordered_gate_trunk_tls if role == 'in' else _get_ordered_trunk_tls
    stop = 'round_limit'
    for generation in range(1, config.PASSIVE_GROWTH_MAX_STEPS+1):
        best = beam[0]['metrics']
        if (best['normalized_excess'] == 0 and not rank(best)[0]
                and best['min_matched_transfer_db'] >= config.IN_S21_TARGET_DB):
            stop = 'passive_targets_met'
            break
        pool = list(beam)
        budget_exhausted = False
        round_started=time.monotonic()
        round_history_start=len(history)
        print(f'[{role}] 第 {generation} 轮开始：{len(beam)} 条路线，'
              f'求解 {passive_budget_usage()[1]}/{passive_budget_usage()[0]}，'
              f'耗时 {time.monotonic()-started:.1f} 秒', flush=True)
        history.append(dict(action='round_start', generation=generation, routes=len(beam),
                            solver_limit=passive_budget_usage()[0], solver_usage=passive_budget_usage()[1]))
        for parent in beam:
            parent_id = topology_fingerprint(parent['graph'])

            def emit(event):
                if event['action'] in ('branch_location_ready', 'branch_location'):
                    time_breakdown['geometry_check_sec'] += event.get('geometry_sec', 0.0)
                elif event['action'] == 'branch_scan_complete':
                    time_breakdown['probe_extraction_sec'] += event['scan']['probe_time_sec']
                    time_breakdown['algebraic_search_sec'] += event['scan']['search_time_sec']
                history.append(dict(event, generation=generation, parent=parent_id))

            phase = 'parent_refine'
            context = {}
            pending = set()
            try:
                adjusted = parent['graph'].clone()
                residual = refine_complete_network(adjusted, role, target, max_evals=config.BIAS_TUNE_MAX_EVALS,
                                                  run_prefix=uuid.uuid4().hex[:12])
                if math.isfinite(residual):
                    metrics = evaluator.evaluate(adjusted)
                    if _better(metrics, parent['metrics']):
                        parent = dict(graph=adjusted, metrics=metrics, action='correction', parent=parent_id)
                        pool.append(parent)

                points = parent['metrics'].get('response', {}).get('points', [])
                direction = normalized_region_deficit(points, target, config.PULL_FINE_STEP_OHM) if points else None
                emit(dict(action='smith_parent', reference_plane='gate_after_stabilizer' if role == 'in' else 'package_drain',
                          direction=direction, response=points, solver_usage=passive_budget_usage()[1],
                          dimensions={cid: {k: c.params[k] for k in ('W', 'L')} for cid,c in
                                      parent['graph'].components.items() if c.comp_type == 'TL'}))
                vector = direction['points'] if direction else []
                parent_sha256 = net_sha(parent['graph']) if on_event else None
                search = dict(checks=grid_checks, parent_direction=vector)
                prepared = []
                trunk = parent['graph'].clone()
                op = op_grow_gate_matching_cascade_step if role == 'in' else op_grow_forward_q_contour
                trunk_report = {}
                phase = 'trunk_probe'
                context = dict(candidate_id=uuid.uuid4().hex, candidate_action='trunk')
                tick, calls = time.monotonic(), passive_budget_usage()[1]

                def trunk_event(event):
                    emit(dict(event, **context))

                trunk_event(dict(action='smith_probe', family='extended_trunk', status='started'))
                ok, detail = op(trunk, generation=generation, target_n_sections=config.MAX_TRUNK_SECTIONS,
                    run_prefix=uuid.uuid4().hex[:12], local_max_evals=config.PASSIVE_GROWTH_LOCAL_MAX_EVALS,
                    growth_report=trunk_report, defer_refine=True, target_points=target,
                    search_options=dict(search, on_event=trunk_event))
                if ok:
                    seed = trunk_report['seed']
                    time_breakdown['probe_extraction_sec'] += trunk_report['probe_sec']
                    time_breakdown['algebraic_search_sec'] += seed['search_elapsed_sec']
                    trunk_event(dict(action='smith_probe', family='extended_trunk', status='completed',
                                     probe_calls=trunk_report['probe_calls'], elapsed_sec=trunk_report['probe_sec']))
                    trunk_event(dict(action='trunk_probe_ready', status='prepared', growth_report=dict(trunk_report)))
                    pending.add(context['candidate_id'])
                    prepared.append(dict(id=context['candidate_id'], action='trunk', graph=trunk,
                        ids=trunk_report['component_ids'], predicted_points=seed['predicted_points'],
                        started=tick, calls_before=calls, growth_report=trunk_report))
                else:
                    trunk_event(dict(action='trunk', success=False, detail=detail,
                        elapsed_sec=time.monotonic()-tick, solver_calls=passive_budget_usage()[1]-calls))

                from branch_localizer import branch_candidates
                phase = 'branch_locations'
                context = {}
                for loc in branch_candidates(parent['graph'], role, generation, ordered_tls(parent['graph']),
                    evaluator, parent['metrics'], split_equivalent, emit, search_options=search):
                    pending.add(loc['candidate_id'])
                    prepared.append(dict(loc, action='branch', id=loc['candidate_id']))
                if not any(item['action'] == 'branch' for item in prepared):
                    emit(dict(action='branch', success=False, detail='有限位置搜索无可复核候选'))

                for item in prepared:
                    try:
                        item['priority'] = smith_search_priority(item['predicted_points'], target,
                                                                config.PULL_FINE_STEP_OHM, vector)
                    except (TypeError, ValueError, ZeroDivisionError, OverflowError) as exc:
                        item['priority'] = None
                        emit(dict(action='smith_prediction_unusable', candidate_id=item['id'], error=str(exc)))
                    if on_event:
                        item['candidate_sha256'] = net_sha(item['graph'])
                # Unrounded priority is logged. Quantization gives a deterministic numerical tie.
                order = sorted(range(len(prepared)), key=lambda i: (
                    round(prepared[i]['priority']['max_normalized_excess'], 8) if prepared[i]['priority'] else math.inf,
                    max(p['distance'] for p in prepared[i]['predicted_points']) if prepared[i]['priority'] else math.inf,
                    sum(p['distance'] for p in prepared[i]['predicted_points']) if prepared[i]['priority'] else math.inf,
                    i)) if mode != 'exhaustive' else list(range(len(prepared)))
                for priority, index in enumerate(order, 1):
                    item = prepared[index]
                    kind = item['action']
                    decision = None if direction_calibration is None else worst_frequency_direction(
                        vector, item['priority']['points'] if item['priority'] else [], direction_calibration.get(kind))
                    if decision and decision['skip']:
                        pending.remove(item['id'])
                    item['direction_screen'] = decision
                    emit(dict(action='smith_candidate_order', candidate_id=item['id'],
                              candidate_action=item['action'], location=item.get('location'),
                              position_mm=item.get('position'), original_order=index+1, priority_rank=priority,
                              parent_sha256=parent_sha256, candidate_sha256=item.get('candidate_sha256'),
                              predicted_dimensions={cid: {k:item['graph'].components[cid].params[k] for k in ('W','L')}
                                                    for cid in item['ids']},
                              direction=item['priority'], direction_screen=decision,
                              status='skipped_direction' if decision and decision['skip'] else 'queued',
                              scheduled_later=priority > index+1,
                              full_ads=False))
                evaluated = []
                for priority, index in enumerate(order, 1):
                    item = prepared[index]
                    if item['direction_screen'] and item['direction_screen']['skip']:
                        continue
                    kind, candidate_id = item['action'], item['id']
                    phase = 'full_ads'
                    context = dict(candidate_id=candidate_id, candidate_action=kind)
                    emit(dict(action='candidate_ads_start', **context, priority_rank=priority,
                              solver_usage=passive_budget_usage()[1]))
                    child, ids = item['graph'], item['ids']
                    stats = dict(location=item['location'], position_mm=item['position'], component=item['component'],
                        fraction=item['fraction'], offset_length_mm=item['offset_length'], side=item['side'],
                        predicted_dimensions=item['predicted_dimensions'],
                        predicted_max_distance=item['predicted_max_distance']) if kind == 'branch' else {}
                    report = {}
                    calls, tick = passive_budget_usage()[1], time.monotonic()
                    residual = refine_complete_network(child, role, target, component_ids=ids,
                        run_prefix=uuid.uuid4().hex[:12], max_evals=config.PASSIVE_GROWTH_LOCAL_MAX_EVALS,
                        report=report)
                    time_breakdown['local_tune_sec'] += time.monotonic()-tick
                    success = math.isfinite(residual)
                    event = dict(stats, action=kind, candidate_id=candidate_id, success=success,
                                 priority_rank=priority, refinement=report)
                    if not success:
                        event['status'] = report.get('stop_reason', 'geometry_rejected')
                    if success:
                        event['ads_before_refine_distance'] = report.get('before_distance')
                        tick = time.monotonic()
                        result = evaluator.evaluate(child)
                        time_breakdown['full_eval_sec'] += time.monotonic()-tick
                        comparison = branch_response_comparison(role, parent['metrics'], result)
                        metrics = {k:v for k,v in result.items() if k != 's_parameters'}
                        event.update(metrics=metrics, max_distance=result['max_distance'], hard_pass=not rank(result)[0])
                        compared = {kind + '_comparison': comparison}
                        if kind == 'trunk':
                            growth_report = item['growth_report']
                            new_id = growth_report['component_id']
                            growth_report.update(comparison=comparison, candidate_id=candidate_id,
                                final_dimensions={k:child.components[new_id].params[k] for k in ('W','L')})
                            event['growth_report'] = growth_report
                        else:
                            stats['stub_id'] = ids[0]
                            event.update(stub_id=ids[0], branch_comparison=comparison,
                                         final_stub_dimensions={k:child.components[ids[0]].params[k] for k in ('W','L')})
                        evaluated.append((index, dict(stats, graph=child, metrics=result, action=kind, parent=parent_id,
                                                      candidate_id=candidate_id, **compared)))
                    else:
                        event['detail'] = '局部校正未产生可行结果'
                    emit(dict(event, elapsed_sec=time.monotonic()-item['started'],
                              solver_calls=passive_budget_usage()[1]-calls))
                    pending.remove(candidate_id)
                # Retain the original grid/topology order for the final pool's tie handling.
                pool.extend(item for _, item in sorted(evaluated))
            except PassiveBudgetExhausted as exc:
                emit(dict(action='candidate_budget_stop', phase=phase, error=str(exc),
                          pending_candidate_ids=sorted(pending), **context))
                budget_exhausted = True
                break
            except (Exception, KeyboardInterrupt) as exc:
                emit(dict(action='candidate_error', phase=phase, error_type=type(exc).__name__, error=str(exc),
                          pending_candidate_ids=sorted(pending), **context))
                raise
        if budget_exhausted:
            history.append(dict(generation=generation,action='incomplete_round',selected=False,
                                status='solver_budget_exhausted',
                                detail='预算不足，保留上一轮已合格路线'))
            stop = 'solver_budget_exhausted'
            break
        new_beam = choose_candidates(pool,config.PASSIVE_GROWTH_BEAM_WIDTH)
        unchanged = all(item['action'] in ('bias','retained') for item in new_beam)
        selected_ids = {id(item) for item in new_beam}
        selected_topologies = {topology_fingerprint(item['graph']) for item in new_beam}
        best_distance = min((item['metrics']['max_distance'] for item in pool if not rank(item['metrics'])[0]),
                            default=math.inf)
        for item in pool:
            signature=topology_fingerprint(item['graph'])
            if id(item) in selected_ids:
                reason='保留：通过硬约束及综合优胜'
            elif rank(item['metrics'])[0]:
                reason='淘汰：硬约束未通过（直流连通、馈电电阻或隔离）'
            elif item['metrics']['max_distance'] > best_distance+config.PASSIVE_GROWTH_DIVERSITY_TOLERANCE:
                reason=f'淘汰：最差频点距离超出多样性容差 ({item["metrics"]["max_distance"]:.4f} > {best_distance+config.PASSIVE_GROWTH_DIVERSITY_TOLERANCE:.4f})'
            elif signature in selected_topologies:
                reason='淘汰：同拓扑候选已保留'
            else:
                reason='淘汰：波束宽度配额已满'
            history.append(dict(generation=generation,action=item['action'],parent=item['parent'],
                topology=signature,selected=id(item) in selected_ids,reason=reason,
                candidate_id=item.get('candidate_id'), stub_id=item.get('stub_id'),
                branch_comparison=item.get('branch_comparison'), trunk_comparison=item.get('trunk_comparison'),
                location=item.get('location'),position_mm=item.get('position_mm'),component=item.get('component'),
                fraction=item.get('fraction'),offset_length_mm=item.get('offset_length_mm'),side=item.get('side'),
                dimensions={cid:dict(W=c.params['W'],L=c.params['L'],
                                     layout_side=c.params.get('layout_side'))
                            for cid,c in item['graph'].components.items() if c.comp_type=='TL'},
                metrics={k:v for k,v in item['metrics'].items() if k!='s_parameters'}))
        round_events = history[round_history_start:]
        scans = [event['scan'] for event in round_events if event['action'] == 'branch_scan_complete']
        scans += [event['growth_report']['seed'] for event in round_events if event['action'] == 'trunk_probe_ready']
        history.append(dict(generation=generation,action='candidate_summary',
            categories=summarize_candidate_events(round_events,pool,selected_ids),
            direction_skipped=sum(event.get('status')=='skipped_direction' for event in round_events),
            scan_counts={key: sum(scan.get(key, 0) for scan in scans) for key in
                         ('grid_points', 'numeric_search_count', 'pruned_grid_points', 'replay_grid_points', 'arc_bound_checks')},
            ads_probe_calls=sum(event['action']=='smith_probe' and event.get('status')=='completed' for event in round_events),
            accounting='candidate wall time includes nested steps; probe count excludes full-network ADS'))
        beam = new_beam
        history.append(dict(generation=generation, action='round_complete', routes=len(beam),
                            status='completed' if beam else 'no_legal_candidate',
                            elapsed_sec=time.monotonic()-round_started, solver_usage=passive_budget_usage()[1]))

        # 终端实时打印本轮筛选与决策总览表 (满足版本34可观察性要求)
        print(f'[{role}] 第 {generation} 轮候选决策汇总 (共 {len(pool)} 个候选，保留 {len(new_beam)} 条路线):', flush=True)
        ranked_pool = sorted((c for c in pool if not rank(c['metrics'])[0]), key=lambda c: rank(c['metrics']))
        for idx, item in enumerate(ranked_pool, 1):
            is_sel = id(item) in selected_ids
            tag = "[保留]" if is_sel else "[淘汰]"
            act = item.get('action', 'unknown')
            loc_str = f"({item.get('location', '')} {item.get('position_mm', 0):.2f}mm)" if act == 'branch' else ""
            m = item['metrics']
            rsn = '通过硬约束及综合优胜' if is_sel else (
                f'距离超差' if m['max_distance'] > best_distance+config.PASSIVE_GROWTH_DIVERSITY_TOLERANCE
                else ('同拓扑已有候选' if topology_fingerprint(item['graph']) in selected_topologies else '路线数量上限')
            )
            print(f'  #{idx} {tag} {act} {loc_str}: 最差距离={m["max_distance"]:.4f}, '
                  f'均值={m.get("mean_distance",0):.4f}, 传输={m.get("min_matched_transfer_db",0):.2f}dB | 原因: {rsn}', flush=True)
        invalid_pool = [c for c in pool if rank(c['metrics'])[0]]
        for idx, item in enumerate(invalid_pool, len(ranked_pool) + 1):
            act = item.get('action', 'unknown')
            loc_str = f"({item.get('location', '')} {item.get('position_mm', 0):.2f}mm)" if act == 'branch' else ""
            print(f'  #{idx} [淘汰] {act} {loc_str}: 硬约束未通过 (隔离={item["metrics"].get("isolation_db",0):.1f}dB, 连通={item["metrics"].get("dc_connected")})', flush=True)

        if not beam:
            stop = 'no_legal_candidate'
            print(f'[{role}] 第 {generation} 轮结束，没找到合格候选', flush=True)
            break
        for item in beam:
            item['action'] = 'retained'
        print(f'[{role}] 第 {generation} 轮筛选完成：保留 {len(beam)} 条路线，'
              f'最差频点距离 {beam[0]["metrics"]["max_distance"]:.5g}，'
              f'求解 {passive_budget_usage()[1]}/{passive_budget_usage()[0]}，'
              f'耗时 {time.monotonic()-started:.1f} 秒', flush=True)
        best = beam[0]['metrics']
        if (best['normalized_excess'] == 0
                and not rank(best)[0] and best['min_matched_transfer_db'] >= config.IN_S21_TARGET_DB):
            stop = 'passive_targets_met'
            break
        if unchanged and generation > 1:
            stop = 'no_further_improvement'
            break
    extend_passive_budget(config.PASSIVE_GROWTH_MAX_SOLVER_CALLS)
    term_tick = time.monotonic()
    beam = choose_candidates(beam, config.PASSIVE_GROWTH_BEAM_WIDTH)
    for candidate in beam:
        trial = candidate['graph'].clone()
        try:
            sub_term_tick = time.monotonic()
            residual = refine_complete_network(trial,role,target,component_ids=None,
                                               complete_sweep=True,run_prefix=uuid.uuid4().hex[:12])
            time_breakdown['terminal_tune_sec'] += (time.monotonic() - sub_term_tick)
        except PassiveBudgetExhausted:
            stop = 'solver_budget_exhausted_before_terminal_refine'
            break
        if not math.isfinite(residual):
            history.append(dict(action='terminal_refine',selected=False,detail='几何不可行'))
            continue
        try:
            result = evaluator.evaluate(trial)
        except PassiveBudgetExhausted:
            stop = 'solver_budget_exhausted_before_terminal_refine'
            break
        accepted = _better(result, candidate['metrics'])
        history.append(dict(action='terminal_refine',selected=accepted, parent=topology_fingerprint(candidate['graph']),
            topology=topology_fingerprint(trial), candidate_id=candidate.get('candidate_id'),
            metrics={k:v for k,v in result.items() if k!='s_parameters'}))
        if accepted:
            candidate['graph'], candidate['metrics'] = trial, result
    beam = choose_candidates(beam, config.PASSIVE_GROWTH_BEAM_WIDTH)
    if not beam and not stop.startswith('solver_budget'):
        stop = 'no_legal_candidate'
    if beam:
        best = beam[0]['metrics']
        targets_met = (best['normalized_excess'] <= 0.0 and not rank(best)[0] and best['min_matched_transfer_db'] >= config.IN_S21_TARGET_DB)
        if targets_met and not stop.startswith('solver_budget'):
            stop = 'passive_targets_met'
        elif stop == 'passive_targets_met':
            stop = 'post_refine_targets_not_met'
    history.append(dict(action='solver_budget', limit=passive_budget_usage()[0], used=passive_budget_usage()[1]))
    total_growth_sec = time.monotonic() - started
    time_breakdown['total_growth_sec'] = total_growth_sec
    # 输出耗时排行榜
    print(f"\n[{role}] ==================== 阶段细分耗时排行榜 ====================", flush=True)
    items = [(k, v) for k, v in time_breakdown.items() if k != 'total_growth_sec']
    items.sort(key=lambda x: x[1], reverse=True)
    tot = max(0.001, total_growth_sec)
    for rank_i, (k, v) in enumerate(items, 1):
        pct = (v / tot) * 100
        print(f"[{role}]   TOP{rank_i}: {k:<22} = {v:7.2f}s ({pct:5.1f}%)", flush=True)
    print(f"[{role}]   总计耗时: {tot:.2f}s", flush=True)
    print(f"[{role}] ==========================================================\n", flush=True)

    history.append(dict(action='growth_complete',elapsed_sec=total_growth_sec,stop_reason=stop,time_breakdown=time_breakdown))
    return beam, history, stop, time_breakdown


def grow(role, target, evaluator=None, on_event=None, *, replay_path=None, smith_mode=None, direction_calibration=None):
    try:
        return _grow(role,target,evaluator,on_event,replay_path,smith_mode,direction_calibration)
    finally:
        set_passive_budget(None)


def run_stage(role, out_dir=None, version=None, *, target_path=None, smith_mode=None, calibration_path=None):
    """生成阶段一或二的候选网表和无源评价摘要。"""
    from datetime import datetime
    from pathlib import Path
    from ads_translator import ADSNetlistTranslator
    from target_guard import TARGET_PATH, ensure_target, read_explicit_target
    from gate_target_guard import TARGET, extract_gate_z_trajectory
    from version_manager import finish_result, atomic_write_json
    root = Path(__file__).resolve().parents[1]
    folder = Path(out_dir).resolve() if out_dir else root/'results'/('02_input_network' if role=='in' else '01_output_network')
    folder.mkdir(parents=True,exist_ok=True)
    history_path = folder/f'growth_history_{datetime.now():%Y%m%d_%H%M%S}_{uuid.uuid4().hex[:8]}.jsonl'
    summary_path = folder/('input_summary.json' if role=='in' else 'output_summary.json')
    run_id = os.environ.get('MY_OPT_RUN_ID') or history_path.stem
    run_version = version or config.ALGORITHM_VERSION
    phase = 'target_check'
    target_info = {}
    calibration = None
    stage = 2 if role=='in' else 1
    group = os.environ.get('MY_OPT_EXPERIMENT_GROUP')
    if (calibration_path is not None and (group!='B' or target_path is None)) or (group=='B' and calibration_path is None):
        raise ValueError('方向校准仅用于已绑定明确目标和本轮 A 组记录的 B 组')

    def record(event):
        with history_path.open('a',encoding='utf8') as stream:
            row = dict(event, **target_info, run_id=run_id, version=run_version, pipeline_stage=stage,
                group=group, role=role, time=datetime.now().astimezone().isoformat(),
                reference_plane='gate_after_stabilizer' if role=='in' else 'package_drain',
                target_z0_ohm=50, target_termination=dict(rf_ohm=50, bias='rf_short'),
                distance_definition='nearest qualified sample, Euclidean distance in 50-ohm Gamma plane',
                distance_unit='dimensionless')
            stream.write(json.dumps(row,ensure_ascii=False,allow_nan=False)+'\n')

    def pause(stop, message, *, solver_valid, history=(), time_breakdown=None):
        row = dict(version=run_version, run_id=run_id, role=role, state='PAUSED', stop_reason=stop,
                   solver_valid=solver_valid, execution_complete=False, performance_pass=False,
                   history_file=str(history_path), history=list(history), candidates=[],
                   unmet_requirements=[message], time_breakdown=time_breakdown or {})
        atomic_write_json(str(summary_path), row)
        record(dict(action='stage_stop', status=stop, detail=message))

    record(dict(action='stage_start', isolation_limit_db=config.IN_S31_ISOLATION_MIN_DB,
                resistance_limit_ohm=config.R_DC_MAX, harmonic_weight=config.BRANCH_HARMONIC_K,
                smith_mode=smith_mode or config.PASSIVE_SMITH_SEARCH_MODE,
                solver_budget=config.PASSIVE_GROWTH_MAX_SOLVER_CALLS,
                terminal_reserve=config.PASSIVE_GROWTH_TERMINAL_RESERVE, round_limit=config.PASSIVE_GROWTH_MAX_STEPS))
    try:
        if target_path is not None:
            data, target_info = read_explicit_target(target_path, role)
            target = data['trajectory']
            contract_path = os.environ.get('MY_OPT_EXPERIMENT_CONTRACT')
            if contract_path:
                expected = json.loads(Path(contract_path).read_bytes())['targets'][role]
                if target_info != expected:
                    raise ValueError('实验目标与启动时冻结的路径或哈希不一致')
            if calibration_path is not None:
                calibration_data = json.loads(Path(calibration_path).read_bytes())
                if calibration_data['targets'][role] != target_info or calibration_data['baseline_run_id'] != run_id.rsplit('-', 1)[0]+'-A':
                    raise ValueError('方向校准与本次对照的 A 组或目标不匹配')
                calibration = calibration_data['uncertainty_gamma'][role]
            record(dict(action='target_verified', direction_calibration=calibration))
        else:
            target = extract_gate_z_trajectory(verbose=True)['trajectory'] if role == 'in' else ensure_target()
            path = TARGET if role=='in' else Path(TARGET_PATH)
            target_info = dict(target_path=str(path), target_sha256=hashlib.sha256(path.read_bytes()).hexdigest())
        phase = 'seed_bias_or_growth'
        replay_path = None if group else root/'work'/run_version/f'first_trunk_replay_{role}.sha256'
        search = dict(direction_calibration=calibration) if calibration is not None else {}
        if smith_mode is not None:
            search['smith_mode'] = smith_mode
        beam, history, stop, time_breakdown = grow(role, target, on_event=record, replay_path=replay_path, **search)
    except PassiveBudgetExhausted as exc:
        pause('solver_budget_exhausted', str(exc), solver_valid=True)
        raise
    except (Exception, KeyboardInterrupt) as exc:
        record(dict(action='stage_error', phase=phase, error_type=type(exc).__name__, error=str(exc)))
        pause('interrupted' if isinstance(exc, KeyboardInterrupt) else 'stage_error',
              str(exc) or type(exc).__name__, solver_valid=False)
        raise
    if not beam:
        message = ('没找到合格候选' if stop == 'no_legal_candidate' else '预算耗尽，尚无合格候选')
        pause(stop, message, solver_valid=True, history=history, time_breakdown=time_breakdown)
        raise RuntimeError(f'{role} {message}，诊断见 {history_path}')

    translator = ADSNetlistTranslator()
    net = folder/('best_input_circuit.net' if role=='in' else 'best_3port_circuit.net')
    net_text = translator.generate_sparam_netlist(beam[0]['graph'])
    net.write_text(net_text, encoding='utf8')
    best = beam[0]['metrics']
    best_metrics = {k:v for k,v in best.items() if k!='s_parameters'}
    candidates = [dict(path=str(net), sha256=hashlib.sha256(net.read_bytes()).hexdigest(),
                       topology=topology_fingerprint(beam[0]['graph']), metrics=best_metrics)]

    summary=dict(version=run_version, run_id=run_id, created_at=datetime.now().isoformat(),
        design='passive_growth',role=role,group=group,stop_reason=stop,candidates=candidates,history=history,history_file=str(history_path),
        time_breakdown=time_breakdown,
        metadata={'target_band_ghz':list(config.TARGET_BAND),'evaluation':'passive_S_parameters',
                  'smith_mode':smith_mode or config.PASSIVE_SMITH_SEARCH_MODE,
                  'direction_calibration':calibration, **target_info},
        point_details=best['response']['points'])
    goals=[('target_region_normalized_excess',best['normalized_excess'],'<=',0.0,'passive'),
           ('bias_isolation_'+best['isolation_parameter'],best['isolation_db'],'<=',config.IN_S31_ISOLATION_MIN_DB,'passive'),
           ('matched_transducer_gain_db',best['min_matched_transfer_db'],'>=',config.IN_S21_TARGET_DB,'passive'),
           ('dc_path',int(best['dc_connected']),'>=',1,'constraint'),
           ('feed_copper_resistance_ohm',best['dc_feed_resistance_ohm'],'<=',config.R_DC_MAX,'constraint')]
    finish_result(summary,[(role,str(net))],goals)
    if stop != 'passive_targets_met' and not summary.get('performance_pass'):
        summary['unmet_requirements'].append('正常结束条件未全部满足: '+stop)
    atomic_write_json(str(summary_path),summary)
    import sys
    tools_dir=str(root/'tools')
    if tools_dir not in sys.path: sys.path.insert(0,tools_dir)
    image=folder/('best_input_3port_structure.png' if role=='in' else 'best_output_3port_structure.png')
    try:
        from circuit_schematic_renderer import render_stage_candidate
        render_stage_candidate(net,image,summary_path)
        summary['structure_figure']={'state':'DONE','path':str(image),'source_sha256':candidates[0]['sha256']}
    except Exception as exc:
        summary['structure_figure']={'state':'FAILED','error':str(exc)}
        print(f'[{role}] 结构图生成失败: {exc}',flush=True)
    atomic_write_json(str(summary_path),summary)
    record(dict(action='stage_stop', status=stop, performance_pass=summary['performance_pass']))
    print(f'[{role}] 无源生长结束: {stop}；约束合格={summary["performance_pass"]}；候选={len(candidates)}',flush=True)
    return summary
