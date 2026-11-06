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


def extract_trunk_2port_s_parameters(
    graph: CircuitGraph,
    role: str,
    evaluator: Any,
    run_prefix: str = "trunk_probe"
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
    end_net = 'net_src_rf' if role == 'in' else 'N_main_rf'

    # 使用临时克隆图构建两端口探针
    probe_graph = graph.clone()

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
    c_block_pf: float = 15.0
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
            continue
        s11, s12, s21, s22 = s_list

        lg = lambda_g_mm(f, w)
        beta = 2.0 * math.pi / max(0.1, lg)
        theta = beta * l
        tan_th = math.tan(theta)

        # 隔直电容与 50 欧姆负载的组合终端阻抗
        omega = 2.0 * math.pi * f * 1e9
        xc = 1.0 / (omega * c_block_pf * 1e-12) if c_block_pf > 0 else 0.0
        z_term = 50.0 - 1j * xc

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
    l_range: Tuple[float, float] = (1.00, 15.00),
    w_steps: int = 17,
    l_steps: int = 29,
    c_block_pf: float = 15.0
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
            max_d, mean_d, pts = predict_trunk_step_response(s_params, float(w), float(l), target, c_block_pf)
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
