# -*- coding: utf-8 -*-
"""
trunk_predictor.py —— 基于完整网络多频响应与传输线关系的主干尺寸数值搜索引擎
遵循《版本34计划》第 1 节及工科物理定锚原则:
1. 基于当前完整网络在各评价频点的复数两端口 S 参数（保留既有偏置、主干、支路及 MTEE）;
2. 利用新微带的特性阻抗与电长度关系，精确考虑隔直电容与终端阻抗，快速计算不同 W/L 接入末端后的五频器件参考面阻抗;
3. 以各频点到对应目标区域的最差距离为主要指标，进行有限预算的两变量离散数值网格搜索;
4. 明确声明: 此数值搜索为基于传输线解析关系的工程离散试算，不声称经典 SRFT 或全局最优;
5. 记录试算次数、预测阻抗、ADS 调用次数及耗时。
"""

import math
import time
from typing import Dict, List, Tuple, Optional, Any
import numpy as np

import config
from circuit_graph import CircuitGraph, ComponentNode, NetNode
from microstrip import z0_from_w, lambda_g_mm
from network_contract import port_net
from physical_growth_dispatch import line_tracks, search_smith_grid, track_points


def search_first_trunk_dimensions(graph, role, target, simulator, *, replay_path=None, **search_options):
    """探测首段外侧固定网络，在器件侧串接候选传输线进行多频搜索。"""
    import uuid
    probe = graph.clone()
    line = probe.components.get('TL_main')
    if line is None:
        raise ValueError('首段探针缺少待替换微带')
    device = port_net(probe, 'gate' if role == 'in' else 'drain')
    nodes = probe.comp_to_nets['TL_main']
    if device not in nodes or len(nodes) != 2:
        raise ValueError('首段微带未直接连接器件参考面')
    load_side = next(n for n in nodes if n != device)
    external = port_net(probe, 'source' if role == 'in' else 'rf')
    probe.remove_component('TL_main')
    for cid in list(probe.components):
        c = probe.components[cid]
        if (c.comp_type == 'Port' or c.params.get('interface_role') in (f'{role}_bias_interface', f'{role}_bypass_interface')
                or (c.comp_type == 'C' and any(probe.nets[n].is_ground for n in probe.comp_to_nets[cid]))):
            c.is_locked = False
            probe.remove_component(cid)
    probe.add_component(ComponentNode('P1','Port',{'Z0':50.0},is_locked=True))
    probe.add_component(ComponentNode('P2','Port',{'Z0':50.0},is_locked=True))
    probe.connect('P1',load_side); probe.connect('P2',external)
    started=time.monotonic()
    response=simulator.simulate(probe,run_id='seed_probe_'+uuid.uuid4().hex[:12])
    probe_sec=time.monotonic()-started
    if not response.success:
        raise RuntimeError('首段固定网络探针失败: '+response.error_msg)
    loads = {}
    for item in target:
        f = float(item['freq_ghz'])
        index = min(range(len(response.freqs_ghz)), key=lambda i: abs(response.freqs_ghz[i]-f))
        if abs(response.freqs_ghz[index]-f) > 1e-5:
            raise ValueError(f'首段探针缺少 {f:g} GHz')
        gamma = response.s11_complex[index]
        if gamma is None or abs(1-gamma) < 1e-12:
            raise ValueError(f'首段探针 {f:g} GHz 阻抗无效')
        loads[round(f, 2)] = 50*(1+gamma)/(1-gamma)
    scan_start = time.monotonic()
    grid = [(float(w), tuple(float(l) for l in np.linspace(1,10,19))) for w in np.linspace(1,5,17)]
    grid.append((1.6, (1.6,)))
    checks = search_options.get('checks')
    family = 'first_trunk'
    log = search_options.get('on_event')
    if replay_path is not None and checks is not None and family not in checks:
        import hashlib
        from pathlib import Path
        fingerprint = hashlib.sha256(repr((target, loads, grid, np.__version__)).encode('utf8'))
        for name in ('trunk_predictor.py', 'physical_growth_dispatch.py', 'microstrip.py', '../config.py'):
            fingerprint.update((Path(__file__).parent / name).read_bytes())
        proof = fingerprint.hexdigest()
        try:
            cache_hit = replay_path.read_text(encoding='utf8').strip() == proof
        except OSError:
            cache_hit = False
        if cache_hit:
            checks[family] = True
        if log:
            log(dict(action='smith_seed_replay_cache', family=family, reused=cache_hit))
    else:
        proof = None

    (w, length, (maximum, mean), points), stats = search_smith_grid(
        grid, lambda width: line_tracks(width,target,None,loads), target,
        _trunk_score, lambda candidate, incumbent: candidate < incumbent,
        family=family, **search_options)
    if proof is not None and stats['pruning_verified'] and stats['replay_grid_points']:
        # A partial cache cannot grant permission, because the complete fingerprint must match.
        try:
            replay_path.parent.mkdir(parents=True, exist_ok=True)
            replay_path.write_text(proof, encoding='utf8')
        except OSError as exc:
            if log:
                log(dict(action='smith_seed_replay_cache', family=family, status='write_failed', error=str(exc)))
    return dict(best_w=w, best_l=length, predicted_max_distance=maximum,
                predicted_mean_distance=mean, predicted_points=points,
                search_elapsed_sec=time.monotonic()-scan_start, probe_sec=probe_sec,
                probe_calls=1, **stats)


def extract_trunk_2port_s_parameters(
    graph: CircuitGraph,
    role: str,
    evaluator: Any,
    run_prefix: str = "trunk_probe",
    end_node: Optional[str] = None
) -> Tuple[Dict[float, List[complex]], float]:
    """
    提取当前完整网络在器件参考面与主干末端之间的两端口 S 参数。
    Port 1: 器件管芯参考面 (drain / gate)
    Port 2: 主干末端 (N_main_rf / net_src_rf)
    偏置端按实际交流条件终接 (Short Mode=0 / 射频短路)
    """
    tick = time.monotonic()
    from ads_translator import ADSNetlistTranslator
    from license_manager import ads_environment
    import subprocess
    from pathlib import Path
    import re

    # 识别末端 net 与器件 net
    dev_net = port_net(graph, 'gate' if role == 'in' else 'drain')
    end_net = end_node or ('net_src_rf' if role == 'in' else 'N_main_rf')

    # 使用临时克隆图构建两端口探针
    probe_graph = graph.clone()
    # 外侧终接由解析模型加载；探针中不能保留悬空的隔直电容和接口线。
    block_id = 'C_Block_In' if role == 'in' else 'C_Block'
    if block_id not in probe_graph.components:
        raise ValueError('主干探针缺少隔直电容')
    probe_graph.components[block_id].is_locked=False
    probe_graph.remove_component(block_id)
    for cid in list(probe_graph.components):
        if probe_graph.components[cid].params.get('interface_role') == f'{role}_rf_interface':
            probe_graph.components[cid].is_locked=False
            probe_graph.remove_component(cid)

    # 替换外部 Port: 确保 Port 1 接 dev_net, Port 2 接 end_net
    # 移除原有的固定 RF Port，但保留偏置 Port (P_VDD / P_VGS) 以便自动生成射频短路
    for p_id in list(probe_graph.components.keys()):
        c = probe_graph.components[p_id]
        if c.comp_type == 'Port':
            if any(k in p_id for k in ('VDD', 'VGS', 'Vgs', 'P3')):
                continue
            c.is_locked = False
            probe_graph.remove_component(p_id)

    probe_graph.add_component(ComponentNode('P1', 'Port', {'Z0': 50.0}, is_locked=True))
    probe_graph.connect('P1', dev_net)

    probe_graph.add_component(ComponentNode('P2', 'Port', {'Z0': 50.0}, is_locked=True))
    probe_graph.connect('P2', end_net)

    translator = ADSNetlistTranslator(
        f_start_ghz=config.TARGET_BAND[0],
        f_stop_ghz=config.TARGET_BAND[1],
        f_step_ghz=(config.TARGET_BAND[1] - config.TARGET_BAND[0]) / (config.TARGET_FREQ_COUNT - 1)
    )
    # 强制偏置端为交流射频短路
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
        raise RuntimeError(f"主干两端口探针求解失败 (code {proc.returncode}): {proc.stderr or proc.stdout}")

    ds_path = work_dir / f"{tag}.net.ds"
    dump_proc = subprocess.run([dump_exe, str(ds_path)], cwd=work_dir, env=env,
                               capture_output=True, text=True, errors="replace", timeout=20)
    if dump_proc.returncode != 0:
        raise RuntimeError(f"dsdump 提取两端口失败 (code {dump_proc.returncode})")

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


def _terminal_loads(target, c_block_pf, rf_interface):
    loads = {}
    for point in target:
        f = float(point['freq_ghz'])
        z = 50+0j
        if rf_interface is not None:
            width, length = rf_interface
            zc = z0_from_w(width)
            theta = 2*math.pi*length/lambda_g_mm(f,width)
            c, s = math.cos(theta), math.sin(theta)
            denominator = zc*c+1j*z*s
            if abs(denominator) < 1e-12:
                raise ValueError('射频固定接口终接奇异')
            z = zc*(z*c+1j*zc*s)/denominator
        if c_block_pf > 0:
            z -= 1j/(2*math.pi*f*1e9*c_block_pf*1e-12)
        loads[round(f, 2)] = z
    return loads


def _trunk_score(distances, width=None, length=None):
    return max(distances), sum(distances)/len(distances)


def predict_trunk_step_response(
    s_params: Dict[float, List[complex]], w: float, l: float, target: List[Dict[str, Any]],
    c_block_pf: float = 15.0, rf_interface: Optional[Tuple[float,float]] = None
) -> Tuple[float, float, List[Dict[str, Any]]]:
    """Predict the existing network with the new line and its actual RF termination."""
    tracks = line_tracks(w,target,s_params,_terminal_loads(target,c_block_pf,rf_interface))
    points = track_points(tracks,l,target)
    maximum, mean = _trunk_score([p['distance'] for p in points])
    return maximum, mean, points


def search_optimal_trunk_dimensions(
    s_params: Dict[float, List[complex]],
    target: List[Dict[str, Any]],
    w_init: float,
    l_init: float,
    w_range: Tuple[float, float] = (1.00, 5.00),
    l_range: Tuple[float, float] = (1.00, 10.00),
    w_steps: int = 17,
    l_steps: int = 19,
    c_block_pf: float = 15.0,
    rf_interface: Optional[Tuple[float,float]] = None,
    **search_options
) -> Dict[str, Any]:
    """Select initial dimensions on the existing discrete grid with Smith arc bounds."""
    tick = time.monotonic()
    lengths = tuple(float(l) for l in np.linspace(*l_range,l_steps))
    grid = [(float(w),lengths) for w in np.linspace(*w_range,w_steps)]
    loads = _terminal_loads(target,c_block_pf,rf_interface)

    def improves(candidate, incumbent):
        maximum, mean = candidate
        best_maximum, best_mean = incumbent
        return maximum < best_maximum - 1e-5 or (
            abs(maximum-best_maximum) <= 1e-5 and mean < best_mean)

    (w, length, (maximum, mean), points), stats = search_smith_grid(
        grid, lambda width: line_tracks(width,target,s_params,loads),
        target, _trunk_score, improves, family='extended_trunk', primary_tolerance=1e-5, **search_options)
    return dict(best_w=round(w,4), best_l=round(length,4), predicted_max_distance=maximum,
                predicted_mean_distance=mean, predicted_points=points,
                search_elapsed_sec=time.monotonic()-tick, **stats)
