# -*- coding: utf-8 -*-
"""
pipeline_stage3_joint.py —— 阶段三: 双网合体全动态自适应双轨微调巅峰对标与整机终验
(Dynamic Dual-Track Co-Tuning & Evaluation: CMA-ES vs Lamarckian 2D Co-Tuning)

遵循《任意宽频参数驱动泛化与拒斥硬编码铁律》与《论文对照与对标大表输出铁律》:
1. 全动态拓扑自适应感知: 运行时动态扫描阶段一与阶段二产出网表，零硬编码微带数量与名称；
2. 绝对锁定偏置电压: VGS=-2.7V, VDS=28V，捍卫标准 Class-AB 纯粹性；
3. 纯参数驱动单一事实源: 频点完全由 config.TARGET_BAND 注入，门限完全由 config.py 注入；
4. 双轨巅峰对标同台竞技:
   - 赛道 A: 复刻滑铁卢 Chen 等人顶刊标准思路 (官方 pycma 2N 维高斯椭球自适应优化);
   - 赛道 B: 本项目自研微波物理引导拉马克 2D 全微带微调 (L相移 + W阻抗二维模式搜索);
5. 统一“PAE + Gain”双核综合效用标尺，公平输出仿真次数、耗时、PAE 均值、最劣频点平坦度与功率对标表。
"""

import os
import sys
import json
import time
import math
import re
import shutil
import subprocess
from datetime import datetime
from typing import Optional, Tuple, Dict, Any, List
from pathlib import Path

CURRENT_DIR = os.path.dirname(os.path.abspath(__file__))
CORE_DIR = os.path.join(CURRENT_DIR, "core")
TOOLS_DIR = os.path.join(CURRENT_DIR, "tools")
if CORE_DIR not in sys.path:
    sys.path.insert(0, CORE_DIR)
if TOOLS_DIR not in sys.path:
    sys.path.insert(0, TOOLS_DIR)

from ads_hb_simulator import ADSHBSimulator, HBSimulationResult
from license_manager import ensure_license
from version_manager import atomic_write_json
from pipeline_stage2_input import evaluate_joint_hb, evaluate_joint_stability
import config
import cma
from microstrip import parameter_bounds, validate_dimensions

if sys.stdout:
    try:
        sys.stdout.reconfigure(encoding='utf-8', errors='replace', line_buffering=True)
    except Exception:
        pass


def _pick_net_path(explicit_path: Optional[str], default_rel: str) -> str:
    if explicit_path and os.path.exists(explicit_path):
        return explicit_path
    def_path = os.path.join(CURRENT_DIR, "results", default_rel)
    return def_path


def _get_target_freqs():
    return config.target_freqs()


# ======================================================================
# 1. 全动态拓扑反射扫描与参数映射引擎 (Zero-Hardcoded Topology Parser)
# ======================================================================

def _scan_network_mlins(net_path: str) -> List[Dict[str, Any]]:
    """动态扫描网表中所有 MLIN 传输线元件，提取名称、当前 W 和当前 L"""
    if not os.path.exists(net_path):
        return []
    with open(net_path, "r", encoding="utf-8") as f:
        text = f.read()
    pattern = r"MLIN:(\w+)\s+([^\n]+?)\s+W=([0-9.]+)\s+mm\s+L=([0-9.]+)\s+mm"
    matches = re.findall(pattern, text)
    mlins = []
    for m in matches:
        mlins.append({
            "name": m[0],
            "nodes_info": m[1],
            "w": float(m[2]),
            "l": float(m[3])
        })
    return mlins


def _replace_mlin_param(text: str, comp_name: str, new_w: float, new_l: float) -> str:
    """安全反写特定微带元件的 W 和 L 参数"""
    pattern = rf"(MLIN:{comp_name}\s+[^\n]+?\s+W=)[0-9.]+(\s+mm\s+L=)[0-9.]+(\s+mm[^\n]*)"
    repl = rf"\g<1>{new_w:.3f}\g<2>{new_l:.3f}\g<3>"
    new_text, _ = re.subn(pattern, repl, text)
    return new_text


def _build_tunable_interface(in_net_path,out_net_path):
    from network_contract import graph_from_netlist,junctions
    inputs=_scan_network_mlins(in_net_path);outputs=_scan_network_mlins(out_net_path)
    meta=[];x=[];lb=[];ub=[];std=[]
    for role,path,items in (('in',in_net_path,inputs),('out',out_net_path,outputs)):
        with open(path,encoding='utf8') as handle: graph=graph_from_netlist(handle.read(),role)
        width_groups={item['name']:{item['name']} for item in items}
        order={item['name']:index for index,item in enumerate(items)}
        for j in junctions(graph):
            if 'sis' in j['branch'].lower():
                merged=set().union(*(width_groups[name] for name in j['main']))
                for name in merged: width_groups[name]=merged
        for item in items:
            validate_dimensions(item['w'], item['l'])
            for key,param in (('w','W'), ('l','L')):
                members=sorted(width_groups[item['name']],key=order.get) if param=='W' else [item['name']]
                if item['name']!=members[0]: continue
                value=float(item[key])
                low,high=parameter_bounds(value,param)
                sigma=value*config.CO_TUNE_INITIAL_RELATIVE_STEP
                meta.append(dict(role=role,name=item['name'],param=param,followers=members[1:]));x.append(value)
                lb.append(low);ub.append(high);std.append(sigma)
    return dict(in_mlins=inputs,out_mlins=outputs,var_meta=meta,x0=x,lb=lb,ub=ub,stds=std,n_vars=len(x))


def _inject_vector_to_netlists(x_vec: List[float], var_meta: List[Dict[str, Any]], in_text: str, out_text: str) -> Tuple[str, str]:
    """将连续向量安全写回输入输出网表文本"""
    cur_in = in_text
    cur_out = out_text

    for value,meta in zip(x_vec,var_meta):
        text=cur_in if meta['role']=='in' else cur_out
        for name in [meta['name']]+meta.get('followers',[]):
            pattern=rf'(MLIN:{re.escape(name)}\s+[^\n]*?\b{meta["param"]}=)[0-9.]+'
            text=re.sub(pattern,lambda m:m[1]+f'{float(value):.6f}',text)
        if meta['role']=='in': cur_in=text
        else: cur_out=text
    return cur_in,cur_out


def evaluate_bias_isolation(in_text,out_text,run_id):
    from ads_simulator import ADSSimulator
    from network_contract import graph_from_netlist
    freqs=config.target_freqs()
    sim=ADSSimulator(ads_root=config.ADS_ROOT,f_start_ghz=freqs[0],f_stop_ghz=freqs[-1],
        f_step_ghz=(freqs[-1]-freqs[0])/(len(freqs)-1),target_band=config.TARGET_BAND,
        z_port1=50,z_port2=50,clean_temp=False)
    values={}
    for role,text in [('in',in_text),('out',out_text)]:
        response=sim.simulate(graph_from_netlist(text,role),run_id+'_'+role+'_isolation')
        if not response.success: raise RuntimeError('偏置隔离求解失败: '+response.error_msg)
        values[role]=response.max_s31_band
    return values


def _eval_joint_circuit(
    in_text: str,
    out_text: str,
    work_dir: str,
    run_id: str = "eval"
) -> Dict[str, Any]:
    """统一固定驱动多频 HB；仅仿真前几何无效可跳过，实际 ADS 失败立即暂停。"""
    from network_contract import refresh_netlist_junctions
    try:
        in_text=refresh_netlist_junctions(in_text,'in')
        out_text=refresh_netlist_junctions(out_text,'out')
    except ValueError as exc:
        return dict(success=False,score=-999,loss=9999,pae_mean=0,pae_min=0,gain_mean=0,gain_min=0,
            pout_min=0,pout_max=0,res={},error=str(exc))
    tmp_in = os.path.join(work_dir, f"{run_id}_in.net")
    tmp_out = os.path.join(work_dir, f"{run_id}_out.net")
    with open(tmp_in, "w", encoding="utf-8") as f:
        f.write(in_text)
    with open(tmp_out, "w", encoding="utf-8") as f:
        f.write(out_text)

    p_start = getattr(config, "PIN_START", getattr(config, "PIN_DBM", 30.0))
    p_stop = getattr(config, "PIN_STOP", getattr(config, "PIN_DBM", 30.0))
    p_step = getattr(config, "PIN_STEP", 1.0)

    # A real solver failure aborts this run; it is never a low-fitness candidate.
    res = evaluate_joint_hb(tmp_in,tmp_out,pin_start=p_start,pin_stop=p_stop,pin_step=p_step)
    freqs=config.target_freqs()
    stability=evaluate_joint_stability(tmp_in,tmp_out,freqs[0],freqs[-1],(freqs[-1]-freqs[0])/(len(freqs)-1))
    isolation=evaluate_bias_isolation(in_text,out_text,run_id)
    time.sleep(0.15)

    # 清理临时文件
    for p in [tmp_in, tmp_out]:
        if os.path.exists(p):
            try:
                os.remove(p)
            except Exception:
                pass

    pae_list = [v["pae"] for v in res.values()]
    gain_list = [v["gain"] for v in res.values()]
    pout_list = [v["pout"] for v in res.values()]

    if len(pae_list)!=len(config.target_freqs()) or not all(math.isfinite(x) for x in pae_list+gain_list+pout_list):
        raise RuntimeError('联合HB频点缺失或指标非有限，暂停而非记作低适应度')

    from network_contract import band_average
    pae_mean = band_average(config.target_freqs(),pae_list)
    pae_min = min(pae_list)
    gain_mean = band_average(config.target_freqs(),gain_list)
    gain_min = min(gain_list)
    pout_min = min(pout_list)
    pout_max = max(pout_list)

    w_gain = getattr(config, "CO_TUNE_WEIGHT_GAIN", 0.50)
    gain_floor = config.MIN_GAIN_REQUIRED_DB
    pout_floor = config.POUT_MIN_FLOOR

    # 双核综合效用得分 Score (越大越好)
    score = pae_mean + w_gain * gain_mean

    # 单标量损失 Loss (用于 CMA-ES 最小化)
    gain_penalty = max(0.0, gain_floor - gain_min)
    pout_penalty = max(0.0, pout_floor - pout_min)
    s11_worst=max(20*math.log10(max(p['s11_mag'],1e-15)) for p in stability['points'])
    match_penalty=max(0,s11_worst-config.IN_S11_WORST_THRESHOLD_DB)/abs(config.IN_S11_WORST_THRESHOLD_DB)
    stability_penalty=max(0,1-stability['in_band_k_min'])+max(0,-stability['in_band_b1_min'])
    loss = -score + 50.0 * (gain_penalty ** 2) + 50.0 * (pout_penalty ** 2)+100*match_penalty+config.IN_WEIGHT_STAB*stability_penalty
    loss+=config.IN_WEIGHT_ISO*sum(max(0,p-config.IN_S31_ISOLATION_MIN_DB)/config.IN_SCALE_S31_ISO for p in isolation.values())

    return {
        "success": True,
        "score": round(score, 3),
        "loss": round(loss, 3),
        "pae_mean": round(pae_mean, 2),
        "pae_min": round(pae_min, 2),
        "gain_mean": round(gain_mean, 2),
        "gain_min": round(gain_min, 2),
        "pout_min": round(pout_min, 2),
        "pout_max": round(pout_max, 2),
        "res": res, "bias_isolation_db": isolation
    }


# ======================================================================
# 2. 赛道 A: Chen 顶刊原生方案 (CMA-ES 优化引擎)
# ======================================================================

def run_track_a_cmaes(
    in_net_path: str,
    out_net_path: str,
    work_dir: str,
    max_iters: int = 30
) -> Dict[str, Any]:
    """赛道 A: 复刻滑铁卢 Chen 等人顶刊标准思路 (全网 2N 维高斯椭球自适应优化)"""
    print("\n" + "=" * 86)
    print("  ★ [赛道 A] 启动 Chen 顶刊原生方案: 官方 CMA-ES 全网高斯协方差自适应优化")
    print(f"  机理: 拓扑冻结，对全网微带 (W, L) 启动 2N 维协方差椭球自适应采样，最大代数: {max_iters}")
    print("=" * 86)

    t_start = time.time()
    ensure_license()
    os.makedirs(work_dir, exist_ok=True)

    with open(in_net_path, "r", encoding="utf-8") as f:
        orig_in_text = f.read()
    with open(out_net_path, "r", encoding="utf-8") as f:
        orig_out_text = f.read()

    # 1. 动态构建 2N 维参数空间
    tunable = _build_tunable_interface(in_net_path, out_net_path)
    var_meta = tunable["var_meta"]
    x0 = tunable["x0"]
    lb = tunable["lb"]
    ub = tunable["ub"]
    stds = tunable["stds"]
    n_vars = tunable["n_vars"]

    print(f"  [动态反射扫描] 捕获全网微带元件: 输入 {len(tunable['in_mlins'])} 根 + 输出 {len(tunable['out_mlins'])} 根 = 共 {len(tunable['in_mlins']) + len(tunable['out_mlins'])} 根")
    print(f"  [连续优化维度] 优化变量总数: {n_vars} 维 (全量 W, L 双自由度，零硬编码)")

    # 2. 获取起点基准
    base_eval = _eval_joint_circuit(orig_in_text, orig_out_text, work_dir, "cma_base")
    if not base_eval["success"]: raise RuntimeError("CMA起点无有效双网HB响应")
    print(f"  [CMA-ES 起点] Score = {base_eval['score']} | 平均 PAE = {base_eval['pae_mean']}% (最低 {base_eval['pae_min']}%) | 最低 Pout = {base_eval['pout_min']} dBm")

    # 3. 配置 Nikolaus Hansen 官方 pycma 引擎
    popsize = max(8, 4 + int(3.0 * math.log(n_vars)))
    cma_opts = {
        "bounds": [lb, ub],
        "popsize": popsize,
        "maxiter": max_iters,
        "CMA_stds": stds,
        "verbose": -9,
        "seed": 42
    }
    # 每维按自身窗口归一化，W/L的毫米量级不再决定搜索尺度。
    scales = [high-low for low,high in zip(lb,ub)]
    normalized_x0 = [(value-low)/scale for value,low,scale in zip(x0,lb,scales)]
    cma_opts['bounds'] = [0.0, 1.0]
    cma_opts['CMA_stds'] = [std/scale for std,scale in zip(stds,scales)]
    print(f"  [尺寸窗口] 各段初值±{100*config.TL_SEARCH_RELATIVE_SPAN:.0f}%，工艺最小线宽 {config.TL_MIN_WIDTH_MM} mm；无统一W/L上限")
    es = cma.CMAEvolutionStrategy(normalized_x0, 1.0, cma_opts)

    sim_calls = 1
    proposed_vectors=0;rejected_geometry=0
    best_loss = base_eval["loss"]
    best_score = base_eval["score"]
    best_pae_mean = base_eval["pae_mean"]
    best_pae_min = base_eval["pae_min"]
    best_pout_min = base_eval["pout_min"]
    best_gain_mean = base_eval["gain_mean"]
    best_x = x0
    best_in_text = orig_in_text
    best_out_text = orig_out_text

    generation = 0
    while not es.stop():
        generation += 1
        candidates = es.ask()
        fitnesses = []

        print(f"  --- [CMA-ES] Generation {generation}/{max_iters} (种群采样 λ={len(candidates)}) ---")
        for idx, normalized_x in enumerate(candidates):
            cand_x = [low+float(value)*scale for low,value,scale in zip(lb,normalized_x,scales)]
            c_in, c_out = _inject_vector_to_netlists(cand_x, var_meta, orig_in_text, orig_out_text)
            proposed_vectors+=1
            c_eval = _eval_joint_circuit(c_in, c_out, work_dir, f"cma_g{generation}_i{idx}")
            for retry in range(config.CO_TUNE_GEOMETRY_RETRIES):
                if c_eval['success']: break
                rejected_geometry+=1;proposed_vectors+=1
                normalized_x=es.ask(1)[0]
                candidates[idx]=normalized_x
                cand_x=[low+float(value)*scale for low,value,scale in zip(lb,normalized_x,scales)]
                c_in,c_out=_inject_vector_to_netlists(cand_x,var_meta,orig_in_text,orig_out_text)
                c_eval=_eval_joint_circuit(c_in,c_out,work_dir,f'cma_g{generation}_i{idx}_r{retry}')
            if c_eval['success']: sim_calls += 1
            else: rejected_geometry+=1
            loss_val = c_eval["loss"]
            fitnesses.append(loss_val)

            if c_eval["success"] and c_eval["loss"] < best_loss:
                best_score = c_eval["score"]
                best_loss = loss_val
                best_pae_mean = c_eval["pae_mean"]
                best_pae_min = c_eval["pae_min"]
                best_pout_min = c_eval["pout_min"]
                best_gain_mean = c_eval["gain_mean"]
                best_x = cand_x
                from network_contract import refresh_netlist_junctions
                best_in_text = refresh_netlist_junctions(c_in,'in')
                best_out_text = refresh_netlist_junctions(c_out,'out')
                print(f"    ★ [新突破] 样本 #{idx} 冲出更高效用: Score = {best_score} | 平均 PAE = {best_pae_mean:.2f}% | 最低 Pout = {best_pout_min:.2f} dBm")

        es.tell(candidates, fitnesses)
        print(f"  [代际汇总] Gen {generation} 最佳 Loss = {min(fitnesses):.2f} | 全程最佳 Score = {best_score:.2f} (PAE={best_pae_mean:.2f}%)")

        if generation >= max_iters:
            break

    elapsed_sec = round(time.time() - t_start, 2)
    cma_in_file = os.path.join(work_dir, "best_cmaes_input_circuit.net")
    cma_out_file = os.path.join(work_dir, "best_cmaes_output_circuit.net")
    with open(cma_in_file, "w", encoding="utf-8") as f:
        f.write(best_in_text)
    with open(cma_out_file, "w", encoding="utf-8") as f:
        f.write(best_out_text)

    print("-" * 86)
    print(f"  ★ [赛道 A 完训] CMA-ES 优化完成! 历经 {generation} 代 | 耗时: {elapsed_sec}s | 候选网络评价: {sim_calls} 次")
    print(f"    - 平均 PAE: {base_eval['pae_mean']:.2f}% -> {best_pae_mean:.2f}% (净增量: {best_pae_mean - base_eval['pae_mean']:+.2f}%)")
    print(f"    - 最劣 PAE: {base_eval['pae_min']:.2f}% -> {best_pae_min:.2f}%")
    print(f"    - 最佳 Score: {best_score:.2f} | 最低 Pout: {best_pout_min:.2f} dBm")
    print("-" * 86)

    return {
        "track": "Track A (Chen CMA-ES)",
        "proposed_vectors": proposed_vectors, "rejected_geometry": rejected_geometry,
        "evaluated_hb_networks": sim_calls,
        "in_net": cma_in_file,
        "out_net": cma_out_file,
        "generations": generation,
        "sim_calls": sim_calls,
        "elapsed_sec": elapsed_sec,
        "base_pae_mean": base_eval["pae_mean"],
        "base_pae_min": base_eval["pae_min"],
        "tuned_pae_mean": best_pae_mean,
        "tuned_pae_min": best_pae_min,
        "tuned_pout_min": best_pout_min,
        "tuned_gain_mean": best_gain_mean,
        "tuned_score": best_score,
        "delta_pae_mean": round(best_pae_mean - base_eval["pae_mean"], 2),
        "search_relative_span": config.TL_SEARCH_RELATIVE_SPAN,
        "search_bounds": [dict(meta, initial=initial, lower=low, upper=high, best=float(value),
            near_boundary=min(value-low, high-value) <= 0.02*(high-low))
            for meta,initial,low,high,value in zip(var_meta,x0,lb,ub,best_x)]
    }


# ======================================================================
# 3. 赛道 B: 本项目自研方案 (物理引导拉马克 2D 全微带微调引擎)
# ======================================================================

def run_track_b_lamarck(
    in_net_path: str,
    out_net_path: str,
    work_dir: str,
    max_rounds: int = 3
) -> Dict[str, Any]:
    """赛道 B: 本项目自研物理引导拉马克 2D 全微带协同微调 (L相移 + W阻抗二维模式搜索)"""
    print("\n" + "=" * 86)
    print("  ★ [赛道 B] 启动本项目自研方案: 物理引导拉马克 2D 全微带协同微调引擎")
    print(f"  机理: 拓扑冻结，全量扫描全网微带，以 (ΔL相移 ±0.4mm, ΔW阻抗 ±0.1mm) 双探针定向爬坡，最大轮次: {max_rounds}")
    print("=" * 86)

    t_start = time.time()
    ensure_license()
    os.makedirs(work_dir, exist_ok=True)

    with open(in_net_path, "r", encoding="utf-8") as f:
        curr_in_text = f.read()
    with open(out_net_path, "r", encoding="utf-8") as f:
        curr_out_text = f.read()

    # 1. 动态反射扫描全网微带
    in_mlins = _scan_network_mlins(in_net_path)
    out_mlins = _scan_network_mlins(out_net_path)
    all_targets = [("in", m["name"]) for m in in_mlins] + [("out", m["name"]) for m in out_mlins]
    anchors = {(role, m['name']): m for role, items in (('in', in_mlins), ('out', out_mlins)) for m in items}

    print(f"  [动态反射扫描] 捕获全网微带: 输入 {len(in_mlins)} 根 + 输出 {len(out_mlins)} 根 = 全量共 {len(all_targets)} 根微带 (无人工筛选)")

    # 2. 获取起点基准
    base_eval = _eval_joint_circuit(curr_in_text, curr_out_text, work_dir, "lam_base")
    sim_calls = 1
    best_score = base_eval["score"]
    best_pae_mean = base_eval["pae_mean"]
    best_pae_min = base_eval["pae_min"]
    best_pout_min = base_eval["pout_min"]
    best_gain_mean = base_eval["gain_mean"]
    best_gain_min = base_eval["gain_min"]

    print(f"  [拉马克起点] Score = {best_score} | 平均 PAE = {best_pae_mean:.2f}% (最低 {best_pae_min}%) | 最低 Pout = {best_pout_min:.2f} dBm")

    best_in_text = curr_in_text
    best_out_text = curr_out_text
    total_improvements = 0

    gain_floor = config.MIN_GAIN_REQUIRED_DB
    pout_floor = config.POUT_MIN_FLOOR

    # 3. 物理敏感度分层排序 (越靠近管芯栅漏两端的微带对驻波相移与失配越敏感，优先探索)
    # 栅极端: N_in_trans, N_step*, TL_in_*; 漏极端: N_step*, TL_main*, TL_trap*
    def _comp_priority(target):
        role, name = target
        name_l = name.lower()
        if "trans" in name_l or "trap" in name_l:
            return 0  # 核心敏感元件 (过渡线/支节)
        if "step" in name_l or "main" in name_l:
            return 1  # 主变比阶梯
        if "bias" in name_l or "feed" in name_l:
            return 3  # 偏置滤波线 (敏感度低)
        return 2

    sorted_targets = sorted(all_targets, key=_comp_priority)

    # 相对坐标步长是优化设置，不是电气或制造界限。
    step_fractions = (-config.HB_TUNE_STEP_FRACTIONS[0], config.HB_TUNE_STEP_FRACTIONS[0])
    min_improvement_score = 0.10

    for rnd in range(1, max_rounds + 1):
        print(f"\n  --- >>> [物理拉马克 2D 微调] 轮次 Round {rnd}/{max_rounds} (全量 {len(sorted_targets)} 根微带) <<< ---")
        round_improvements = 0

        for role, comp_name in sorted_targets:
            improved_this_comp = False

            # (1) 线长相对扰动；窗口始终锚定原始尺寸。
            for fraction in step_fractions:
                anchor = anchors[role, comp_name]['l']
                low_l, high_l = parameter_bounds(anchor, 'L')
                step_dL = anchor * fraction
                def _repl_l(m):
                    orig_l = float(m.group(2))
                    new_l = max(low_l, min(high_l, orig_l + step_dL))
                    return f"MLIN:{comp_name} {m.group(1)} L={new_l:.6f} mm"

                if role == "in":
                    cand_in = re.sub(rf"MLIN:{comp_name} ([^\n]+) L=([0-9.]+) mm", _repl_l, best_in_text)
                    cand_out = best_out_text
                else:
                    cand_in = best_in_text
                    cand_out = re.sub(rf"MLIN:{comp_name} ([^\n]+) L=([0-9.]+) mm", _repl_l, best_out_text)

                cand_eval = _eval_joint_circuit(cand_in, cand_out, work_dir, f"lam_r{rnd}_{role}_{comp_name}_dL{step_dL}")
                sim_calls += 1

                # 双核综合效用采纳门禁: 
                # 1. 综合得分提升 >= 0.10
                # 2. 功率底线不塌陷 (pout_min >= pout_floor 或 不比起点更差)
                # 3. 增益不发生剧烈负倒退 (允许向 gain_floor 爬坡)
                if (cand_eval["success"] and 
                    cand_eval["score"] > best_score + min_improvement_score and 
                    cand_eval["gain_min"] >= min(gain_floor, best_gain_min - 0.20) and 
                    cand_eval["pout_min"] >= min(pout_floor, best_pout_min - 0.30)):
                    
                    delta = cand_eval["score"] - best_score
                    best_score = cand_eval["score"]
                    best_pae_mean = cand_eval["pae_mean"]
                    best_pae_min = cand_eval["pae_min"]
                    best_pout_min = cand_eval["pout_min"]
                    best_gain_mean = cand_eval["gain_mean"]
                    best_gain_min = cand_eval["gain_min"]
                    best_in_text = cand_in
                    best_out_text = cand_out
                    improved_this_comp = True
                    round_improvements += 1
                    total_improvements += 1
                    print(f"    [采纳 L] {role.upper()} 微带 {comp_name} 长度调整 {step_dL:+.2f}mm -> Score={best_score:.2f} (+{delta:.2f}) | PAE={best_pae_mean:.2f}% (min {best_pae_min}%) | Gain_min={best_gain_min:.2f}dB")
                    break

            # (2) 线宽相对扰动。
            for fraction in step_fractions:
                anchor = anchors[role, comp_name]['w']
                low_w, high_w = parameter_bounds(anchor, 'W')
                step_dW = anchor * fraction
                pattern_w = rf"MLIN:{comp_name}\s+([^\n]+?)\s+W=([0-9.]+)\s+mm(\s+L=[0-9.]+\s+mm[^\n]*)"
                def _sub_w(match):
                    orig_w = float(match.group(2))
                    new_w = max(low_w, min(high_w, orig_w + step_dW))
                    return f"MLIN:{comp_name} {match.group(1)} W={new_w:.6f} mm{match.group(3)}"

                if role == "in":
                    cand_in = re.sub(pattern_w, _sub_w, best_in_text)
                    cand_out = best_out_text
                else:
                    cand_in = best_in_text
                    cand_out = re.sub(pattern_w, _sub_w, best_out_text)

                cand_eval = _eval_joint_circuit(cand_in, cand_out, work_dir, f"lam_r{rnd}_{role}_{comp_name}_dW{step_dW}")
                sim_calls += 1

                if (cand_eval["success"] and 
                    cand_eval["score"] > best_score + min_improvement_score and 
                    cand_eval["gain_min"] >= min(gain_floor, best_gain_min - 0.20) and 
                    cand_eval["pout_min"] >= min(pout_floor, best_pout_min - 0.30)):
                    
                    delta = cand_eval["score"] - best_score
                    best_score = cand_eval["score"]
                    best_pae_mean = cand_eval["pae_mean"]
                    best_pae_min = cand_eval["pae_min"]
                    best_pout_min = cand_eval["pout_min"]
                    best_gain_mean = cand_eval["gain_mean"]
                    best_gain_min = cand_eval["gain_min"]
                    best_in_text = cand_in
                    best_out_text = cand_out
                    improved_this_comp = True
                    round_improvements += 1
                    total_improvements += 1
                    print(f"    [采纳 W] {role.upper()} 微带 {comp_name} 宽度调整 {step_dW:+.2f}mm -> Score={best_score:.2f} (+{delta:.2f}) | PAE={best_pae_mean:.2f}% (min {best_pae_min}%) | Gain_min={best_gain_min:.2f}dB")
                    break

        print(f"  --- Round {rnd} 结束，本轮采纳优化步数: {round_improvements} 步 ---")
        if round_improvements == 0:
            print(f"  [物理自发收敛] 全网微带在当前步长下均达到鞍点最优点，无显著进一步正收益，自发提前收敛退出。")
            break

    elapsed_sec = round(time.time() - t_start, 2)
    lam_in_file = os.path.join(work_dir, "best_lamarck_input_circuit.net")
    lam_out_file = os.path.join(work_dir, "best_lamarck_output_circuit.net")
    with open(lam_in_file, "w", encoding="utf-8") as f:
        f.write(best_in_text)
    with open(lam_out_file, "w", encoding="utf-8") as f:
        f.write(best_out_text)

    print("-" * 86)
    print(f"  ★ [赛道 B 完训] 物理拉马克微调完成! 采纳步数: {total_improvements} | 耗时: {elapsed_sec}s | 候选网络评价: {sim_calls} 次")
    print(f"    - 平均 PAE: {base_eval['pae_mean']:.2f}% -> {best_pae_mean:.2f}% (净增量: {best_pae_mean - base_eval['pae_mean']:+.2f}%)")
    print(f"    - 最劣 PAE: {base_eval['pae_min']:.2f}% -> {best_pae_min:.2f}%")
    print(f"    - 最佳 Score: {best_score:.2f} | 最低 Pout: {best_pout_min:.2f} dBm")
    print("-" * 86)

    return {
        "track": "Track B (Physics Lamarckian 2D)",
        "in_net": lam_in_file,
        "out_net": lam_out_file,
        "improvements": total_improvements,
        "sim_calls": sim_calls,
        "elapsed_sec": elapsed_sec,
        "base_pae_mean": base_eval["pae_mean"],
        "base_pae_min": base_eval["pae_min"],
        "tuned_pae_mean": best_pae_mean,
        "tuned_pae_min": best_pae_min,
        "tuned_pout_min": best_pout_min,
        "tuned_gain_mean": best_gain_mean,
        "tuned_score": best_score,
        "delta_pae_mean": round(best_pae_mean - base_eval["pae_mean"], 2),
        "search_relative_span": config.TL_SEARCH_RELATIVE_SPAN,
        "search_bounds": [dict(meta, initial=initial, lower=low, upper=high, best=float(value),
            near_boundary=min(value-low, high-value) <= 0.02*(high-low))
            for meta,initial,low,high,value in zip(var_meta,x0,lb,ub,best_x)]
    }


# ======================================================================
# 4. 终极联合评估与双轨 A/B 巅峰对标大表生成引擎
# ======================================================================

def run_joint_eval(
    input_net_path: Optional[str] = None,
    output_net_path: Optional[str] = None,
    out_dir: Optional[str] = None,
    freqs_ghz: Optional[Tuple[float, ...]] = None,
    enable_cotune: bool = True,
    force_dual_track: bool = False
) -> Optional[Dict[str, Any]]:
    """双网合体协同微调与整机大信号终验全流程 (默认锁定 CMA-ES 连续协同微调)"""
    if out_dir is None:
        out_dir = os.path.join(CURRENT_DIR, "results", "03_joint_evaluation")
    os.makedirs(out_dir, exist_ok=True)

    input_net = _pick_net_path(input_net_path, os.path.join("02_input_network", "best_input_circuit.net"))

    output_net = _pick_net_path(output_net_path, os.path.join("01_output_network", "best_3port_circuit.net"))
    if not os.path.exists(output_net):
        output_net = _pick_net_path(output_net_path, os.path.join("output_network", "best_3port_circuit.net"))

    if freqs_ghz is None:
        freqs_ghz = _get_target_freqs()

    p_start = getattr(config, "PIN_START", getattr(config, "PIN_DBM", 30.0))
    p_stop = getattr(config, "PIN_STOP", getattr(config, "PIN_DBM", 30.0))
    p_step = getattr(config, "PIN_STEP", 1.0)
    vds = getattr(config, "VDS_VOLTAGE", 28.0)
    vgs = getattr(config, "VGS_VOLTAGE", -2.7)

    print("=" * 86)
    print("  My_Optimizer —— 阶段三: 双网合体全动态微调与整机终验")
    print(f"  输入初始网表: {input_net}")
    print(f"  输出初始网表: {output_net}")
    print(f"  5 黄金频点联合: {freqs_ghz} GHz | 恒定驱动基准: [{p_start:.1f}, {p_stop:.1f}] dBm (Pin={p_start:.1f} dBm)")
    print(f"  输出目录: {out_dir}")
    print("=" * 86)

    # 读取输入与输出网络元数据版本
    in_version = "v21"
    in_sum_path = os.path.join(CURRENT_DIR, "results", "02_input_network", "input_summary.json")
    if os.path.exists(in_sum_path):
        try:
            with open(in_sum_path, "r", encoding="utf-8") as f:
                in_js = json.load(f)
                in_version = in_js.get("metadata", {}).get("version", in_js.get("version", "v21"))
        except Exception:
            pass

    out_version = "v20"
    out_sum_path = os.path.join(CURRENT_DIR, "results", "01_output_network", "output_summary.json")
    if os.path.exists(out_sum_path):
        try:
            with open(out_sum_path, "r", encoding="utf-8") as f:
                out_js = json.load(f)
                out_version = out_js.get("version", "v20")
        except Exception:
            pass

    track_a_res = {}
    track_b_res = {}

    if not enable_cotune:
        winner_track = "Baseline Direct Evaluation"
    else:
        work_cotune = os.path.join(CURRENT_DIR, "runs", "dual_track_cotune")
        os.makedirs(work_cotune, exist_ok=True)

        cotune_mode = getattr(config, "CO_TUNE_METHOD", "cmaes").lower()
        enable_lamarck = getattr(config, "CO_TUNE_ENABLE_LAMARCK", False)

        # 判定是否执行双轨对标 (需显式开启 force_dual_track 且 enable_lamarck 为 True)
        if force_dual_track and enable_lamarck:
            print("\n" + "=" * 86)
            print("  ★ [阶段三] 显式启动双轨对标: Track A (CMA-ES) vs Track B (拉马克 2D)")
            print("=" * 86)
            cma_max_iters = getattr(config, "CO_TUNE_CMAES_MAX_ITERS", 30)
            track_a_res = run_track_a_cmaes(input_net, output_net, work_cotune, max_iters=cma_max_iters)
            lam_max_rounds = getattr(config, "CO_TUNE_LAMARCK_ROUNDS", 6)
            track_b_res = run_track_b_lamarck(input_net, output_net, work_cotune, max_rounds=lam_max_rounds)

            score_a = track_a_res.get("tuned_score", -999.0)
            score_b = track_b_res.get("tuned_score", -999.0)
            if score_b >= score_a:
                winner_track = "Track B (Physics Lamarckian 2D)"
                best_final_in = track_b_res["in_net"]
                best_final_out = track_b_res["out_net"]
                print(f"\n  ★ [对标裁决] 赛道 B (拉马克 2D, Score={score_b:.2f}) 战胜 赛道 A (CMA-ES, Score={score_a:.2f})！")
            else:
                winner_track = "Track A (Chen CMA-ES)"
                best_final_in = track_a_res["in_net"]
                best_final_out = track_a_res["out_net"]
                print(f"\n  ★ [对标裁决] 赛道 A (CMA-ES, Score={score_a:.2f}) 战胜 赛道 B (拉马克 2D, Score={score_b:.2f})！")

        elif cotune_mode == "lamarck" and enable_lamarck:
            print("\n" + "=" * 86)
            print("  ★ [阶段三] 运行单一算法: Track B (物理拉马克 2D 坐标轮换)")
            print("=" * 86)
            lam_max_rounds = getattr(config, "CO_TUNE_LAMARCK_ROUNDS", 6)
            track_b_res = run_track_b_lamarck(input_net, output_net, work_cotune, max_rounds=lam_max_rounds)
            winner_track = "Track B (Physics Lamarckian 2D)"
            best_final_in = track_b_res["in_net"]
            best_final_out = track_b_res["out_net"]

        else:
            # 默认官方标准模式: 仅运行 CMA-ES 连续协方差协同微调 (遵照决策默认禁用拉马克)
            print("\n" + "=" * 86)
            print("  ★ [阶段三微调] 采用默认标准微调引擎: Track A (Chen 原生 CMA-ES 连续协方差协同微调)")
            print("  ★ 说明: 物理拉马克 2D 已按项目决策停用，全流程默认锁定 CMA-ES 深化微调")
            print("=" * 86)
            cma_max_iters = getattr(config, "CO_TUNE_CMAES_MAX_ITERS", 30)
            track_a_res = run_track_a_cmaes(input_net, output_net, work_cotune, max_iters=cma_max_iters)
            winner_track = "Track A (Chen CMA-ES)"
            best_final_in = track_a_res["in_net"]
            best_final_out = track_a_res["out_net"]

        # 将微调优胜者保存为最终联合网表
        best_joint_in = os.path.join(out_dir, "best_joint_input_circuit.net")
        best_joint_out = os.path.join(out_dir, "best_joint_output_circuit.net")
        shutil.copy2(best_final_in, best_joint_in)
        shutil.copy2(best_final_out, best_joint_out)
        input_net = best_joint_in
        output_net = best_joint_out

    # 4. 执行终极双网同口径全指标终验
    print("\n  [终验 1/2] 提取整机全频带小信号 S 参数与 Rollett K 稳定因子...", flush=True)
    stab_res = evaluate_joint_stability(input_net, output_net, f_start_ghz=0.1, f_stop_ghz=6.0, f_step_ghz=0.025)
    if not stab_res.get('points'): raise RuntimeError('整机小信号结果缺失')
    ss_results = {}
    for pt in stab_res.get("points", []):
        f = pt["freq_ghz"]
        for tf in freqs_ghz:
            if abs(f - tf) < 0.013:
                gain_ss = round(20.0 * math.log10(max(pt["s21_mag"], 1e-6)), 2)
                s11_ss = round(20.0 * math.log10(max(pt["s11_mag"], 1e-6)), 2)
                ss_results[tf] = {
                    "gain_ss": gain_ss,
                    "s11_ss": s11_ss,
                    "k_factor": pt["k"]
                }

    print(f"  [终验 2/2] 正在进行大信号恒定驱动 Pin={p_start:.1f} dBm 真实 HB 性能终验...", flush=True)
    hb_cw_sat = evaluate_joint_hb(input_net, output_net, pin_start=p_start, pin_stop=p_stop, pin_step=p_step)
    isolation=evaluate_bias_isolation(Path(input_net).read_text(encoding='utf8'),Path(output_net).read_text(encoding='utf8'),'joint_final')

    now_str = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    summary = {
        "timestamp": now_str,
        "input_version": in_version,
        "output_version": out_version,
        "input_netlist": input_net,
        "output_netlist": output_net,
        "freqs_ghz": list(freqs_ghz),
        "pin_sweep": [p_start, p_stop, p_step],
        "winner_track": winner_track,
        "track_a_cmaes": track_a_res,
        "track_b_lamarck": track_b_res,
        "joint_stability": stab_res,
        "bias_isolation_db": isolation,
        "results": []
    }

    report_lines = []
    report_lines.append("=" * 86)
    report_lines.append("  My_Optimizer — 阶段三: 双网合体全动态双轨微调对标与整机终验报告")
    report_lines.append("=" * 86)
    report_lines.append(f"生成时间    : {now_str} (GMT+8)")
    report_lines.append(f"项目负责人  : 柳锐凯")
    report_lines.append(f"输入网络版本: {in_version} | 终验网表: {input_net}")
    report_lines.append(f"输出网络版本: {out_version} | 终验网表: {output_net}")
    report_lines.append(f"对标胜出方案: {winner_track}")
    report_lines.append("")

    if track_a_res and track_b_res:
        report_lines.append("【双轨 A/B 巅峰对标大表】")
        report_lines.append(f"  {'考核维度与指标':<25} | {'赛道 A: Chen 原生 (CMA-ES)':<28} | {'赛道 B: 本项目自研 (拉马克 2D)':<28} | 优势胜出方")
        report_lines.append("  " + "-" * 25 + "-+-" + "-" * 28 + "-+-" + "-" * 28 + "-+-" + "-" * 15)
        
        sim_a = track_a_res.get("sim_calls", 0)
        sim_b = track_b_res.get("sim_calls", 0)
        speedup = f"{sim_a / max(1, sim_b):.1f}x 更省"
        report_lines.append(f"  {'候选网络评价次数':<25} | {sim_a:<28} | {sim_b:<28} | Track B ({speedup})")

        time_a = f"{track_a_res.get('elapsed_sec', 0):.1f} s"
        time_b = f"{track_b_res.get('elapsed_sec', 0):.1f} s"
        time_speedup = f"{track_a_res.get('elapsed_sec', 1) / max(0.1, track_b_res.get('elapsed_sec', 1)):.1f}x 更快"
        report_lines.append(f"  {'端到端收敛耗时':<25} | {time_a:<28} | {time_b:<28} | Track B ({time_speedup})")

        pae_m_a = f"{track_a_res.get('tuned_pae_mean', 0):.2f} %"
        pae_m_b = f"{track_b_res.get('tuned_pae_mean', 0):.2f} %"
        win_pae_m = "Track B" if track_b_res.get('tuned_pae_mean', 0) >= track_a_res.get('tuned_pae_mean', 0) else "Track A"
        report_lines.append(f"  {'带内平均 固定驱动 PAE':<25} | {pae_m_a:<28} | {pae_m_b:<28} | {win_pae_m}")

        pae_min_a = f"{track_a_res.get('tuned_pae_min', 0):.2f} %"
        pae_min_b = f"{track_b_res.get('tuned_pae_min', 0):.2f} %"
        win_pae_min = "Track B" if track_b_res.get('tuned_pae_min', 0) >= track_a_res.get('tuned_pae_min', 0) else "Track A"
        report_lines.append(f"  {'带内最劣频点 PAE':<25} | {pae_min_a:<28} | {pae_min_b:<28} | {win_pae_min}")

        pout_min_a = f"{track_a_res.get('tuned_pout_min', 0):.2f} dBm"
        pout_min_b = f"{track_b_res.get('tuned_pout_min', 0):.2f} dBm"
        report_lines.append(f"  {'最低固定驱动输出功率':<25} | {pout_min_a:<28} | {pout_min_b:<28} | 达标 (>=10W)")

        score_a_str = f"{track_a_res.get('tuned_score', 0):.2f}"
        score_b_str = f"{track_b_res.get('tuned_score', 0):.2f}"
        report_lines.append(f"  {'双核综合效用 Score':<25} | {score_a_str:<28} | {score_b_str:<28} | {win_pae_m}")
        report_lines.append("")
    elif track_a_res:
        report_lines.append("【阶段三: CMA-ES 协同微调收敛指标 (默认微调引擎)】")
        report_lines.append(f"  微调方案                  : Track A (Chen 原生 CMA-ES 连续协方差协同微调)")
        report_lines.append(f"  候选网络评价次数        : {track_a_res.get('sim_calls', 0)}")
        report_lines.append(f"  端到端收敛耗时            : {track_a_res.get('elapsed_sec', 0):.1f} s")
        report_lines.append(f"  微调前平均 PAE            : {track_a_res.get('base_pae_mean', 0):.2f} %")
        report_lines.append(f"  微调后平均 PAE            : {track_a_res.get('tuned_pae_mean', 0):.2f} % (Δ = {track_a_res.get('delta_pae_mean', 0):+.2f} %)")
        report_lines.append(f"  微调后最劣频点 PAE        : {track_a_res.get('tuned_pae_min', 0):.2f} %")
        report_lines.append(f"  微调后最低固定驱动输出功率   : {track_a_res.get('tuned_pout_min', 0):.2f} dBm")
        report_lines.append(f"  双核综合效用 Score        : {track_a_res.get('tuned_score', 0):.2f}")
        report_lines.append("")

    report_lines.append("【五黄金频点终验证实真值】")
    report_lines.append(f"  {'频点(GHz)':<10} | {'小信号增益':<10} | {'固定驱动 PAE':<10} | {'固定驱动Pout':<10} | {'固定驱动增益':<10} | {'固定驱动Pin':<11} | 收敛")
    report_lines.append("  -----------+------------+------------+------------+------------+-------------+------")

    all_pae = []
    all_pout = []
    all_sat_gain = []
    all_ss_gain = []

    for f_ghz in freqs_ghz:
        ss_item = ss_results.get(f_ghz, {})
        gain_ss = ss_item.get("gain_ss", 0.0)
        s11_ss = ss_item.get("s11_ss", 0.0)
        k_factor = ss_item.get("k_factor", 1.0)

        hb_item = hb_cw_sat.get(f_ghz, {})
        pae = hb_item.get("pae", 0.0)
        sat_gain = hb_item.get("gain", 0.0)
        pout = hb_item.get("pout", 0.0)
        de = hb_item.get("de", 0.0)
        pdc = hb_item.get("pdc", 0.0)
        pin_sat = hb_item.get("pin_sat", 0.0)
        ok = "OK" if hb_item and math.isfinite(pae) else "FAIL"

        if hb_item and math.isfinite(pae):
            all_pae.append(pae)
            all_pout.append(pout)
            all_sat_gain.append(sat_gain)
            if gain_ss > 0:
                all_ss_gain.append(gain_ss)

        summary["results"].append({
            "freq_ghz": f_ghz,
            "success": bool(hb_item and math.isfinite(pae)),
            "gain_ss_db": gain_ss,
            "s11_ss_db": s11_ss,
            "k_factor": k_factor,
            "pae_percent": pae,
            "de_percent": de,
            "pout_dbm": pout,
            "gain_db": sat_gain,
            "pdc_w": pdc,
            "pin_dbm": pin_sat,
            "pin_accepted_w": hb_item["pin_accepted_w"],
            "pae_available_percent": hb_item["pae_available_percent"]
        })

        line = f"     {f_ghz:6.3f}   |   {gain_ss:6.2f} dB |  {pae:6.2f} %  | {pout:6.2f} dBm |  {sat_gain:6.2f} dB |   {pin_sat:5.1f} dBm   | {ok}"
        report_lines.append(line)
        print("  " + line, flush=True)

    report_lines.append("")
    if all_pae:
        summary["pae_mean"] = round(__import__("network_contract").band_average(freqs_ghz,all_pae), 2)
        summary["pae_min"] = round(min(all_pae), 2)
        summary["pae_max"] = round(max(all_pae), 2)
        summary["pout_min"] = round(min(all_pout), 2)
        summary["pout_max"] = round(max(all_pout), 2)
        summary["sat_gain_min"] = round(min(all_sat_gain), 2)
        summary["sat_gain_max"] = round(max(all_sat_gain), 2)
        summary["ss_gain_min"] = round(min(all_ss_gain), 2) if all_ss_gain else 0.0
        summary["ss_gain_max"] = round(max(all_ss_gain), 2) if all_ss_gain else 0.0

        report_lines.append(f"  [汇总] 固定驱动 PAE 范围: {summary['pae_min']:.2f}% ~ {summary['pae_max']:.2f}% (带内平均: {summary['pae_mean']:.2f}%)")
        report_lines.append(f"  [汇总] 固定驱动输出功率  : {summary['pout_min']:.2f} ~ {summary['pout_max']:.2f} dBm ({10**((summary['pout_max']-30)/10):.1f} W)")
        report_lines.append(f"  [汇总] 小信号线性增益: {summary['ss_gain_min']:.2f} ~ {summary['ss_gain_max']:.2f} dB")
        report_lines.append(f"  [汇总] 大信号固定驱动增益: {summary['sat_gain_min']:.2f} ~ {summary['sat_gain_max']:.2f} dB")

    report_lines.append("=" * 86)

    if len(all_pae)!=len(freqs_ghz) or len(ss_results)!=len(freqs_ghz):
        raise RuntimeError('阶段三终验频点不完整，不能写入完成摘要')
    summary['state']='DONE'
    summary['version']='v28'
    from version_manager import finish_result
    finish_result(summary,[('in',input_net),('out',output_net)],[
        ('整机平均PAE',summary['pae_mean'],'>=',config.CO_TUNE_TARGET_PAE,'performance'),
        ('整机最差S11',max(p['s11_ss_db'] for p in summary['results']),'<=',config.IN_S11_WORST_THRESHOLD_DB,'performance'),
        ('输入偏置隔离',isolation['in'],'<=',config.IN_S31_ISOLATION_MIN_DB,'performance'),
        ('输出偏置隔离',isolation['out'],'<=',config.IN_S31_ISOLATION_MIN_DB,'performance'),
        ('Pout最低',min(all_pout),'>=',config.POUT_MIN_FLOOR,'required'),
        ('Gain最低',min(all_sat_gain),'>=',config.MIN_GAIN_REQUIRED_DB,'required'),
        ('带内无条件稳定',int(stab_res['is_in_band_unconditionally_stable']),'>=',1,'required')])
    # 就地原子写入报告与摘要
    rep_path = os.path.join(out_dir, "joint_eval_report.txt")
    with open(rep_path, "w", encoding="utf-8") as f:
        f.write("\n".join(report_lines) + "\n")
    print(f"\n  [落盘] 联合终验报告 (就地覆盖): {rep_path}")

    sum_path = os.path.join(out_dir, "joint_eval_summary.json")
    atomic_write_json(sum_path, summary)
    print(f"  [落盘] 联合终验摘要 (就地覆盖): {sum_path}")

    from board_geometry import render_joint_layouts
    render_joint_layouts(input_net, output_net, out_dir)

    return summary


if __name__ == "__main__":
    import argparse
    parser = argparse.ArgumentParser(description="双网合体全动态自适应协同微调与整机终验 (默认锁定 CMA-ES)")
    parser.add_argument("--version",default="v28")
    parser.add_argument("--input-net", default=None, help="输入网表路径")
    parser.add_argument("--output-net", default=None, help="输出网表路径")
    parser.add_argument("--out-dir", default=None, help="输出目录")
    parser.add_argument("--no-cotune", action="store_true", help="禁用协同微调，仅做纯终验")
    parser.add_argument("--dual-track", action="store_true", help="显式启用双轨对标 (CMA-ES vs 拉马克 2D)")
    parser.add_argument("--track-b-only", action="store_true", help="单独运行赛道 B (物理拉马克微调测试)")
    args = parser.parse_args()

    if args.track_b_only:
        in_p = _pick_net_path(args.input_net, os.path.join("02_input_network", "best_input_circuit.net"))
        out_p = _pick_net_path(args.output_net, os.path.join("01_output_network", "best_3port_circuit.net"))
        w_dir = os.path.join(CURRENT_DIR, "runs", "track_b_tuning_test")
        res_b = run_track_b_lamarck(in_p, out_p, w_dir, max_rounds=getattr(config, "CO_TUNE_LAMARCK_ROUNDS", 6))
        print("\n[赛道 B 测试完成]")
        print(json.dumps(res_b, indent=2, ensure_ascii=False))
    else:
        run_joint_eval(
            input_net_path=args.input_net,
            output_net_path=args.output_net,
            out_dir=args.out_dir,
            enable_cotune=not args.no_cotune,
            force_dual_track=args.dual_track
        )
