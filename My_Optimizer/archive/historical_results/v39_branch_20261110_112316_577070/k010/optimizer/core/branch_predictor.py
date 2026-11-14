# -*- coding: utf-8 -*-
"""
branch_predictor.py —— 基于真实网络两端口探针与传输线频变响应的支路物理尺寸搜索引擎
严格遵循《版本34计划》第 2 节及工科物理定锚原则:
1. 在完整网络与一致端接条件下提取器件参考面与挂点之间的两端口 S 参数 (RF端接50Ω负载, 偏置端交流短路, 输入侧对齐稳定网络前参考面);
2. MTEE 的 W3 严格与支路根部宽度 Wroot 动态匹配 (W3 = Wroot)，彻底杜绝固定 W3 跨线宽复用的模型失配;
3. 解析计算两段微带频变开路反射系数 Gamma_stub(f)，通过两端口探针方程推导器件端五频呈现阻抗;
4. 在工艺允许的制造公差内进行有限预算数值搜索，选出使五频最差区域距离最小的高质量物理尺寸起点;
5. 记录每个挂点的预测阻抗、预测目标距离、试算次数、探针提取开销及总耗时。
"""

import math
import os
import time
import re
import subprocess
from pathlib import Path
from typing import Dict, List, Tuple, Optional, Any
import numpy as np

import config
from circuit_graph import CircuitGraph, ComponentNode, NetNode
from microstrip import z0_from_w, lambda_g_mm, parameter_bounds, adaptive_harmonic_stub_length_bounds
from network_contract import port_net
from target_guard import region_distance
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
    Port 1: 器件管芯参考面 (drain / source-pull tee 前参考面)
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
        # 输入侧参考面严格对齐 source_region_response: 移出稳定网络，定位到 tee 节点
        gate = port_net(probe_graph, 'gate')
        stabilizers = [c for c in probe_graph.components if 'stab' in c.lower() and probe_graph.components[c].comp_type in ('R', 'C')]
        if stabilizers and gate in probe_graph.comp_to_nets[stabilizers[0]]:
            endpoints = probe_graph.comp_to_nets[stabilizers[0]]
            dev_net = next(n for n in endpoints if n != gate)
            for c in stabilizers:
                probe_graph.components[c].is_locked = False
                probe_graph.remove_component(c)
        else:
            dev_net = gate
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


def calculate_stub_gamma(
    f_ghz: float,
    w_root: float,
    l_root: float,
    w_tip: float,
    l_tip: float
) -> Tuple[complex, complex]:
    """
    解析计算两段无耗开路微带支路在频点 f_ghz 下的输入阻抗 Z_stub 与反射系数 Gamma_stub。
    级联方程:
    1. 焊盘段: 开路终端, Z_pad = -j * Z0_tip * cot(beta_tip * L_tip)
    2. 根部段: 终端接 Z_pad, 通过传输线方程变换到输入端得 Z_stub
    3. Gamma_stub = (Z_stub - 50) / (Z_stub + 50)
    """
    z0_tip = z0_from_w(w_tip)
    lg_tip = lambda_g_mm(f_ghz, w_tip)
    beta_tip = 2.0 * math.pi / max(0.1, lg_tip)
    th_tip = beta_tip * l_tip

    sin_tip = math.sin(th_tip)
    cos_tip = math.cos(th_tip)
    if abs(sin_tip) < 1e-12:
        sin_tip = 1e-12
    cot_tip = cos_tip / sin_tip
    z_pad = -1j * z0_tip * cot_tip

    z0_root = z0_from_w(w_root)
    lg_root = lambda_g_mm(f_ghz, w_root)
    beta_root = 2.0 * math.pi / max(0.1, lg_root)
    th_root = beta_root * l_root
    tan_root = math.tan(th_root)

    num = z_pad + 1j * z0_root * tan_root
    den = z0_root + 1j * z_pad * tan_root
    if abs(den) < 1e-12:
        den = 1e-12
    z_stub = z0_root * (num / den)

    gamma_stub = (z_stub - 50.0) / (z_stub + 50.0)
    return z_stub, gamma_stub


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


def predict_single_branch_response(
    s_params: Dict[float, List[complex]],
    w_stub: float,
    l_stub: float,
    target: List[Dict[str, Any]],
    harmonic_target: Optional[Dict[float, List[List[float]]]] = None,
    alpha: float = 0.40,
    baseline_max_dist: Optional[float] = None
) -> Tuple[float, float, float, List[Dict[str, Any]]]:
    """
    版本36重构: 纯代数试算单段微带支路接入后器件端的基波与二次谐波呈现阻抗，并评估尺度归一化综合代价。
    Cost = Dist_fund / sigma_fund + alpha * Cost_2f0 / sigma_harm
    """
    points = []
    distances = []
    harm_distances = []

    for item in target:
        f = item['freq_ghz']
        s_list = s_params.get(round(f, 2))
        if not s_list:
            continue
        s11, s12, s21, s22 = s_list

        z_stub, gamma_stub = calculate_single_stub_gamma(f, w_stub, l_stub)

        # 探针双端口阻抗换算方程
        g_den = 1.0 - s22 * gamma_stub
        if abs(g_den) < 1e-12:
            g_den = 1e-12
        gamma_in = s11 + (s12 * s21 * gamma_stub) / g_den

        z_den = 1.0 - gamma_in
        if abs(z_den) < 1e-12:
            z_den = 1e-12
        z_in = 50.0 * (1.0 + gamma_in) / z_den

        dist = region_distance(z_in, item['region'])
        distances.append(dist)
        points.append({
            'freq_ghz': f,
            'z_predicted': [z_in.real, z_in.imag],
            'distance': dist
        })

        if harmonic_target and round(f, 2) in harmonic_target:
            z_stub_2f, _ = calculate_single_stub_gamma(2.0 * f, w_stub, l_stub)
            h_region = harmonic_target[round(f, 2)]
            # 计算开路短路陷波支路在 2f0 处与二次谐波合格区域的距离
            d_h = region_distance(z_stub_2f, h_region)
            harm_distances.append(d_h)

    max_dist = max(distances) if distances else float('inf')
    mean_dist = sum(distances) / len(distances) if distances else float('inf')

    # 基波距离综合项
    dist_fund = mean_dist + 0.50 * max_dist

    # 谐波代价项
    if harm_distances:
        cost_2f0 = sum(harm_distances) / len(harm_distances)
    else:
        cost_2f0 = 0.0

    # 尺度归一化 (基波 sigma=0.05, 谐波 sigma=0.50)
    sigma_fund = 0.05
    sigma_harm = 0.50
    total_cost = (dist_fund / sigma_fund) + alpha * (cost_2f0 / sigma_harm)

    # 基波最差频点护栏阻尼惩罚
    if baseline_max_dist is not None and max_dist > 1.5 * baseline_max_dist:
        total_cost += 10.0 * (max_dist - 1.5 * baseline_max_dist)

    return total_cost, max_dist, mean_dist, points


def predict_branch_response(
    s_params: Dict[float, List[complex]],
    w_root: float,
    l_root: float,
    w_tip: float,
    l_tip: float,
    target: List[Dict[str, Any]]
) -> Tuple[float, float, List[Dict[str, Any]]]:
    """
    纯代数试算两段微带支路接入后器件端的五频呈现阻抗与目标区域距离。
    """
    points = []
    distances = []

    for item in target:
        f = item['freq_ghz']
        s_list = s_params.get(round(f, 2))
        if not s_list:
            continue
        s11, s12, s21, s22 = s_list

        z_stub, gamma_stub = calculate_stub_gamma(f, w_root, l_root, w_tip, l_tip)

        # 探针双端口阻抗换算方程
        g_den = 1.0 - s22 * gamma_stub
        if abs(g_den) < 1e-12:
            g_den = 1e-12
        gamma_in = s11 + (s12 * s21 * gamma_stub) / g_den

        z_den = 1.0 - gamma_in
        if abs(z_den) < 1e-12:
            z_den = 1e-12
        z_in = 50.0 * (1.0 + gamma_in) / z_den

        dist = region_distance(z_in, item['region'])
        distances.append(dist)
        points.append({
            'freq_ghz': f,
            'z_predicted': [z_in.real, z_in.imag],
            'distance': dist
        })

    max_dist = max(distances) if distances else float('inf')
    mean_dist = sum(distances) / len(distances) if distances else float('inf')
    return max_dist, mean_dist, points


def search_optimal_branch_dimensions(
    graph: CircuitGraph,
    role: str,
    tap_node: str,
    target: List[Dict[str, Any]],
    w_candidates: Optional[List[float]] = None,
    l_range: Optional[Tuple[float, float]] = None,
    l_steps: int = 25,
    w_root_candidates: Optional[List[float]] = None,
    run_prefix: str = "branch_search",
    harmonic_target: Optional[Dict[float, List[List[float]]]] = None,
    baseline_max_dist: Optional[float] = None,
    **kwargs
) -> Dict[str, Any]:
    """
    针对单段开路微带支路 (Ws, Ls)，按配置线宽分别提取自洽 MTEE 探针，
    并进行频带自适应长度代数扫描，依据基波与二次谐波归一化综合代价选出最佳物理尺寸起点。
    """
    if not target:
        try:
            from target_guard import ensure_target
            target = ensure_target()
        except Exception:
            target = []

    if w_candidates is None:
        if w_root_candidates is not None:
            w_candidates = w_root_candidates
        else:
            w_candidates = np.linspace(config.PASSIVE_BRANCH_WIDTH_MIN_MM,
                                       config.PASSIVE_BRANCH_WIDTH_MAX_MM,
                                       config.PASSIVE_BRANCH_WIDTH_POINTS).tolist()

    # 频带自适应反解理论长度区间
    if l_range is None:
        h_min, h_max, (abs_min, abs_max) = adaptive_harmonic_stub_length_bounds(w_stub_mm=1.50)
        # 版本37: 严格锁定四分之一导波长理论启发区间 [h_min, h_max]，前置杜绝短尺寸候选
        l_range = (h_min, h_max)

    # 尝试加载二次谐波目标文件
    if harmonic_target is None:
        import json
        h_file = "harmonic_loadpull_trajectory.json" if role in ('load', 'out') else "harmonic_sourcepull_trajectory.json"
        h_path = Path(__file__).resolve().parent / h_file
        if h_path.is_file():
            try:
                with open(h_path, 'r', encoding='utf-8') as f:
                    h_data = json.load(f)
                harmonic_target = {round(float(p['freq_ghz']), 2): p.get('region', [])
                                   for p in h_data.get('trajectory', [])}
            except Exception:
                harmonic_target = None

    # k is the coefficient after normalizing the fundamental coefficient to one.
    k = float(os.environ.get('MY_OPT_BRANCH_HARMONIC_K', str(getattr(config, 'HARMONIC_OBJECTIVE_WEIGHT', 0.40) / 10.0)))
    if not math.isfinite(k) or k < 0:
        raise ValueError('支路谐波系数必须为有限非负数')
    alpha = k * 10.0

    total_evals = 0
    best_res = None
    best_cost = float('inf')
    best_max_dist = float('inf')
    best_mean_dist = float('inf')

    probe_time_total = 0.0
    search_time_total = 0.0

    l_vals = np.linspace(l_range[0], l_range[1], l_steps)

    for w_s in w_candidates:
        # 为当前 Ws 提取带严格匹配 MTEE (W3 = Ws) 的探针两端口
        s_params, p_time = extract_branch_probe_2port_s_parameters(
            graph, role, tap_node, w_s, run_prefix=f"{run_prefix}_w{int(w_s*100)}"
        )
        probe_time_total += p_time

        s_tick = time.monotonic()
        for l_s in l_vals:
            total_evals += 1
            cost, max_d, mean_d, pts = predict_single_branch_response(
                s_params, float(w_s), float(l_s), target,
                harmonic_target=harmonic_target,
                alpha=alpha,
                baseline_max_dist=baseline_max_dist
            )
            if cost < best_cost - 1e-5:
                best_params = (float(w_s), float(l_s))
                best_cost = cost
                best_max_dist = max_d
                best_mean_dist = mean_d
                best_res = {
                    "w_stub": round(float(w_s), 4),
                    "l_stub": round(float(l_s), 4),
                    # 向后兼容字典键
                    "w_root": round(float(w_s), 4),
                    "l_root": round(float(l_s), 4),
                    "w_tip": round(float(w_s), 4),
                    "l_tip": 0.0,
                    "predicted_cost": cost,
                    "predicted_max_distance": max_d,
                    "predicted_mean_distance": mean_d,
                    "predicted_points": pts
                }
        search_time_total += (time.monotonic() - s_tick)

    if best_res is None:
        raise RuntimeError("支路尺寸搜索未产生有效结果")

    print(f"  [PROBE_EXTRACT] {len(w_candidates)}次探针耗时: {probe_time_total:.2f}s", flush=True)
    print(f"  [ALGEBRAIC_SCAN] 长度代数扫描耗时: {search_time_total*1000:.1f}ms (综合代价: {best_cost:.4f})", flush=True)

    # 只记录胜出起点的代价构成；不改变候选计算或排序。
    h_points = []
    if harmonic_target:
        for item in target:
            f = float(item['freq_ghz'])
            if round(f, 2) not in harmonic_target:
                continue
            z_h, _ = calculate_single_stub_gamma(2*f, *best_params)
            h_points.append(dict(fundamental_freq_ghz=f, freq_ghz=2*f,
                stub_input_ohm=[z_h.real,z_h.imag],
                target_distance=region_distance(z_h,harmonic_target[round(f,2)])))
    fund_cost = (best_mean_dist + .5*best_max_dist)/.05
    harmonic_cost = alpha*(sum(p['target_distance'] for p in h_points)/len(h_points))/.50 if h_points else 0.0
    best_res['score_breakdown'] = dict(fundamental=fund_cost, harmonic=harmonic_cost,
        worst_point_penalty=best_cost-fund_cost-harmonic_cost, total=best_cost,
        harmonic_points=h_points, harmonic_reference_plane='open_stub_input_ideal_model',
        target_reference_plane='unverified_target_file_or_argument',
        warning='stub input and target reference planes may differ; target metadata not validated')
    best_res['effective_harmonic_weight'] = k

    best_res.update({
        "numeric_search_count": total_evals,
        "probe_time_sec": probe_time_total,
        "search_time_sec": search_time_total,
        "ads_probe_calls": len(w_candidates)
    })
    return best_res
