"""共享电路/接头契约：图、ADS 网表和最终板级几何使用同一组尺寸。"""
import math
import re
from pathlib import Path

import config
from circuit_graph import CircuitGraph, ComponentNode, NetNode


def port_net(graph, role):
    ids = {'drain': ('P_Drain', 'P1'), 'source': ('P_Source', 'P_Src', 'P1'),
           'gate': ('P_Gate', 'P2'), 'rf': ('P_RF_Out', 'P2'),
           'bias': ('P_VDD', 'P_VGS', 'P_Vgs', 'P3')}[role]
    for cid in ids:
        if cid in graph.comp_to_nets:
            return graph.comp_to_nets[cid][0]
    raise ValueError(f'找不到 {role} 端口')


def junctions(graph):
    result = []
    for node, cids in graph.net_to_comps.items():
        tls = [c for c in cids if graph.components[c].comp_type == 'TL']
        bypass = [c for c in tls if graph.components[c].params.get('interface_role','').endswith('_bypass_interface')]
        if bypass and len(tls) == 3:
            feeds = [c for c in tls if graph.components[c].params.get('interface_role','').endswith('_bias_interface')]
            if len(bypass) != 1 or len(feeds) != 1:
                raise ValueError(f'{node}: 偏置去耦三通需要唯一电源和电容接口')
            remaining = [c for c in tls if c not in bypass and c not in feeds]
            if len(remaining) != 1:
                raise ValueError(f'{node}: 偏置去耦三通需要唯一偏置线')
            # liu_final：P1 偏置线、P2 电源接口、P3 去耦接口。
            main = remaining + feeds
            result.append(dict(net=node,type='TEE',main=main,branch=bypass[0],branches=bypass,
                widths=[float(graph.components[c].params['W']) for c in main+bypass]))
            continue
        branches = [c for c in tls if any(k in c.lower() for k in ('bias', 'sis_root', 'stub', 'trap'))]
        if len(tls)==1 and len(branches)==1 and 'bias' in branches[0].lower():
            # 初始输入偏置接点：两侧为隔直 C 和并联稳定 RC，主微带尚未长出。
            groups={}
            for cid in cids:
                comp=graph.components[cid]; ns=graph.comp_to_nets[cid]
                if comp.comp_type in ('C','R') and len(ns)==2:
                    other=next(n for n in ns if n!=node)
                    if not graph.nets[other].is_ground: groups.setdefault(other,[]).append(cid)
            groups = dict(sorted(groups.items(), key=lambda item: not any('stab' in c.lower() for c in item[1])))
            adjacent=[graph.components[c] for n in groups for c in graph.net_to_comps[n]
                      if graph.components[c].comp_type=='TL' and c not in branches
                      and not graph.components[c].params.get('interface_role')]
            external_port = len(groups)==1 and any(graph.components[c].comp_type=='Port' for c in cids)
            if (len(groups)==2 or external_port) and adjacent:
                w=float(adjacent[0].params['W'])
                result.append(dict(net=node,type='TEE',main=[],branch=branches[0],branches=branches,
                                   widths=[w,w,float(graph.components[branches[0]].params['W'])],
                                   lumped_groups=list(groups.values()),external_port=external_port))
            continue
        if len(tls) < 2 or len(branches) not in (1, 2):
            continue
        main = [c for c in tls if c not in branches]
        if len(main) == 0:
            continue
        if len(main) not in (1, 2):
            raise ValueError(f'{node}: 接头主路数量异常')
        if len(main) == 1 and not any(graph.components[c].comp_type in ('Port', 'C', 'R') for c in cids):
            continue
        ws = [float(graph.components[c].params['W']) for c in main]
        if len(ws) == 1:
            # 输入主干偏置三通的另一端经稳定RC连向器件侧主干。
            rc_sides = set()
            for cid in cids:
                comp = graph.components[cid]
                if comp.comp_type == 'R' and 'stab' in cid.lower():
                    rc_sides.update(n for n in graph.comp_to_nets[cid] if n != node)
            nearest = {c for n in rc_sides for c in graph.net_to_comps[n]
                       if graph.components[c].comp_type == 'TL'}
            if len(nearest) > 1:
                raise ValueError(f'{node}: 稳定RC器件侧存在多个最近微带')
            rc_width = float(graph.components[next(iter(nearest))].params['W']) if nearest else ws[0]
            ws = [rc_width, ws[0]]
        b_ws = [float(graph.components[b].params['W']) for b in branches]
        j_type = 'CROSS' if len(branches) == 2 else 'TEE'
        result.append({
            'net': node,
            'type': j_type,
            'main': main,
            'branch': branches[0],
            'branches': branches,
            'widths': ws + b_ws
        })
    return result


def validate_junction_widths(widths, branch_comp_id=''):
    """MTEE_ADS 或 MSCROSS 基础几何检查，宽主干直通三通/十字接头由阶段四 HFSS 全波倒圆角精确建模。"""
    if len(widths) not in (3, 4):
        raise ValueError(f"接头端口数异常: {widths}")
    min_w_main = (getattr(config, 'TL_BIAS_HIGH_Z_MIN_WIDTH_MM', 0.80)
                  if 'bypass_interface' in str(branch_comp_id).lower()
                  else getattr(config, 'TL_MIN_WIDTH_MM', 1.00))
    is_hz = (branch_comp_id == 'TL_bias') or ('bias' in str(branch_comp_id).lower() and 'lp' not in str(branch_comp_id).lower())
    min_w_branch = getattr(config, 'TL_BIAS_HIGH_Z_MIN_WIDTH_MM', 0.80) if is_hz else min_w_main

    w1, w2 = widths[0], widths[1]
    if not (math.isfinite(w1) and w1 >= min_w_main - 1e-9):
        raise ValueError(f"接头主路端口 1 线宽异常: {w1:.4f} < {min_w_main:.2f}")
    if not (math.isfinite(w2) and w2 >= min_w_main - 1e-9):
        raise ValueError(f"接头主路端口 2 线宽异常: {w2:.4f} < {min_w_main:.2f}")
    for k, w_b in enumerate(widths[2:], 3):
        if not (math.isfinite(w_b) and w_b >= min_w_branch - 1e-9):
            raise ValueError(f"接头支路端口 {k} [{branch_comp_id}] 线宽异常: {w_b:.4f} < {min_w_branch:.2f}")


def prepare_junction_geometry(graph):
    """版本二十八：彻底废除短窄颈切片（jneck）和阶梯切片，直连三通，保持微带连续。"""
    return graph


def validate_graph_junctions(graph):
    for j in junctions(graph):
        validate_junction_widths(j['widths'], branch_comp_id=j.get('branch', ''))


def place_stub_on_uniform_trunk(graph):
    """版本二十八：支节直接挂接到主干三通上，不再生造 pre_tail 碎片。"""
    return graph


def graph_from_netlist(text, role='out'):
    """保留 R/C 和动态实例；微带尺寸直接映射为网表标称值，彻底废除 MTEE 扣减补偿。"""
    graph = CircuitGraph('InputNetwork' if role == 'in' else 'OutputNetwork')
    parent = {}
    def find(n):
        parent.setdefault(n, n)
        if parent[n] != n:
            parent[n] = find(parent[n])
        return parent[n]
    tees = []
    for line in text.splitlines():
        if re.match(r'\s*MSTEP:', line):
            t = line.split()
            parent[find(t[2])] = find(t[1])
        if re.match(r'\s*MTEE(?:_ADS)?:', line):
            t = line.split()
            widths = [float(re.search(rf'W{i}=([\d.eE+-]+)', line)[1]) for i in (1, 2, 3)]
            tees.append((t[1:4], widths))
            for n in t[2:4]:
                parent[find(n)] = find(t[1])
        if re.match(r'\s*(?:MSCROSS|MCROSO):', line):
            t = line.split()
            widths = [float(re.search(rf'W{i}=([\d.eE+-]+)', line)[1]) for i in (1, 2, 3, 4)]
            tees.append((t[1:5], widths))
            for n in t[2:5]:
                parent[find(n)] = find(t[1])
    def add(cid, typ, nodes, params):
        graph.add_component(ComponentNode(cid, typ, params))
        for node in nodes:
            n = find(node)
            if n not in graph.nets:
                graph.add_net(NetNode(n, n == '0'))
            graph.connect(cid, n)
    for line in text.splitlines():
        t = line.split()
        if not t:
            continue
        if t[0].startswith('MLIN:'):
            w = float(re.search(r'W=([\d.eE+-]+)', line)[1])
            l = float(re.search(r'L=([\d.eE+-]+)', line)[1])
            cid = t[0].split(':')[1]
            params = {'W': w, 'L': l}
            side = re.search(r'\blayout_side=(-?1)\b', line)
            if side:
                params['layout_side'] = int(side[1])
            if 'junction_neck=1' in line:
                params['junction_neck'] = True
            role_match = re.search(r'\binterface_role=((?:in|out)_(?:rf|bias|bypass)_interface)\b', line)
            if role_match:
                params['interface_role'] = role_match[1]
            add(cid, 'TL', t[1:3], params)
            if role_match:
                graph.components[cid].is_locked = True
        elif t[0].startswith(('C:', 'R:')):
            typ = t[0][0]
            value = float(re.search(rf'\b{typ}=([\d.eE+-]+)', line)[1])
            add(t[0].split(':')[1], typ, t[1:3], {typ: value})
        elif t[0].startswith('Port:'):
            m = re.search(r'Num=(\d+)', line)
            if not m:
                continue
            num = int(m[1])
            ids = ('P_Source', 'P_Gate', 'P_VGS') if role == 'in' else ('P_Drain', 'P_RF_Out', 'P_VDD')
            if num <= 3:
                add(ids[num-1], 'Port', [t[1]], {'Z0': 50.0})
    return graph


def refresh_netlist_junctions(text, role):
    """CMA 改 MLIN 后重新编译接头，网表与图尺寸直接保持一致。"""
    from ads_translator import ADSNetlistTranslator
    widths = {}
    for line in text.splitlines():
        if line.lstrip().startswith('MLIN:'):
            fields = line.split()
            w = float(re.search(r'\bW=([\d.eE+-]+)', line)[1])
            for node in fields[1:3]:
                widths.setdefault(node, []).append(w)
    def update_tee(match):
        line = match[0]
        nodes = line.split()[1:4]
        ws = [widths.get(n, []) for n in nodes]
        # 只对稳定RC跨端口取值；其他无微带端沿原逻辑处理。
        for i in (0, 1):
            if ws[i]:
                continue
            nearby = []
            for raw in text.splitlines():
                t = raw.split()
                if len(t) >= 3 and t[0].startswith('R:') and 'stab' in t[0].lower() and nodes[i] in t[1:3]:
                    nearby.extend(widths.get(t[2] if t[1] == nodes[i] else t[1], []))
            if len(nearby) > 1:
                raise ValueError(f'MTEE 稳定RC远端存在多个微带: {nodes[i]}')
            if nearby:
                ws[i] = nearby
        if not ws[0] and not ws[1]:
            # 输入初始接点两侧是隔直电容与稳定 RC，器件侧微带位于 RC 另一端。
            nearby=[]
            for raw in text.splitlines():
                t=raw.split()
                if len(t)<3 or not t[0].startswith('R:') or 'stab' not in t[0].lower(): continue
                for node in nodes[:2]:
                    if node in t[1:3]:
                        other=t[2] if t[1]==node else t[1]
                        nearby.extend(widths.get(other,[]))
            if len(nearby)!=1:
                raise ValueError(f'MTEE集总主路缺少唯一器件侧微带: {nodes}')
            ws[0]=ws[1]=nearby
        for i in (0, 1):
            if not ws[i]:
                ws[i] = ws[1-i]
        if any(len(w) != 1 for w in ws):
            raise ValueError(f'MTEE端口未唯一对应微带: {nodes}')
        for i, w in enumerate(ws, 1):
            line = re.sub(rf'\bW{i}=[\d.eE+-]+', f'W{i}={w[0]:.6f}', line)
        return line
    def update_cross(match):
        line = match[0]
        nodes = line.split()[1:5]
        ws = [widths.get(n, []) for n in nodes]
        for i in (0, 1):
            if not ws[i]:
                ws[i] = ws[1-i]
        for i, w in enumerate(ws, 1):
            if w:
                line = re.sub(rf'\bW{i}=[\d.eE+-]+', f'W{i}={w[0]:.6f}', line)
        return line
    text = re.sub(r'^\s*MTEE(?:_ADS)?:[^\r\n]+', update_tee, text, flags=re.M)
    text = re.sub(r'^\s*(?:MSCROSS|MCROSO):[^\r\n]+', update_cross, text, flags=re.M)
    graph = graph_from_netlist(text, role)
    validate_graph_junctions(graph)
    from board_geometry import validate_geometry
    validate_geometry(graph, role)
    return ADSNetlistTranslator().generate_sparam_netlist(graph)


def band_average(freqs, values):
    if len(freqs) != len(values) or len(freqs) < 2:
        raise ValueError('频带平均需要完整频点及数值')
    if not all(math.isfinite(float(x)) for x in (*freqs, *values)) or any(b <= a for a, b in zip(freqs, freqs[1:])):
        raise ValueError('频点必须递增，指标必须有限')
    return sum((b-a)*(u+v)/2 for a,b,u,v in zip(freqs,freqs[1:],values,values[1:]))/(freqs[-1]-freqs[0])


def evaluation_key(graph, role, context=''):
    """Exact in-memory identity: connectivity, parameters, model, configuration and boundary."""
    import hashlib
    from ads_translator import ADSNetlistTranslator
    settings = repr(sorted((k, repr(v)) for k,v in vars(config).items() if k.isupper()))
    model = Path(config.CGH40_LIB_PATH).read_bytes()
    root=Path(__file__).resolve().parent
    targets=b''.join(path.read_bytes() for path in [root/'broadband_zopt_trajectory.json',
        root/'broadband_gate_z_trajectory.json'] if path.is_file())
    # Include unexported parameters and terminal ordering as well as ADS netlist precision.
    state = repr([(cid, c.comp_type, sorted(c.params.items()), c.is_locked,
                   graph.comp_to_nets[cid]) for cid,c in sorted(graph.components.items())])
    net = ADSNetlistTranslator().generate_sparam_netlist(graph)
    return hashlib.sha256((role+settings+state+context+net).encode('utf8')+model+targets).hexdigest()


def hb_metrics(points, *, stability=None, s11_worst=None, isolation=None):
    freqs = config.target_freqs()
    if set(map(float, points)) != set(freqs):
        raise ValueError('HB频点与配置不一致')
    points={float(f):p for f,p in points.items()}
    data = [points[f] for f in freqs]
    for key in ('pae','pout','pdc','gain','pin_accepted_w'):
        if not all(math.isfinite(float(p[key])) for p in data):
            raise ValueError('HB指标缺失或非有限: '+key)
    pae_values = [p['pae'] for p in data]
    averaging = getattr(config, 'CMA_PAE_AVERAGING', 'trapezoidal')
    if averaging not in ('trapezoidal', 'arithmetic'):
        raise ValueError('未知 CMA PAE 平均方式')
    result = dict(pae_mean=(sum(pae_values)/len(pae_values) if averaging == 'arithmetic'
                            else band_average(freqs,pae_values)),
                  pae_min=min(p['pae'] for p in data), pout_min=min(p['pout'] for p in data),
                  gain_mean=band_average(freqs,[p['gain'] for p in data]),
                  gain_min=min(p['gain'] for p in data), points=points,
                  s11_worst=s11_worst, isolation=isolation or {}, stability=stability)
    if stability is not None:
        if not all(math.isfinite(float(stability[k])) for k in ('in_band_k_min','in_band_b1_min')):
            raise ValueError('整机稳定性指标非有限')
        result['stability_gap'] = max(0.0,config.IN_STABILITY_K_MIN-stability['in_band_k_min']) + max(0.0,-stability['in_band_b1_min'])
        if not stability['is_in_band_unconditionally_stable']:
            result['stability_gap'] = max(result['stability_gap'],config.HB_COMPARE_TOL)
    else:
        result['stability_gap'] = 0.0  # ideal-input output-only test, no active two-port stability claim
    return result


def hb_objective(metrics):
    """Feasibility tiers, then continuous mean PAE; no duplicate gain penalty.

    The configured minimum PAE floor protects troughs. Matching/isolation break efficiency ties
    and remain separate acceptance checks; they cannot buy away mean efficiency.
    """
    checked=[metrics['pae_mean'],metrics['pae_min'],metrics['pout_min'],metrics.get('stability_gap',0.0),
             *metrics.get('isolation',{}).values()]
    if metrics.get('s11_worst') is not None: checked.append(metrics['s11_worst'])
    if not all(math.isfinite(float(v)) for v in checked):
        raise ValueError('HB目标包含非有限指标')
    tol = config.HB_COMPARE_TOL
    gaps = (metrics.get('stability_gap',0.0),
            max(0.0,config.POUT_MIN_FLOOR-metrics['pout_min']),
            max(0.0,config.HB_PAE_MIN_PERCENT-metrics['pae_min']))
    level, gap = 0, 0.0
    for tier, deficit in zip((3,2,1),gaps):
        if deficit >= tol:
            level, gap = tier, deficit
            break
    reflection = metrics.get('s11_worst')
    reflection = max(0.0,reflection-config.IN_S11_WORST_THRESHOLD_DB) if reflection is not None else 0.0
    isolation = sum(max(0.0,x-config.IN_S31_ISOLATION_MIN_DB) for x in metrics.get('isolation',{}).values())
    rank = (level,gap,-metrics['pae_mean'],-metrics['pae_min'],reflection,isolation)
    # Scalar loss is a diagnostic; CMA and retained-best selection use the full rank.
    loss = level+gap/(1+gap) if level else -metrics['pae_mean']/100.0
    return dict(rank=rank,loss=loss,score=metrics['pae_mean'],gaps=gaps)


def hb_better(candidate, baseline):
    for new, old in zip(hb_objective(candidate)['rank'],hb_objective(baseline)['rank']):
        if abs(new-old) > config.HB_COMPARE_TOL:
            return new < old
    return False


def evaluation_record(graph, result, role):
    import hashlib
    from ads_translator import ADSNetlistTranslator
    net = ADSNetlistTranslator().generate_sparam_netlist(graph)
    metrics = result.hb_metrics
    return dict(netlist=net,netlist_sha256=hashlib.sha256(net.encode('utf8')).hexdigest(),
                metrics=metrics,objective=hb_objective(metrics),
                averaging='trapezoidal_integral_over_frequency_span',
                boundary='ideal_source_output_only' if role=='out' else 'physical_input_and_output',
                evaluation_key=result.evaluation_key)


def source_targets_at_gate(points):
    """将 RC 之前的源阻抗样本换算到栅极；目标文件本身不修改。"""
    out = []
    for point in points:
        omega = 2*math.pi*float(point['freq_ghz'])*1e9
        zrc = 1/(1/float(config.IN_R_STAB_OHM)+1j*omega*float(config.IN_C_STAB_PF)*1e-12)
        row = dict(point)
        row['region'] = [dict(s, r=float(s['r'])+zrc.real, x=float(s['x'])+zrc.imag)
                         if isinstance(s,dict) else [float(s[0])+zrc.real,float(s[1])+zrc.imag]
                         for s in point['region']]
        if 'r_opt' in row and 'x_opt' in row:
            row['r_opt'] = float(row['r_opt'])+zrc.real
            row['x_opt'] = float(row['x_opt'])+zrc.imag
        row['reference_plane'] = 'gate_after_stabilizer'
        out.append(row)
    return out


def output_region_response(response, points):
    """50-ohm RF termination, bias RF short, viewed from the packaged drain."""
    from target_guard import region_distance
    if not response.success:
        raise RuntimeError('漏端参考面 ADS 求解失败: '+response.error_msg)
    values = []
    for point in points:
        f = float(point['freq_ghz'])
        matches = [i for i, freq in enumerate(response.freqs_ghz) if abs(freq-f) <= 1e-5]
        if len(matches) != 1:
            raise ValueError(f'漏端参考面缺少唯一 ADS 频点: {f:g} GHz')
        gamma = response.s11_complex[matches[0]]
        if gamma is None or not math.isfinite(abs(gamma)) or abs(1-gamma) < 1e-15:
            raise ValueError(f'漏端参考面阻抗无效: {f:g} GHz')
        z = 50*(1+gamma)/(1-gamma)
        values.append(dict(freq_ghz=f, z_actual=[z.real,z.imag], distance=region_distance(z,point['region'])))
    return dict(reference_plane='package_drain', points=values, max_distance=max(p['distance'] for p in values))


def source_region_response(graph, points, simulate):
    """Source impedance before the stabilizing RC, as in source-pull.

    Bias is RF grounded by the supplied simulator, external source is 50 ohm.
    The device and its stabilizing RC belong to the source-pull testbench.
    """
    from target_guard import region_distance
    model = graph.clone()
    gate = port_net(model,'gate')
    stabilizers = [c for c in model.components if 'stab' in c.lower() and model.components[c].comp_type in ('R','C')]
    gate_reference = bool(points and points[0].get('reference_plane') == 'gate_after_stabilizer')
    if stabilizers and not gate_reference:
        endpoints = model.comp_to_nets[stabilizers[0]]
        if gate not in endpoints or len(endpoints)!=2:
            raise ValueError('源目标参考面：稳定RC端点异常')
        tee = next(n for n in endpoints if n!=gate)
        if any(set(model.comp_to_nets[c])!=set(endpoints) for c in stabilizers):
            raise ValueError('源目标参考面：稳定RC不是同端点并联')
        pid = next(c for c in model.components if model.components[c].comp_type=='Port' and model.comp_to_nets[c]==[gate])
        model.disconnect(pid,gate);model.connect(pid,tee)
        for c in stabilizers:
            model.components[c].is_locked=False;model.remove_component(c)
    response = simulate(model)
    if not response.success:
        raise RuntimeError('源阻抗参考面ADS求解失败: '+response.error_msg)
    values=[]
    for point in points:
        f=float(point['freq_ghz'])
        idx=min(range(len(response.freqs_ghz)),key=lambda i:abs(response.freqs_ghz[i]-f))
        if abs(response.freqs_ghz[idx]-f)>1e-5:
            raise ValueError('源阻抗参考面缺少目标频点')
        gamma=response.s22_complex[idx]
        if gamma is None or not math.isfinite(abs(gamma)) or abs(1-gamma)<1e-15:
            raise ValueError('源阻抗参考面阻抗非有限')
        z=50*(1+gamma)/(1-gamma)
        distance=region_distance(z,point['region'])
        if not math.isfinite(distance): raise ValueError('源区域距离非有限')
        values.append(dict(freq_ghz=f,z_source=[z.real,z.imag],distance=distance))
    return dict(reference_plane='gate_after_stabilizer' if gate_reference else 'Tee11_before_stabilizer',max_distance=max(v['distance'] for v in values),points=values)
