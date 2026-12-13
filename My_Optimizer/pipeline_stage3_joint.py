# -*- coding: utf-8 -*-
"""阶段三：动态独立W/L的CMA联合优化与固定驱动整机终验。
采用共同HB可行性分层、持续平均PAE评价和完整逐候选记录。
"""

import os
import hashlib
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
from network_contract import hb_metrics, hb_objective, hb_better

_JOINT_CACHE = {}
from microstrip import parameter_bounds, validate_dimensions

if sys.stdout:
    try:
        sys.stdout.reconfigure(encoding='utf-8', errors='replace', line_buffering=True)
    except Exception:
        pass


def _pick_net_path(explicit_path: Optional[str], default_rel: str) -> str:
    path = explicit_path or os.path.join(CURRENT_DIR, 'results', default_rel)
    if not Path(path).is_file():
        raise FileNotFoundError(f'阶段三缺少接力网表: {path}')
    return path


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
        line = next(line for line in text.splitlines() if line.lstrip().startswith('MLIN:'+m[0]+' '))
        mlins.append({
            "name": m[0],
            "nodes_info": m[1],
            "w": float(m[2]),
            "l": float(m[3]),
            "fixed_interface": bool(re.search(r'\binterface_role=(?:in|out)_(?:rf|bias|bypass)_interface\b', line))
        })
    return mlins


def _build_tunable_interface(in_net_path,out_net_path):
    """Every MLIN contributes its own W and L; junctions are derived separately."""
    inputs=_scan_network_mlins(in_net_path);outputs=_scan_network_mlins(out_net_path)
    meta=[];x=[];lb=[];ub=[];std=[]
    for role,items in (('in',inputs),('out',outputs)):
        for item in items:
            validate_dimensions(item['w'], item['l'], comp_id=item['name'])
            if item['fixed_interface']:
                if abs(item['w']-config.FIXED_INTERFACE_WIDTH_MM)>1e-6 or abs(item['l']-config.FIXED_INTERFACE_LENGTH_MM)>1e-6:
                    raise ValueError(f'固定接口尺寸不一致: {item["name"]}')
                continue
            for key,param in (('w','W'), ('l','L')):
                value=float(item[key])
                low,high=parameter_bounds(value, param, comp_id=item['name'])
                sigma=value*config.CO_TUNE_INITIAL_RELATIVE_STEP
                meta.append(dict(role=role,name=item['name'],param=param));x.append(value)
                lb.append(low);ub.append(high);std.append(sigma)
    return dict(in_mlins=inputs,out_mlins=outputs,var_meta=meta,x0=x,lb=lb,ub=ub,stds=std,n_vars=len(x))


def _inject_vector_to_netlists(x_vec: List[float], var_meta: List[Dict[str, Any]], in_text: str, out_text: str) -> Tuple[str, str]:
    """将连续向量安全写回输入输出网表文本"""
    cur_in = in_text
    cur_out = out_text

    if not all(math.isfinite(float(value)) for value in x_vec):
        raise ValueError('CMA向量包含非有限尺寸')
    if len(x_vec)!=len(var_meta):
        raise ValueError('CMA向量维数与独立W/L映射不一致')
    for value,meta in zip(x_vec,var_meta):
        is_hz = (meta['name'] == 'TL_bias')
        min_allowed = getattr(config, 'TL_BIAS_HIGH_Z_MIN_WIDTH_MM', 0.80) if (meta['param'] == 'W' and is_hz) else (
            getattr(config, 'TL_MIN_WIDTH_MM', 1.00) if meta['param'] == 'W' else getattr(config, 'TL_MIN_LENGTH_MM', 1.00)
        )
        if float(value) < min_allowed - 1e-9:
            raise AssertionError(f"CMA尝试注入低于物理下限尺寸: {meta['name']}.{meta['param']} = {float(value):.6f} mm < {min_allowed:.2f} mm")

        text=cur_in if meta['role']=='in' else cur_out
        pattern=rf'(MLIN:{re.escape(meta["name"])}\s+[^\n]*?\b{meta["param"]}=)[0-9.]+'
        text,count=re.subn(pattern,lambda m:m[1]+f'{float(value):.6f}',text)
        if count!=1:
            raise ValueError(f'CMA参数未唯一匹配: {meta}')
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
    """统一固定驱动多频 HB，保留可供 CMA 分辨的失败类型。"""
    from network_contract import refresh_netlist_junctions
    try:
        in_text=refresh_netlist_junctions(in_text,'in')
        out_text=refresh_netlist_junctions(out_text,'out')
    except ValueError as exc:
        return dict(success=False,score=-999,loss=9999,pae_mean=0,pae_min=0,gain_mean=0,gain_min=0,
            pout_min=0,pout_max=0,res={},failure_type='geometry',error=str(exc))
    from version_manager import result_fingerprint
    import copy
    cache_key=hashlib.sha256((in_text+out_text+repr(result_fingerprint([]))).encode('utf8')).hexdigest()
    if cache_key in _JOINT_CACHE:
        return dict(copy.deepcopy(_JOINT_CACHE[cache_key]), cache_hit=True)
    tmp_in = os.path.join(work_dir, f"{run_id}_in.net")
    tmp_out = os.path.join(work_dir, f"{run_id}_out.net")
    with open(tmp_in, "w", encoding="utf-8") as f:
        f.write(in_text)
    with open(tmp_out, "w", encoding="utf-8") as f:
        f.write(out_text)

    p_start = getattr(config, "PIN_START", getattr(config, "PIN_DBM", 30.0))
    p_stop = getattr(config, "PIN_STOP", getattr(config, "PIN_DBM", 30.0))
    p_step = getattr(config, "PIN_STEP", 1.0)

    try:
        res = evaluate_joint_hb(tmp_in,tmp_out,pin_start=p_start,pin_stop=p_stop,pin_step=p_step)
        freqs=config.target_freqs()
        stability=evaluate_joint_stability(tmp_in,tmp_out,freqs[0],freqs[-1],(freqs[-1]-freqs[0])/(len(freqs)-1))
        isolation=evaluate_bias_isolation(in_text,out_text,run_id)
        time.sleep(0.15)
    except Exception as exc:
        for p in [tmp_in, tmp_out]:
            if os.path.exists(p):
                try:
                    os.remove(p)
                except Exception:
                    pass
        if run_id == 'cma_base':
            raise
        return dict(success=False,score=-999,loss=9999,pae_mean=0,pae_min=0,gain_mean=0,gain_min=0,
            pout_min=0,pout_max=0,res={},failure_type='solver',error=str(exc))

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
        if "cma_base" in str(run_id):
            raise RuntimeError('联合HB频点缺失或指标非有限，暂停而非记作低适应度')
        return dict(success=False,score=-999,loss=9999,pae_mean=0,pae_min=0,gain_mean=0,gain_min=0,
            pout_min=0,pout_max=0,res={},failure_type='solver',error='联合HB频点缺失或指标非有限')

    from network_contract import band_average
    pae_mean = band_average(config.target_freqs(),pae_list)
    pae_min = min(pae_list)
    gain_mean = band_average(config.target_freqs(),gain_list)
    gain_min = min(gain_list)
    pout_min = min(pout_list)
    pout_max = max(pout_list)

    s11_worst=max(20*math.log10(max(p['s11_mag'],1e-15)) for p in stability['points'])
    metrics=hb_metrics(res,stability=stability,s11_worst=s11_worst,isolation=isolation)
    objective=hb_objective(metrics)
    pae_mean=metrics['pae_mean']
    answer=dict(success=True,score=objective['score'],loss=objective['loss'],
                pae_mean=pae_mean,pae_min=pae_min,gain_mean=gain_mean,gain_min=gain_min,
                pout_min=pout_min,pout_max=pout_max,res=res,bias_isolation_db=isolation,
                s11_points_db={p['freq_ghz']:20*math.log10(max(p['s11_mag'],1e-15)) for p in stability['points']},
                evaluated_input_sha256=hashlib.sha256(in_text.encode('utf8')).hexdigest(),
                evaluated_output_sha256=hashlib.sha256(out_text.encode('utf8')).hexdigest(),
                hb_metrics=metrics,objective=objective,evaluation_key=cache_key)
    _JOINT_CACHE[cache_key]=copy.deepcopy(answer)
    return answer


# ======================================================================
# 2. 赛道 A: Chen 顶刊原生方案 (CMA-ES 优化引擎)
# ======================================================================

def cma_population_size(dimensions):
    if dimensions < 1:
        raise ValueError('CMA 网表没有可调整的尺寸')
    return max(8, 4+int(3.0*math.log(dimensions)))


def run_track_a_cmaes(
    in_net_path: str,
    out_net_path: str,
    work_dir: str,
    max_iters: int = config.CO_TUNE_CMAES_MAX_ITERS,
    *, population_size=None,
) -> Dict[str, Any]:
    """赛道 A: 复刻滑铁卢 Chen 等人顶刊标准思路 (全网 2N 维高斯椭球自适应优化)"""
    print("\n" + "=" * 86)
    print("  ★ [赛道 A] 启动 Chen 顶刊原生方案: 官方 CMA-ES 全网高斯协方差自适应优化")
    print(f"  机理: 拓扑冻结，对全网微带 (W, L) 启动 2N 维协方差椭球自适应采样，固定代数预算: {max_iters}")
    print("=" * 86)

    if not isinstance(max_iters,int) or max_iters<1:
        raise ValueError("CMA固定代数必须为正整数")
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

    trace_path=Path(work_dir)/'cma_evaluation_history.jsonl'
    status_path=Path(work_dir)/'cma_status.json'
    pipeline_run_id = os.environ.get('MY_OPT_RUN_ID')

    def trace_evaluation(evaluation, generation, candidate, accepted, input_text, output_text,
                         *, started, parameters, attempt=0):
        run_id = 'base' if generation == 0 else f'g{generation}_i{candidate}_a{attempt}'
        values = evaluation if evaluation['success'] else dict(success=False, error=evaluation.get('error'),
                                                                 failure_type=evaluation.get('failure_type'))
        with trace_path.open('w' if generation == 0 else 'a', encoding='utf8') as trace:
            trace.write(json.dumps(dict(run_id=run_id, pipeline_run_id=pipeline_run_id, stage=3,
                generation=generation, candidate_index=candidate, time=datetime.now().astimezone().isoformat(),
                group=os.environ.get('MY_OPT_EXPERIMENT_GROUP'),
                attempt=attempt, elapsed_sec=time.monotonic()-started, parameters=parameters,
                input_sha256=hashlib.sha256(input_text.encode('utf8')).hexdigest(),
                output_sha256=hashlib.sha256(output_text.encode('utf8')).hexdigest(),
                accepted=accepted, input_netlist=input_text, output_netlist=output_text, **values),
                ensure_ascii=False,allow_nan=False)+'\n')

    def record_status(state, generations, stop_reason=None, **details):
        atomic_write_json(str(status_path), dict(state=state, generations=generations,
            planned_generations=max_iters, stop_reason=stop_reason, pipeline_run_id=pipeline_run_id,
            stage=3, updated_at=datetime.now().astimezone().isoformat(), **details))


    record_status('RUNNING', 0, phase='baseline')
    try:
        tick = time.monotonic()
        base_eval = _eval_joint_circuit(orig_in_text, orig_out_text, work_dir, "cma_base")
        trace_evaluation(base_eval, 0, None, base_eval['success'], orig_in_text, orig_out_text,
                         started=tick, parameters=x0)
        if not base_eval['success']:
            raise RuntimeError("CMA起点无有效双网HB响应")
    except (Exception, KeyboardInterrupt) as exc:
        record_status('PAUSED', 0, type(exc).__name__+': '+str(exc), phase='baseline')
        raise
    print(f"  [CMA-ES 起点] Score = {base_eval['score']} | 平均 PAE = {base_eval['pae_mean']}% (最低 {base_eval['pae_min']}%) | 最低 Pout = {base_eval['pout_min']} dBm")

    # 3. 配置 Nikolaus Hansen 官方 pycma 引擎
    popsize = population_size if population_size is not None else cma_population_size(n_vars)
    cma_opts = {
        "bounds": [lb, ub],
        "popsize": popsize,
        "maxiter": max_iters,
        # 每代ordinal没有跨代目标幅度含义；固定代数，不以停滞/小步认定收敛。
        "tolfun": 0, "tolfunhist": 0, "tolfunrel": 0,
        "tolstagnation": 0, "tolflatfitness": float("inf"),
        "tolx": 0, "tolxstagnation": False,
        "CMA_stds": stds,
        "verbose": -9,
        "seed": config.CO_TUNE_CMAES_SEED
    }
    # 每维按自身窗口归一化，W/L的毫米量级不再决定搜索尺度。
    scales = [high-low for low,high in zip(lb,ub)]
    normalized_x0 = [(value-low)/scale for value,low,scale in zip(x0,lb,scales)]
    cma_opts['bounds'] = [0.0, 1.0]
    cma_opts['CMA_stds'] = [std/scale for std,scale in zip(stds,scales)]
    print(f"  [尺寸窗口] 各段初值±{100*config.TL_SEARCH_RELATIVE_SPAN:.0f}%，工艺最小线宽 {config.TL_MIN_WIDTH_MM} mm；无统一W/L上限")
    es = cma.CMAEvolutionStrategy(normalized_x0, 1.0, cma_opts)

    sim_calls = 1
    proposed_vectors = rejected_geometry = solver_failures = cache_hits = 0
    best_eval = base_eval
    best_loss = base_eval["loss"]
    best_score = base_eval["score"]
    best_pae_mean = base_eval["pae_mean"]
    best_pae_min = base_eval["pae_min"]
    best_pout_min = base_eval["pout_min"]
    best_gain_mean = base_eval["gain_mean"]
    best_x = x0
    best_in_text = orig_in_text
    best_out_text = orig_out_text

    completed_generations=0
    record_status('RUNNING', 0)
    try:
        for generation in range(1,max_iters+1):
            candidates = es.ask()
            fitnesses = []
            ranks = []

            print(f"  --- [CMA-ES] Generation {generation}/{max_iters} (种群采样 λ={len(candidates)}) ---")
            for idx, normalized_x in enumerate(candidates):
                cand_x = [low+float(value)*scale for low,value,scale in zip(lb,normalized_x,scales)]
                c_in, c_out = _inject_vector_to_netlists(cand_x, var_meta, orig_in_text, orig_out_text)
                proposed_vectors+=1
                tick = time.monotonic()
                attempt = 0
                c_eval = _eval_joint_circuit(c_in, c_out, work_dir, f"cma_g{generation}_i{idx}")
                for retry in range(config.CO_TUNE_GEOMETRY_RETRIES):
                    if c_eval['success']: break
                    trace_evaluation(c_eval, generation, idx, False, c_in, c_out, started=tick,
                                     parameters=cand_x, attempt=attempt)
                    attempt += 1
                    rejected_geometry += int(c_eval.get('failure_type')=='geometry')
                    solver_failures += int(c_eval.get('failure_type')=='solver')
                    proposed_vectors += 1
                    normalized_x=es.ask(1)[0]
                    candidates[idx]=normalized_x
                    cand_x=[low+float(value)*scale for low,value,scale in zip(lb,normalized_x,scales)]
                    c_in,c_out=_inject_vector_to_netlists(cand_x,var_meta,orig_in_text,orig_out_text)
                    tick = time.monotonic()
                    c_eval=_eval_joint_circuit(c_in,c_out,work_dir,f'cma_g{generation}_i{idx}_r{retry}')
                if c_eval['success']:
                    sim_calls += 1
                    cache_hits += int(bool(c_eval.get('cache_hit')))
                else:
                    rejected_geometry += int(c_eval.get('failure_type')=='geometry')
                    solver_failures += int(c_eval.get('failure_type')=='solver')
                loss_val = c_eval["loss"]
                fitnesses.append(loss_val)
                ranks.append(tuple(c_eval['objective']['rank']) if c_eval['success'] else (float('inf'),))

                accepted=c_eval['success'] and hb_better(c_eval['hb_metrics'],best_eval['hb_metrics'])
                trace_evaluation(c_eval, generation, idx, accepted, c_in, c_out, started=tick,
                                 parameters=cand_x, attempt=attempt)
                if accepted:
                    best_eval=c_eval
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

            # 排名只用于CMA分布更新；结束由固定代数及独立数值保护决定。
            order={rank:i for i,rank in enumerate(sorted(set(ranks)))}
            es.tell(candidates, [order[rank] for rank in ranks])
            print(f"  [代际汇总] Gen {generation} 最佳 Loss = {min(fitnesses):.2f} | 全程最佳 Score = {best_score:.2f} (PAE={best_pae_mean:.2f}%)")

            completed_generations=generation
            numerical_stops={key:value for key,value in es.stop().items() if key!='maxiter'}
            record_status('RUNNING', completed_generations, best_objective=best_eval['objective'],
                          solver_failures=solver_failures, cache_hits=cache_hits)
            if numerical_stops:
                raise RuntimeError('CMA数值/安全条件触发，未完成固定预算: '+repr(numerical_stops))

    except (Exception,KeyboardInterrupt) as exc:
        record_status('PAUSED', completed_generations, type(exc).__name__+': '+str(exc),
            best_objective=best_eval['objective'], evaluation_history=str(trace_path))
        raise
    record_status('DONE', completed_generations, 'fixed_generation_budget_completed',
                  best_objective=best_eval['objective'])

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
        "solver_failures": solver_failures, "cache_hits": cache_hits,
        "evaluated_hb_networks": sim_calls,
        "evaluation_history": str(trace_path),
        "objective": best_eval["objective"],
        "in_net": cma_in_file,
        "out_net": cma_out_file,
        "generations": completed_generations,
        "planned_generations": max_iters,
        "population_size": popsize,
        "seed": config.CO_TUNE_CMAES_SEED,
        "stop_reason": "fixed_generation_budget_completed",
        "status_file": str(status_path),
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
# 3. 联合终验与结果交付
# ======================================================================

def run_joint_eval(
    input_net_path: Optional[str] = None,
    output_net_path: Optional[str] = None,
    out_dir: Optional[str] = None,
    freqs_ghz: Optional[Tuple[float, ...]] = None,
    enable_cotune: bool = True,
    version: str = config.ALGORITHM_VERSION
) -> Optional[Dict[str, Any]]:
    """双网合体协同微调与整机大信号终验全流程 (默认锁定 CMA-ES 连续协同微调)"""
    if out_dir is None:
        out_dir = os.path.join(CURRENT_DIR, "results", "03_joint_evaluation")
    os.makedirs(out_dir, exist_ok=True)

    input_net = _pick_net_path(input_net_path, os.path.join("02_input_network", "best_input_circuit.net"))

    output_net = _pick_net_path(output_net_path, os.path.join("01_output_network", "best_3port_circuit.net"))
    pipeline_run_id = os.environ.get('MY_OPT_RUN_ID')
    group = os.environ.get('MY_OPT_EXPERIMENT_GROUP')
    handoff = None
    if group:
        handoff = json.loads((Path(out_dir)/'handoff.json').read_bytes())
        contract = json.loads(Path(os.environ['MY_OPT_EXPERIMENT_CONTRACT']).read_bytes())
        if (handoff['run_id'] != pipeline_run_id or handoff['group'] != group
                or handoff['targets'] != contract['targets']):
            raise ValueError('阶段三接力归属或目标不符')
        for role, net in (('in',input_net),('out',output_net)):
            path = Path(net).resolve()
            expected = handoff['networks'][role]
            if path != Path(expected['path']).resolve() or hashlib.sha256(path.read_bytes()).hexdigest()!=expected['sha256']:
                raise ValueError(f'{role} 阶段三接力网表不符')

    # 版本35核心铁律: 直接锁定阶段一二唯一最优成果作为唯一种子，彻底取消多候选交叉初测
    print(f"[阶段三] 严格锁定阶段一二唯一最佳成果: 输入={input_net}, 输出={output_net}", flush=True)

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
    in_sum_path = os.path.join(os.path.dirname(input_net), "input_summary.json")
    if os.path.exists(in_sum_path):
        try:
            with open(in_sum_path, "r", encoding="utf-8") as f:
                in_js = json.load(f)
                in_version = in_js.get("metadata", {}).get("version", in_js.get("version", "v21"))
        except Exception:
            pass

    out_version = "v20"
    out_sum_path = os.path.join(os.path.dirname(output_net), "output_summary.json")
    if os.path.exists(out_sum_path):
        try:
            with open(out_sum_path, "r", encoding="utf-8") as f:
                out_js = json.load(f)
                out_version = out_js.get("version", "v20")
        except Exception:
            pass

    track_a_res = {}

    if not enable_cotune:
        winner_track = "Baseline Direct Evaluation"
    else:
        runs = os.environ.get('MY_OPT_ADS_WORK_DIR', os.path.join(CURRENT_DIR, 'runs'))
        work_cotune = os.path.join(runs, 'joint_cma')
        os.makedirs(work_cotune, exist_ok=True)

        options = {'population_size':handoff['cma_population_size']} if handoff else {}
        track_a_res=run_track_a_cmaes(input_net,output_net,work_cotune,max_iters=config.CO_TUNE_CMAES_MAX_ITERS,**options)
        winner_track='Track A (CMA-ES)'
        best_final_in,best_final_out=track_a_res['in_net'],track_a_res['out_net']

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
        'pipeline_run_id': pipeline_run_id,
        'group': group,
        'handoff': handoff,
        "timestamp": now_str,
        "run_id": os.environ.get("MY_OPT_RUN_ID"),
        "input_version": in_version,
        "output_version": out_version,
        "input_netlist": input_net,
        "output_netlist": output_net,
        "freqs_ghz": list(freqs_ghz),
        "pin_sweep": [p_start, p_stop, p_step],
        "winner_track": winner_track,
        "track_a_cmaes": track_a_res,
        "joint_stability": stab_res,
        "bias_isolation_db": isolation,
        "results": []
    }

    report_lines = []
    report_lines.append("=" * 86)
    report_lines.append("  My_Optimizer — 阶段三: 双网合体全动态CMA微调与整机终验报告")
    report_lines.append("=" * 86)
    report_lines.append(f"生成时间    : {now_str} (GMT+8)")
    report_lines.append(f"项目负责人  : 柳锐凯")
    report_lines.append(f"输入网络版本: {in_version} | 终验网表: {input_net}")
    report_lines.append(f"输出网络版本: {out_version} | 终验网表: {output_net}")
    report_lines.append(f"对标胜出方案: {winner_track}")
    report_lines.append("")

    if track_a_res:
        report_lines.append("【阶段三: CMA-ES 固定预算微调结果 (默认微调引擎)】")
        report_lines.append(f"  微调方案                  : Track A (Chen 原生 CMA-ES 连续协方差协同微调)")
        report_lines.append(f"  完成代数 / 计划代数     : {track_a_res['generations']} / {track_a_res['planned_generations']}")
        report_lines.append(f"  结束原因                   : {track_a_res['stop_reason']}")
        report_lines.append(f"  候选网络评价次数        : {track_a_res.get('sim_calls', 0)}")
        report_lines.append(f"  端到端微调耗时            : {track_a_res.get('elapsed_sec', 0):.1f} s")
        report_lines.append(f"  微调前平均 PAE            : {track_a_res.get('base_pae_mean', 0):.2f} %")
        report_lines.append(f"  微调后平均 PAE            : {track_a_res.get('tuned_pae_mean', 0):.2f} % (Δ = {track_a_res.get('delta_pae_mean', 0):+.2f} %)")
        report_lines.append(f"  微调后最劣频点 PAE        : {track_a_res.get('tuned_pae_min', 0):.2f} %")
        report_lines.append(f"  微调后最低固定驱动输出功率   : {track_a_res.get('tuned_pout_min', 0):.2f} dBm")
        report_lines.append(f"  带内平均PAE Score        : {track_a_res.get('tuned_score', 0):.2f}")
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
            "pae_available_percent": hb_item["pae_available_percent"],
            "pae_accepted_percent": hb_item.get("pae_accepted_percent")
        })

        line = f"     {f_ghz:6.3f}   |   {gain_ss:6.2f} dB |  {pae:6.2f} %  | {pout:6.2f} dBm |  {sat_gain:6.2f} dB |   {pin_sat:5.1f} dBm   | {ok}"
        report_lines.append(line)
        print("  " + line, flush=True)

    report_lines.append("")
    if all_pae:
        summary["pae_mean"] = round(__import__("network_contract").band_average(freqs_ghz,all_pae), 2)
        summary["pae_mean_arithmetic"] = sum(all_pae)/len(all_pae)
        summary["cma_pae_average_mode"] = getattr(config, 'CMA_PAE_AVERAGING', 'trapezoidal')
        summary["cma_min_gain_db"] = config.MIN_GAIN_REQUIRED_DB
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
    summary['version']=version
    in_band=[p for p in stab_res['points'] if config.TARGET_BAND[0]<=p['freq_ghz']<=config.TARGET_BAND[1]]
    final_s11=max(20*math.log10(max(p['s11_mag'],1e-15)) for p in in_band)
    summary['hb_objective']=hb_objective(hb_metrics(hb_cw_sat,stability=stab_res,
        s11_worst=final_s11,isolation=isolation))
    summary['objective_policy']='stability_power_minimum_PAE_tiers_then_mean_PAE; S11_and_isolation_tiebreaks'
    from version_manager import finish_result
    finish_result(summary,[('in',input_net),('out',output_net)],[
        ('整机平均PAE',summary['pae_mean'],'>=',config.CO_TUNE_TARGET_PAE,'performance'),
        ('最低PAE',summary['pae_min'],'>=',config.HB_PAE_MIN_PERCENT,'performance'),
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
    tools_dir = os.path.join(CURRENT_DIR, 'tools')
    if tools_dir not in sys.path: sys.path.insert(0, tools_dir)
    from circuit_schematic_renderer import CircuitSchematicRenderer
    renderer = CircuitSchematicRenderer()
    for role, net in (('input', input_net), ('output', output_net)):
        renderer.render_from_file(net, os.path.join(out_dir, role + '_ads_structure.png'),
                                  generation_info='双网终验：' + ('全部达标' if summary['performance_pass'] else '尚未全部达标'))

    return summary


if __name__ == "__main__":
    import argparse
    parser = argparse.ArgumentParser(description="双网合体全动态自适应协同微调与整机终验 (默认锁定 CMA-ES)")
    parser.add_argument("--version",default=config.ALGORITHM_VERSION)
    parser.add_argument("--input-net", default=None, help="输入网表路径")
    parser.add_argument("--output-net", default=None, help="输出网表路径")
    parser.add_argument("--out-dir", default=None, help="输出目录")
    parser.add_argument("--no-cotune", action="store_true", help="禁用协同微调，仅做纯终验")
    args = parser.parse_args()

    run_joint_eval(input_net_path=args.input_net,output_net_path=args.output_net,
                   out_dir=args.out_dir,enable_cotune=not args.no_cotune,version=args.version)
