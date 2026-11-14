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
from microstrip import z0_from_w, lambda_g_mm, parameter_bounds
from network_contract import port_net
from target_guard import region_distance


def search_first_trunk_dimensions(graph, role, target, simulator):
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
    loads=[]
    for item in target:
        f=float(item['freq_ghz'])
        i=min(range(len(response.freqs_ghz)),key=lambda k:abs(response.freqs_ghz[k]-f))
        if abs(response.freqs_ghz[i]-f)>1e-5:
            raise ValueError(f'首段探针缺少 {f:g} GHz')
        gamma=response.s11_complex[i]
        if gamma is None or abs(1-gamma)<1e-12:
            raise ValueError(f'首段探针 {f:g} GHz 阻抗无效')
        loads.append((item,50*(1+gamma)/(1-gamma)))
    best=None; scan_start=time.monotonic()
    candidates=[(float(w),float(l)) for w in np.linspace(1,5,17) for l in np.linspace(1,10,19)]
    if (1.6,1.6) not in candidates: candidates.append((1.6,1.6))
    for w,length in candidates:
        z0=z0_from_w(w); distances=[]; points=[]
        for item,z in loads:
            f=float(item['freq_ghz']);theta=2*math.pi*length/lambda_g_mm(f,w)
            c,s=math.cos(theta),math.sin(theta)
            den=z0*c+1j*z*s
            if abs(den)<1e-12: break
            zin=z0*(z*c+1j*z0*s)/den
            d=region_distance(zin,item['region'])
            distances.append(d);points.append(dict(freq_ghz=f,z_predicted=[zin.real,zin.imag],distance=d))
        if len(distances)!=len(target): continue
        score=(max(distances),sum(distances)/len(distances))
        if best is None or score<best[0]: best=(score,w,length,points)
    if best is None: raise ValueError('首段扫描无频点完整的有效候选')
    return dict(best_w=best[1],best_l=best[2],predicted_max_distance=best[0][0],
        predicted_mean_distance=best[0][1],predicted_points=best[3],numeric_search_count=len(candidates),
        search_elapsed_sec=time.monotonic()-scan_start,probe_sec=probe_sec,probe_calls=1)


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


def predict_trunk_step_response(
    s_params: Dict[float, List[complex]],
    w: float,
    l: float,
    target: List[Dict[str, Any]],
    c_block_pf: float = 15.0,
    rf_interface: Optional[Tuple[float,float]] = None
) -> Tuple[float, float, List[Dict[str, Any]]]:
    """
    利用解析传输线方程快速预测在末端接入新微带 (w, l) + (C_block + 50Ω) 负载后的呈现阻抗与目标盒距离。
    纯代数试算，绝不调用 ADS。
    """
    z0 = z0_from_w(w)
    points = []
    distances = []

    for item in target:
        f = item['freq_ghz']
        s_list = s_params.get(round(f, 2))
        if not s_list:
            raise ValueError(f'主干探针缺少频点 {f:g} GHz')
        s11, s12, s21, s22 = s_list

        lg = lambda_g_mm(f, w)
        beta = 2.0 * math.pi / max(0.1, lg)
        theta = beta * l
        tan_th = math.tan(theta)

        # 隔直电容与 50 欧姆负载的组合终端阻抗
        omega = 2.0 * math.pi * f * 1e9
        xc = 1.0 / (omega * c_block_pf * 1e-12) if c_block_pf > 0 else 0.0
        z_term = 50.0+0j
        if rf_interface is not None:
            iw,il=rf_interface
            iz0=z0_from_w(iw);itheta=2*math.pi*il/lambda_g_mm(f,iw)
            ic,isn=math.cos(itheta),math.sin(itheta)
            iden=iz0*ic+1j*z_term*isn
            if abs(iden)<1e-12: raise ValueError('射频固定接口终接奇异')
            z_term=iz0*(z_term*ic+1j*iz0*isn)/iden
        z_term -= 1j * xc

        # 终端阻抗经过微带变换到末端节点呈现的阻抗 Z_load
        num = z_term + 1j * z0 * tan_th
        den = z0 + 1j * z_term * tan_th
        if abs(den) < 1e-12:
            den = 1e-12
        z_load = z0 * (num / den)

        # 负载反射系数
        gamma_l = (z_load - 50.0) / (z_load + 50.0)

        # 经过主网络变换到器件端
        g_den = 1.0 - s22 * gamma_l
        if abs(g_den) < 1e-12:
            g_den = 1e-12
        gamma_in = s11 + (s12 * s21 * gamma_l) / g_den

        # 阻抗换算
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
    rf_interface: Optional[Tuple[float,float]] = None
) -> Dict[str, Any]:
    """
    在工艺允许范围内进行有限预算离散数值网格搜索，选取使五频目标区域偏差较小的一组 W/L。
    声明: 此为基于传输线解析方程的离散搜索，非经典 SRFT 亦非全局最优。
    """
    tick = time.monotonic()
    w_vals = np.linspace(w_range[0], w_range[1], w_steps)
    l_vals = np.linspace(l_range[0], l_range[1], l_steps)

    best_w = w_init
    best_l = l_init
    best_max_dist = float('inf')
    best_mean_dist = float('inf')
    best_points = []
    eval_count = 0

    for w in w_vals:
        for l in l_vals:
            eval_count += 1
            max_d, mean_d, pts = predict_trunk_step_response(s_params, float(w), float(l), target, c_block_pf, rf_interface)
            if max_d < best_max_dist - 1e-5 or (abs(max_d - best_max_dist) <= 1e-5 and mean_d < best_mean_dist):
                best_max_dist = max_d
                best_mean_dist = mean_d
                best_w = float(w)
                best_l = float(l)
                best_points = pts

    elapsed = time.monotonic() - tick
    return {
        "best_w": round(best_w, 4),
        "best_l": round(best_l, 4),
        "predicted_max_distance": best_max_dist,
        "predicted_mean_distance": best_mean_dist,
        "predicted_points": best_points,
        "numeric_search_count": eval_count,
        "search_elapsed_sec": elapsed
    }
