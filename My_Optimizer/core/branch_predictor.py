# -*- coding: utf-8 -*-
"""
branch_predictor.py —— 基于真实网络两端口探针与传输线频变响应的支路物理尺寸搜索引擎
严格遵循《版本34计划》第 2 节及工科物理定锚原则:
1. 在完整网络与一致端接条件下提取器件参考面与挂点之间的两端口 S 参数 (RF端接50Ω负载, 偏置端交流短路, 输入侧保留稳定 RC，统一到器件栅端);
2. MTEE 的 W3 严格与支路根部宽度 Wroot 动态匹配 (W3 = Wroot)，彻底杜绝固定 W3 跨线宽复用的模型失配;
3. 解析计算单段微带频变开路反射系数 Gamma_stub(f)，通过两端口探针方程推导器件端五频呈现阻抗;
4. 在工艺允许的制造公差内进行有限预算数值搜索，选出使五频最差区域距离最小的高质量物理尺寸起点;
5. 记录每个挂点的预测阻抗、预测目标距离、试算次数、探针提取开销及总耗时。
"""

import json
import math
import time
import re
import subprocess
from pathlib import Path
from typing import Dict, List, Tuple, Optional, Any
import numpy as np

import config
from circuit_graph import CircuitGraph, ComponentNode, NetNode
from microstrip import z0_from_w, lambda_g_mm, adaptive_harmonic_stub_length_bounds
from network_contract import port_net
from target_guard import region_distance
from physical_growth_dispatch import line_tracks, track_points, search_smith_grid
from license_manager import ads_environment


def extract_branch_probe_2port_s_parameters(
    graph: CircuitGraph,
    role: str,
    tap_node: str,
    w_root: float,
    run_prefix: str = "branch_probe",
    probe_prefix: str = "TL_sis_root_probe"
) -> Tuple[Dict[float, List[complex]], float]:
    """
    提取当前完整网络在器件参考面与支路接入点 (MTEE 端口 3) 之间的两端口 S 参数。
    Port 1: 器件管芯参考面 (封装漏端 / 稳定 RC 后的栅端)
    Port 2: MTEE 的支路接入端口 3 (线宽 W3 = w_root)
    偏置端按实际交流条件终接 (Short Mode=0 / 射频短路)
    RF 外部端接 50 欧姆电阻到地 (严格保证能量守恒与阻抗传递)
    """
    tick = time.monotonic()
    from ads_translator import ADSNetlistTranslator

    # 使用临时克隆图构建探针
    probe_graph = graph.clone()

    # 初始偏置扫描中，固定偏置接口尚未通过新生偏置线连接主网；
    # 它的短路终接由 bias_growth 解析加载，避免探针内保留孤立铜线。
    if probe_prefix.startswith('TL_bias'):
        for cid in list(probe_graph.components):
            c = probe_graph.components[cid]
            if (c.params.get('interface_role') in (f'{role}_bias_interface', f'{role}_bypass_interface')
                    or (c.comp_type == 'C' and 'bypass' in cid.lower())):
                probe_graph.components[cid].is_locked=False
                probe_graph.remove_component(cid)

    if role == 'in':
        # 保留稳定 RC，P1 设在器件栅端，与基波目标和完整 ADS 评估对齐。
        dev_net = port_net(probe_graph, 'gate')
        rf_net = port_net(probe_graph, 'source')
    else:
        dev_net = port_net(probe_graph, 'drain')
        rf_net = port_net(probe_graph, 'rf')

    # 识别挂点处的主干微带
    cids_at_node = probe_graph.net_to_comps.get(tap_node, [])
    main_tls = [c for c in cids_at_node if probe_graph.components[c].comp_type == 'TL'
                and not any(k in c.lower() for k in ('bias', 'vgs', 'sis', 'stub', 'trap'))]

    if not main_tls and not (role == 'in' and probe_prefix.startswith('TL_bias')
                             and any(probe_graph.components[c].comp_type in ('R','C') for c in cids_at_node)):
        raise ValueError(f"挂点 {tap_node} 处无有效主干微带")

    # 在 tap_node 处添加一个临时的微带根部引出段，其线宽严格为 w_root
    # 另一端连接探针 Port 2
    probe_port2_net = probe_graph.new_net_id("N_probe_p2")
    probe_graph.add_net(NetNode(probe_port2_net))

    probe_stub_tl_id = probe_graph.new_comp_id(probe_prefix)
    probe_graph.add_component(ComponentNode(
        probe_stub_tl_id, 'TL',
        {'W': w_root, 'L': 0.001, 'layout_side': -1},
        is_locked=True
    ))
    probe_graph.connect(probe_stub_tl_id, tap_node)
    probe_graph.connect(probe_stub_tl_id, probe_port2_net)

    # 替换外部 Port:
    # 1. 保留偏置 Port (P_VDD / P_VGS)，以便 translator 识别并加入 Short:Bias_RF
    # 2. 移除原有的 RF Port (P_Drain / P_RF_Out / P_Gate / P_Source)
    # 3. 添加 P1 接 dev_net, P2 接 probe_port2_net
    # 4. 关键: 在原外部 RF 端接点 (rf_net) 处接入 50 欧姆电阻到地!
    for p_id in list(probe_graph.components.keys()):
        c = probe_graph.components[p_id]
        if c.comp_type == 'Port':
            if any(k in p_id for k in ('VDD', 'VGS', 'Vgs', 'P3')):
                continue  # 保留偏置 Port
            c.is_locked = False
            probe_graph.remove_component(p_id)

    probe_graph.add_component(ComponentNode('P1', 'Port', {'Z0': 50.0}, is_locked=True))
    probe_graph.connect('P1', dev_net)

    probe_graph.add_component(ComponentNode('P2', 'Port', {'Z0': 50.0}, is_locked=True))
    probe_graph.connect('P2', probe_port2_net)

    # 在 rf_net 接 50 欧姆接地电阻，模拟天线/源端负载
    r_load_id = probe_graph.new_comp_id("R_probe_load")
    probe_graph.add_component(ComponentNode(r_load_id, 'R', {'R': 50.0}, is_locked=True))
    probe_graph.connect(r_load_id, rf_net)
    probe_graph.connect(r_load_id, 'N_GND')

    translator = ADSNetlistTranslator(
        f_start_ghz=config.TARGET_BAND[0],
        f_stop_ghz=config.TARGET_BAND[1],
        f_step_ghz=(config.TARGET_BAND[1] - config.TARGET_BAND[0]) / (config.TARGET_FREQ_COUNT - 1)
    )
    translator.bias_rf_short = True
    net_content = translator.generate_sparam_netlist(probe_graph)

    # 调用 ADS 求解
    env = ads_environment()
    work_dir = Path(__file__).resolve().parents[1] / "work"
    work_dir.mkdir(parents=True, exist_ok=True)
    tag = f"{run_prefix}_{int(time.time()*1000)%1000000}"
    net_path = work_dir / f"{tag}.net"
    net_path.write_text(net_content, encoding="utf-8")

    sim_exe = str(Path(config.ADS_ROOT) / "bin/hpeesofsim.exe")
    dump_exe = str(Path(config.ADS_ROOT) / "bin/dsdump.exe")

    proc = subprocess.run([sim_exe, f"{tag}.net"], cwd=work_dir, env=env,
                          capture_output=True, text=True, errors="replace", timeout=45)
    if proc.returncode != 0:
        err_msg = (proc.stderr or '') + '\n' + (proc.stdout or '')
        raise RuntimeError(f"支路两端口探针求解失败 (code {proc.returncode}):\n{err_msg}\n网表内容:\n{net_content}")

    ds_path = work_dir / f"{tag}.net.ds"
    dump_proc = subprocess.run([dump_exe, str(ds_path)], cwd=work_dir, env=env,
                               capture_output=True, text=True, errors="replace", timeout=20)
    if dump_proc.returncode != 0:
        raise RuntimeError(f"dsdump 提取支路两端口失败 (code {dump_proc.returncode})")

    # 解析五频点 S 参数 [S11, S12, S21, S22]
    freq_s = {}
    lines = dump_proc.stdout.splitlines()
    i = 0
    while i < len(lines):
        line = lines[i].strip()
        fm = re.match(r"^\d+:\s+([\d.eE+-]+)$", line)
        if fm:
            f_val = round(float(fm.group(1)) / 1e9, 2)
            vals = []
            cnt = 0
            j = i + 1
            while j < len(lines) and cnt < 4:
                c_line = lines[j].strip()
                cm = re.match(r"^\s*\(\s*([-+]?[\d.eE+-]+)\s*,\s*([-+]?[\d.eE+-]+)\s*\)\s*$", c_line)
                if cm:
                    vals.append(complex(float(cm.group(1)), float(cm.group(2))))
                    cnt += 1
                j += 1
            if len(vals) == 4:
                freq_s[f_val] = vals
            i = j
        else:
            i += 1

    # 清理临时文件
    for p in work_dir.glob(f"{tag}*"):
        try:
            p.unlink()
        except OSError:
            pass

    elapsed = time.monotonic() - tick
    return freq_s, elapsed


def calculate_single_stub_gamma(
    f_ghz: float,
    w_stub: float,
    l_stub: float
) -> Tuple[complex, complex]:
    """
    版本35新增: 解析计算单段开路微带支路在频点 f_ghz 下的输入阻抗与反射系数。
    无耗开路微带输入阻抗: Z_stub = -j * Z0 * cot(beta * l_stub)
    """
    z0 = z0_from_w(w_stub)
    lg = lambda_g_mm(f_ghz, w_stub)
    beta = 2.0 * math.pi / max(0.1, lg)
    th = beta * l_stub

    sin_th = math.sin(th)
    cos_th = math.cos(th)
    if abs(sin_th) < 1e-12:
        sin_th = 1e-12 if sin_th >= 0 else -1e-12
    cot_th = cos_th / sin_th
    z_stub = -1j * z0 * cot_th

    gamma_stub = (z_stub - 50.0) / (z_stub + 50.0)
    return z_stub, gamma_stub



def _harmonic_points(target, harmonic_target, width, length):
    points = []
    for item in target:
        freq = float(item['freq_ghz'])
        region = harmonic_target.get(round(freq, 2))
        if region:
            impedance, _ = calculate_single_stub_gamma(2 * freq, width, length)
            points.append(dict(fundamental_freq_ghz=freq, freq_ghz=2 * freq,
                stub_input_ohm=[impedance.real, impedance.imag],
                target_distance=region_distance(impedance, region)))
    return points


def _branch_cost(distances, baseline_max_dist, alpha=0.0, harmonic_points=()):
    maximum = max(distances)
    mean = sum(distances) / len(distances)
    fundamental = maximum / 0.05
    harmonic = (alpha * sum(p['target_distance'] for p in harmonic_points)
                / len(harmonic_points) / 0.50 if harmonic_points else 0.0)
    penalty = 0.0 if baseline_max_dist is None else 10.0 * max(0.0, maximum - 1.5 * baseline_max_dist)
    return fundamental + harmonic + penalty, maximum, mean, fundamental, harmonic, penalty


def predict_single_branch_response(s_params, w_stub, l_stub, target, harmonic_target=None,
                                   alpha=0.40, baseline_max_dist=None):
    points = track_points(line_tracks(w_stub, target, s_params=s_params), l_stub, target)
    harm = _harmonic_points(target, harmonic_target, w_stub, l_stub) if alpha and harmonic_target else []
    cost, maximum, mean, *_ = _branch_cost([p['distance'] for p in points], baseline_max_dist, alpha, harm)
    return cost, maximum, mean, points


def search_optimal_branch_dimensions(graph, role, tap_node, target, w_candidates=None,
                                     l_range=None, l_steps=25, w_root_candidates=None,
                                     run_prefix="branch_search", harmonic_target=None,
                                     baseline_max_dist=None, **search_options):
    """每个线宽使用各自的 MTEE 探针，比较原有离散网格中的尺寸。"""
    if not target:
        raise ValueError('支路尺寸搜索缺少器件参考面的基波目标')
    if w_candidates is None:
        w_candidates = w_root_candidates if w_root_candidates is not None else np.linspace(
            config.PASSIVE_BRANCH_WIDTH_MIN_MM, config.PASSIVE_BRANCH_WIDTH_MAX_MM,
            config.PASSIVE_BRANCH_WIDTH_POINTS).tolist()
    if l_range is None:
        lo, hi, _ = adaptive_harmonic_stub_length_bounds(w_stub_mm=1.50)
        l_range = lo, hi
    lengths = np.linspace(*l_range, l_steps).tolist()

    k = float(config.BRANCH_HARMONIC_K)
    if not math.isfinite(k) or k < 0:
        raise ValueError('支路谐波系数必须为有限非负数')
    if k and harmonic_target is None:
        name = "harmonic_loadpull_trajectory.json" if role in ('load', 'out') else "harmonic_sourcepull_trajectory.json"
        path = Path(__file__).resolve().parent / name
        if path.is_file():
            data = json.loads(path.read_text(encoding="utf-8"))
            harmonic_target = {round(float(p['freq_ghz']), 2): p['region'] for p in data['trajectory']}
    if k:
        # 旧版显式谐波回放不使用仅基波的解析界。
        search_options['checks'] = None
    alpha = k * 10.0

    probe_time = 0.0
    probe_calls = 0
    on_event = search_options.get('on_event')

    def build_tracks(width):
        nonlocal probe_time, probe_calls
        if on_event:
            on_event(dict(action='smith_probe', family='branch', width_mm=width, status='started'))
        s_params, elapsed = extract_branch_probe_2port_s_parameters(
            graph, role, tap_node, width, run_prefix=f"{run_prefix}_w{int(width * 100)}")
        probe_time += elapsed
        probe_calls += 1
        if on_event:
            on_event(dict(action='smith_probe', family='branch', width_mm=width, status='completed', elapsed_sec=elapsed))
        return line_tracks(width, target, s_params=s_params)

    def score(distances, width, length):
        points = _harmonic_points(target, harmonic_target, width, length) if k and harmonic_target else []
        return _branch_cost(distances, baseline_max_dist, alpha, points)

    tick = time.monotonic()
    best, stats = search_smith_grid([(float(w), lengths) for w in w_candidates], build_tracks,
        target, score, lambda new, old: new[0] < old[0] - 1e-5,
        family='branch', primary_tolerance=1e-5, **search_options)
    width, length, costs, predicted = best
    cost, maximum, mean, fundamental, harmonic, penalty = costs
    breakdown = dict(fundamental=fundamental, harmonic=harmonic, worst_point_penalty=penalty,
                     total=cost, harmonic_points=[])
    if k and harmonic_target:
        breakdown.update(harmonic_points=_harmonic_points(target, harmonic_target, width, length),
            harmonic_reference_plane='open_stub_input_ideal_model',
            target_reference_plane='unverified_target_file_or_argument',
            warning='stub input and target reference planes may differ; target metadata not validated')
    w, l = round(width, 4), round(length, 4)
    return dict(w_stub=w, l_stub=l, w_root=w, l_root=l, w_tip=w, l_tip=0.0,
                predicted_cost=cost, predicted_max_distance=maximum, predicted_mean_distance=mean,
                predicted_points=predicted, score_breakdown=breakdown, effective_harmonic_weight=k,
                probe_time_sec=probe_time, search_time_sec=max(0.0, time.monotonic() - tick - probe_time),
                ads_probe_calls=probe_calls, **stats)
