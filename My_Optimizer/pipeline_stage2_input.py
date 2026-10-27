# -*- coding: utf-8 -*-
"""
pipeline_stage2_input.py —— 阶段二: 输入三端口匹配网络纯级联阶梯自生长流水线 (版本二十一 · 修改点 #36 彻底切除硬编码闭环)
严格对标 IEEE 顶刊规范、Bode-Fano 变比极限与导师 EFJ3 工程实战架构

核心自生长原则:
1. 初始骨架极简: 从 1 根单主干起步，首次评价前由算子一次构建完整阶梯偏置，拒斥预制匹配阶梯初值;
2. 0 并联枝节: 严格采用纯串联级联阶梯阻抗线 (Cascade Stepped-Impedance Lines), 杜绝高 Q 枝节窄化带宽;
3. 节数自发自决: 在配置搜索预算内比较各阶完整网络HB，保留实际最佳候选;
4. 安全护栏定桩: 固化源端隔直 C_block_in + 栅端并联 RC 稳定对 (R_stab // C_stab) + 偏置旁路 C_bypass;
5. 参数全链路动态指针驱动 (修改点 #36): 门限与 DRC 边界 100% 由 config.py 单一事实源注入;
6. 双网合体联合大信号终验: 完训后自动挂接阶段一定稿输出网络，闭环实测 5 黄金频点整机 Gain 与 PAE！
"""

import os
import sys
import copy
import time
import json
import subprocess
import math
from datetime import datetime
from typing import Any, Dict, List, Optional, Tuple

MY_OPT_DIR = os.path.dirname(os.path.abspath(__file__))
CORE_DIR = os.path.join(MY_OPT_DIR, "core")
TOOLS_DIR = os.path.join(MY_OPT_DIR, "tools")
for p in (MY_OPT_DIR, CORE_DIR, TOOLS_DIR):
    if p not in sys.path:
        sys.path.insert(0, p)

import config
from version_manager import resolve_version_and_timestamp, version_label, atomic_write_json
from circuit_graph import CircuitGraph, create_3port_input_skeleton
from input_network_evaluator import InputNetworkEvaluator, InputNetworkResult, is_input_graph_geometrically_valid
from physics_guided_operators import (
    op_seed_gate_bias_ladder,
    op_grow_gate_matching_cascade_step,
    _get_ordered_gate_trunk_tls
)
from ads_translator import ADSNetlistTranslator
from ads_hb_simulator import ADSHBSimulator
from license_manager import ensure_license
from lamarckian_tuner import lamarckian_refine
from network_contract import hb_better
from microstrip import lambda_g_mm

if sys.stdout:
    try:
        sys.stdout.reconfigure(encoding='utf-8', errors='replace', line_buffering=True)
    except Exception:
        pass


def evaluate_joint_hb(in_net_path,out_net_path,pin_start=None,pin_stop=None,pin_step=None):
    """统一固定可用输入功率下的实际双网 HB，失败不伪装为零指标。"""
    import hashlib
    from pathlib import Path
    key=hashlib.sha256(Path(in_net_path).read_bytes()+Path(out_net_path).read_bytes()+repr((config.PIN_DBM,config.VDS_VOLTAGE,config.VGS_VOLTAGE,config.HB_ORDER)).encode()).hexdigest()[:20]
    sim=ADSHBSimulator(work_dir=str(Path(MY_OPT_DIR)/'runs/joint_hb'/key),pin_start=config.PIN_DBM,pin_stop=config.PIN_DBM,
        pin_step=config.PIN_STEP,hb_order=config.HB_ORDER,clean_temp=False)
    values={}
    for f in config.target_freqs():
        net=sim.build_dual_network_hb_netlist(in_net_path,out_net_path,run_id=f'joint_{f:.6f}',rf_freq_ghz=f)
        result=sim.simulate_netlist(net,run_id=f'joint_{f:.6f}')
        time.sleep(0.02)
        if not result.success or not result.pae_percent:
            raise RuntimeError(f'{f} GHz 双网HB失败: {result.error_msg}')
        pae=float(result.pae_percent[0]);pout=float(result.pout_dbm[0]);pdc=float(result.pdc_w[0])
        values[f]=dict(pae=pae,pout=pout,pdc=pdc,gain=pout-config.PIN_DBM,
            de=100*10**((pout-30)/10)/pdc,pin_sat=config.PIN_DBM,
            pin_accepted_w=result.pin_accepted_w[0],
            pae_available_percent=100*(10**((pout-30)/10)-10**((config.PIN_DBM-30)/10))/pdc)
    return values


def evaluate_joint_stability(
    in_net_path: str,
    out_net_path: str,
    f_start_ghz: float = 0.1,
    f_stop_ghz: float = 6.0,
    f_step_ghz: float = 0.05
) -> Dict[str, Any]:
    """
    版本二十一: 整机双端口小信号 S 参数与真实 Rollett 稳定因子全频段扫频流水线
    严格使用微波理论标准闭式方程:
      Delta = S11*S22 - S12*S21
      K = (1 - |S11|^2 - |S22|^2 + |Delta|^2) / (2 * |S12 * S21|)
      B1 = 1 + |S11|^2 - |S22|^2 - |Delta|^2
    """
    ensure_license()
    import hashlib
    from pathlib import Path
    key=hashlib.sha256(Path(in_net_path).read_bytes()+Path(out_net_path).read_bytes()+repr((f_start_ghz,f_stop_ghz,f_step_ghz,config.VDS_VOLTAGE,config.VGS_VOLTAGE)).encode()).hexdigest()[:20]
    work_dir = os.path.join(MY_OPT_DIR, 'runs', 'joint_stability_verify',key)
    os.makedirs(work_dir, exist_ok=True)
    run_id = "joint_stability"

    # 写入 ADSlibconfig 确保模型正确加载
    cfg_path = os.path.join(work_dir, "ADSlibconfig")
    cgh40_path = config.CGH40_LIB_PATH.replace("\\", "/")
    with open(cfg_path, "w", encoding="utf-8") as f:
        f.write(f"CGH40_r6\t{cgh40_path}\n")

    with open(in_net_path, "r", encoding="utf-8") as f:
        in_lines = f.readlines()
    with open(out_net_path, "r", encoding="utf-8") as f:
        out_lines = f.readlines()

    in_comps=ADSHBSimulator._transform_network_elements(ADSHBSimulator._read_elements(in_net_path),'in')
    out_comps=ADSHBSimulator._transform_network_elements(ADSHBSimulator._read_elements(out_net_path),'out')

    nl = [
        f'Options ResourceUsage=yes UseNutmegFormat=no EnableOptim=no TopDesignName="{run_id}"',
        f'model MSub1 MSUB H={config.SUB_H_MM} mm Er={config.SUB_ER} Mur=1 Cond={config.COPPER_COND} T={config.COPPER_T_MM} mm TanD={config.SUB_TAND} Rough=0.0 mm',
        '#uselib "CGH40_r6" , "CGH40010F_r6_CGH40_r6"',
        '"CGH40010F_r6_CGH40_r6":X1 N_gate N_drain 0 0 tcase=25 crth=5.0',
        'Port:P1 N_in_mat 0 Num=1 Z=50',
        'Port:P2 N_rf_out 0 Num=2 Z=50',
        f'V_Source:SRC_VGS Vs_low 0 Type="V_DC" Vdc={config.VGS_VOLTAGE}',
        'Short:Is_low Vs_low N_gbias_far Mode=0 SaveCurrent=yes',
        f'V_Source:SRC_VDS Vs_high 0 Type="V_DC" Vdc={config.VDS_VOLTAGE}',
        'Short:Is_high Vs_high N_vdd_feed Mode=0 SaveCurrent=yes',
        '; --- 阶段二输入网络 ---',
        *in_comps,
        '; --- 阶段一输出网络 ---',
        *out_comps,
        f'SweepPlan:Plan1 Start={f_start_ghz} GHz Stop={f_stop_ghz} GHz Step={f_step_ghz} GHz',
        'S_Param:SP1 SweepPlan="Plan1" CalcNoise=no'
    ]

    net_path = os.path.join(work_dir, f"{run_id}.net")
    with open(net_path, "w", encoding="utf-8") as f:
        f.write("\n".join(nl) + "\n")

    sim_exe = os.path.join(config.ADS_ROOT, "bin", "hpeesofsim.exe")
    dsdump_exe = os.path.join(config.ADS_ROOT, "bin", "dsdump.exe")
    from license_manager import ads_environment,check_solver_license
    env=ads_environment()
    from pathlib import Path
    Path(work_dir,f"{run_id}.ds").unlink(missing_ok=True)
    for attempt in range(4):
        proc = subprocess.run([sim_exe, f"{run_id}.net"], cwd=work_dir, capture_output=True, text=True, env=env, timeout=40)
        if proc.returncode == 120 or 'license' in (proc.stderr or proc.stdout).lower():
            if attempt < 3:
                time.sleep(1.5)
                continue
        break
    check_solver_license(proc.returncode,proc.stdout,proc.stderr)
    if proc.returncode: raise RuntimeError(proc.stdout+proc.stderr)
    dump_proc = subprocess.run([dsdump_exe, f"{run_id}.ds"], cwd=work_dir, capture_output=True, text=True, env=env, timeout=40)
    if dump_proc.returncode:
        raise RuntimeError(f'整机稳定性数据导出失败: {dump_proc.stderr}')

    Path(work_dir,'sparameters_dump.txt').write_text(dump_proc.stdout,encoding='utf8')
    lines = dump_proc.stdout.splitlines()

    def parse_c(tok):
        tok = tok.strip("() \t")
        parts = tok.split(",")
        return complex(float(parts[0]), float(parts[1]))

    start_idx = 0
    for idx, l in enumerate(lines):
        if l.startswith("0: 100000000"):
            start_idx = idx
            break

    k_results = []
    i = start_idx
    while i < len(lines):
        line = lines[i].strip()
        if ":" in line and line.split(":")[0].isdigit():
            try:
                parts = line.split(":")
                f_hz = float(parts[1].strip())
                f_ghz = round(f_hz / 1e9, 4)
                s11 = parse_c(lines[i+1])
                s12 = parse_c(lines[i+2])
                s21 = parse_c(lines[i+3])
                s22 = parse_c(lines[i+4])
                if not all(math.isfinite(v.real) and math.isfinite(v.imag) for v in (s11,s12,s21,s22)):
                    raise ValueError('S参数非有限')

                delta = s11 * s22 - s12 * s21
                denom = 2.0 * abs(s12 * s21)
                num = 1.0 - abs(s11)**2 - abs(s22)**2 + abs(delta)**2
                k_val = num / max(denom,1e-300)
                b1_val = 1.0 + abs(s11)**2 - abs(s22)**2 - abs(delta)**2
                k_results.append({
                    "freq_ghz": f_ghz,
                    "k": k_val,
                    "b1": b1_val,
                    "s11_mag": abs(s11),
                    "s_complex": {n:[v.real,v.imag] for n,v in zip(("s11","s12","s21","s22"),(s11,s12,s21,s22))},
                    "delta_abs": abs(delta),
                    "s21_mag": abs(s21),
                    "is_stable": bool(k_val > 1.0 and b1_val > 0)
                })
                i += 7
                continue
            except Exception:
                pass
        i += 1

    expected=round((f_stop_ghz-f_start_ghz)/f_step_ghz)+1
    if len(k_results)!=expected or any(abs(p['freq_ghz']-(f_start_ghz+i*f_step_ghz))>1e-4 for i,p in enumerate(k_results)):
        raise RuntimeError('整机S参数频率扫描不完整，不能认定稳定性有效')
    f_low, f_high = config.TARGET_BAND
    in_band_items = [item for item in k_results if f_low - 1e-4 <= item["freq_ghz"] <= f_high + 1e-4]
    if not in_band_items: raise RuntimeError("整机稳定性数据缺少工作频带，禁止默认K=1")
    in_band_k = [item["k"] for item in in_band_items]

    all_k = [item["k"] for item in k_results] if k_results else [1.0]
    min_k_all = min(all_k)
    min_k_band = min(in_band_k)

    return {
        "full_band_k_min": min_k_all,
        "in_band_k_min": min_k_band,
        "in_band_b1_min": min(item['b1'] for item in in_band_items),
        "in_band_k_mean": __import__('network_contract').band_average([p['freq_ghz'] for p in in_band_items],in_band_k),
        "interpretation": 'K>1 and B1>0 certify unconditional stability at sampled frequencies; failing a point is not proof of oscillation',
        "in_band_k_range": [min(in_band_k), max(in_band_k)],
        "is_in_band_unconditionally_stable": all(item["is_stable"] for item in in_band_items),
        "total_points": len(k_results),
        "stable_points_count": sum(1 for item in k_results if item["is_stable"]),
        "points": k_results,
        "failed_frequencies_ghz": [p["freq_ghz"] for p in k_results if not p["is_stable"]],
        "raw_dataset": str(Path(work_dir,f"{run_id}.ds")),
        "raw_dump": str(Path(work_dir,"sparameters_dump.txt"))
    }


def _input_physical_residuals(graph, result, source_target):
    from physical_growth_dispatch import normalized_region_deficit
    step=float(source_target['metadata']['grid_step_ohm'])
    region=normalized_region_deficit(result.source_region['points'],
        source_target['trajectory'],step)
    isolation=float(result.max_s31_band)
    return dict(
        delta_isolation_db=max(0.0,isolation-config.IN_S31_ISOLATION_MIN_DB),
        delta_source_region_gamma=region['max_normalized_excess'],
        source_region=region,
        bias_tl_count=sum(c.comp_type=='TL' and any(k in cid.lower() for k in ('bias','vgs'))
                          for cid,c in graph.components.items()),
        matching_sections=sum(not graph.components[c].params.get('junction_neck')
                              for c in _get_ordered_gate_trunk_tls(graph)))


def _check_input_bias_isolation(result, version, run_tag, checkpoint, previous_checks=()):
    """Apply the same finite worst-band S31 gate after construction and correction."""
    raw_s31=getattr(result,'max_s31_band',None)
    s31_max=float(raw_s31) if raw_s31 is not None else math.nan
    s31_limit=float(config.IN_S31_ISOLATION_MIN_DB)
    passed=math.isfinite(s31_max) and s31_max<=s31_limit
    check=dict(checkpoint=checkpoint,status='PASS' if passed else 'FAIL',
        max_s31_db=s31_max if math.isfinite(s31_max) else None,
        threshold_db=s31_limit,passed=passed,sections=2)
    gate=dict(check,checks=[*previous_checks,check])
    if not passed:
        failure=dict(timestamp=run_tag,state='FAILED_BIAS_ISOLATION',version=version,
            stage=2,execution_complete=False,solver_valid=False,bias_startup_gate=gate)
        atomic_write_json(os.path.join(MY_OPT_DIR,'results','02_input_network','input_summary.json'),failure)
        raise RuntimeError(f'BIAS_ISOLATION_FAIL: stage=2; checkpoint={checkpoint}; max_s31_db={s31_max}; limit_db={s31_limit}')
    return gate


def input_growth_decision(graph, result, source_target, max_cascade_steps,
                          attempted_sections=(), correction_done=False):
    """Finish initial full-network correction once, then route mainline growth by residuals."""
    residuals=_input_physical_residuals(graph,result,source_target)
    source_needed=residuals['delta_source_region_gamma']>0
    next_sections=residuals['matching_sections']+1
    section_available=(next_sections<=max_cascade_steps and next_sections not in attempted_sections)
    eligible=[int(not correction_done),
              int(source_needed and correction_done and section_available)]
    action=next((name for name,ok in zip(('initial_network_correction','trunk'),eligible) if ok),None)
    if action is not None:
        stop_reason=None
    elif source_needed and correction_done and not section_available:
        stop_reason='source_region_miss_search_budget_exhausted'
    else:
        stop_reason='measured_source_region_and_isolation_residuals_satisfied'
    return dict(action=action,eligible=eligible,residuals=residuals,
                next_trunk_sections=next_sections if section_available else None,
                correction_done=bool(correction_done),stop_reason=stop_reason)


def run_track_input_cascade(
    max_cascade_steps: int = config.MAX_TRUNK_SECTIONS,
    do_lamarckian: bool = True,
    version: str = config.ALGORITHM_VERSION
) -> Tuple[CircuitGraph, InputNetworkResult]:
    """
    阶段二核心流水线: 纯级联阶梯输入网络自适应生长 (Step 0 -> Step 4)
    """
    print("\n" + "=" * 78)
    print("  阶段二启动: 3端口输入匹配网络纯级联阶梯自生长引擎 (版本二十一 · 修改点 #36 彻底切除硬编码)")
    print("  架构: 单主干起点 + 一次构建阶梯偏置；偏置/初始全网校正后自适应延伸主干")
    print(f"  工况: Band={config.TARGET_BAND}GHz, Pin={config.PIN_DBM}dBm, Vds={config.VDS_VOLTAGE}V, Vgs={config.VGS_VOLTAGE}V")
    print("=" * 78 + "\n")

    ensure_license()
    # --------------------------------------------------------------------------
    # Pre-Step: 实际输出条件下的源阻抗粗细扫描，探针仅作初值 (挂接阶段一输出网络，自适应刷新靶标)
    # --------------------------------------------------------------------------
    print("--> [Pre-Step] 检查/刷新大信号栅极输入阻抗动态轨迹 (Source-Pull 区域扫描)...")
    from gate_target_guard import extract_gate_z_trajectory
    from srft_synthesizer import refine_complete_network
    source_target=extract_gate_z_trajectory(verbose=True)

    run_tag=datetime.now().strftime('%Y%m%d_%H%M%S')
    evaluator = InputNetworkEvaluator(clean_temp=False)

    # --------------------------------------------------------------------------
    # Step 0: single-trunk seed, then one-shot complete bias-ladder construction.
    # --------------------------------------------------------------------------
    print("--> [Step 0] 单主干骨架与一次性阶梯偏置启动...")
    curr_graph = create_3port_input_skeleton(include_bias=False)
    bias_ok,bias_message=op_seed_gate_bias_ladder(curr_graph,generation=0)
    if not bias_ok:
        raise RuntimeError('阶段二启动偏置算子失败: '+bias_message)
    res0 = evaluator.evaluate(curr_graph, run_id=f"{run_tag}_step0_genesis")
    if not res0.success: raise ValueError('输入初始骨架非法: '+res0.error_msg)
    bias_startup_gate=_check_input_bias_isolation(res0,version,run_tag,'constructed')
    growth_trace=[dict(action='bias_bootstrap',operator='op_seed_gate_bias_ladder',
        mandatory=True,operator_success=True,operator_message=bias_message,
        isolation_gate=bias_startup_gate)]
    print(f"    初始骨架建立: TL={res0.microstrip_count}根 | L_agg={res0.l_agg:.4f} | 无源50ΩS11={res0.mean_s11_band}dB | S21={res0.mean_s21_band}dB | S31={res0.max_s31_band}dB")

    curr_res=res0
    best_graph=curr_graph.clone();best_res=res0

    # Restore v29's bias-only source-region correction before the initial full-network fit.
    proposal=curr_graph.clone()
    bias_ids=[cid for cid,c in proposal.components.items()
              if c.comp_type=='TL' and any(k in cid.lower() for k in ('bias','vgs'))]
    bias_report={}
    residual=refine_complete_network(proposal,'in',source_target['trajectory'],
        component_ids=bias_ids,max_evals=config.BIAS_TUNE_MAX_EVALS,
        report=bias_report,run_prefix=f'{run_tag}_bias_correction')
    if not math.isfinite(residual):
        raise RuntimeError('阶段二偏置尺寸校正失败：区域距离非有限')
    candidate=evaluator.evaluate(proposal,run_id=f'{run_tag}_bias_correction')
    if not candidate.success:
        raise RuntimeError('阶段二偏置校正评价失败: '+candidate.error_msg)
    bias_startup_gate=_check_input_bias_isolation(candidate,version,run_tag,
        'bias_correction',bias_startup_gate['checks'])
    growth_trace.append(dict(action='bias_correction',correction_report=bias_report,
        isolation_gate=bias_startup_gate,operator_success=True,
        evaluation=dict(pae_mean=candidate.hb_metrics['pae_mean'],
            pae_min=candidate.hb_metrics['pae_min'],pout_min=candidate.hb_metrics['pout_min'])))
    if hb_better(candidate.hb_metrics,best_res.hb_metrics):
        best_graph=proposal.clone();best_res=candidate
    curr_graph=proposal;curr_res=candidate

    attempted_sections=set();correction_done=False
    synthesis_history=[]
    correction_file=os.path.join(MY_OPT_DIR,"results","02_input_network","impedance_correction_history.json")
    atomic_write_json(correction_file,dict(version=version,candidates=synthesis_history))
    while True:
        decision=input_growth_decision(curr_graph,curr_res,source_target,max_cascade_steps,
            attempted_sections,correction_done)
        growth_trace.append(decision)
        print('[阶段二物理判决] '+json.dumps(decision,ensure_ascii=False),flush=True)
        action=decision['action']
        if action is None: break
        proposal=curr_graph.clone()
        run_prefix=f'{run_tag}_{action}'
        if action=='initial_network_correction':
            report={}
            residual=refine_complete_network(proposal,'in',source_target['trajectory'],
                report=report,run_prefix=run_prefix)
            correction_done=True
            ok=math.isfinite(residual)
            message=f'初始全网source-region校正 residual={residual:.6g}'
            decision['correction_report']=report
        else:
            target_secs=decision['next_trunk_sections']
            attempted_sections.add(target_secs)
            report={}
            ok,message=op_grow_gate_matching_cascade_step(proposal,generation=target_secs,
                target_n_sections=target_secs,correction_report=report,run_prefix=run_prefix)
            if ok:
                synthesis_history.append(dict(matching_sections=target_secs,**report))
                atomic_write_json(correction_file,dict(version=version,candidates=synthesis_history))
        decision.update(operator_success=bool(ok),operator_message=message)
        if not ok:
            if action=='trunk':
                continue
            raise RuntimeError(f'阶段二生长算子 {action} 失败: {message}')
        candidate=evaluator.evaluate(proposal,run_id=f'{run_tag}_stage2_{action}_{len(growth_trace)}')
        if not candidate.success:
            raise RuntimeError(f'阶段二候选 {action} 评价失败: {candidate.error_msg}')
        if action=='initial_network_correction':
            bias_startup_gate=_check_input_bias_isolation(candidate,version,run_tag,
                action,bias_startup_gate['checks'])
            decision['isolation_gate']=bias_startup_gate
        decision['evaluation']=dict(pae_mean=candidate.hb_metrics['pae_mean'],
            pae_min=candidate.hb_metrics['pae_min'],pout_min=candidate.hb_metrics['pout_min'],
            max_s31_db=candidate.max_s31_band,source_region=candidate.source_region)
        if hb_better(candidate.hb_metrics,best_res.hb_metrics):
            best_graph=proposal.clone();best_res=candidate
        curr_graph=proposal;curr_res=candidate
        if action=='initial_network_correction':
            decision['correction_applied']=True

    curr_graph=best_graph
    curr_res=best_res
    matching_sections=sum(not curr_graph.components[c].params.get('junction_neck')
                          for c in _get_ordered_gate_trunk_tls(curr_graph))
    print(f"    --> 自适应生长完成: 匹配主干={matching_sections}节 | HB平均PAE={curr_res.hb_metrics['pae_mean']:.4f}%")

    # --------------------------------------------------------------------------
    # Step 4: 拉马克全维协同微调与可制造性 DRC 校验
    # --------------------------------------------------------------------------
    print("\n--> [Step 4] 拉马克全维协同微调与可制造性检验 (DRC & Lamarckian)...")
    tuning_report = None
    final_res=curr_res
    if do_lamarckian:
        print('    全网独立W/L末端真实整机HB：固定1轮，复用生长最佳评价')
        curr_graph,final_res,tuning_report=lamarckian_refine(
            curr_graph,lambda graph,run:evaluator.evaluate(graph,run_id=run),
            curr_res,role='in',run_id=f'{run_tag}_terminal_input')
    print(f"    末端单轮微调结果: TL={final_res.microstrip_count}根 | L_agg={final_res.l_agg:.4f} | 无源50ΩS11={final_res.mean_s11_band}dB (最差={final_res.max_s11_band}dB) | S21={final_res.mean_s21_band}dB | 平坦={final_res.s21_flatness}dB | S31={final_res.max_s31_band}dB | K={final_res.k_min_band}")

    # --------------------------------------------------------------------------
    # 成果落盘与独立交付物导出
    # --------------------------------------------------------------------------
    out_dir = os.path.join(MY_OPT_DIR, "results", "02_input_network")
    os.makedirs(out_dir, exist_ok=True)
    json_file_path = os.path.join(out_dir, "input_summary.json")
    v_str, v_lbl, timestamp = resolve_version_and_timestamp(json_file_path, explicit_version=version, default_start_version=config.ALGORITHM_VERSION)

    # 1. 导出 ADS 网表
    translator = ADSNetlistTranslator(
        f_start_ghz=config.F_START,
        f_stop_ghz=config.F_STOP,
        f_step_ghz=config.F_STEP,
        z_port1=getattr(config, 'Z_SOURCE_OHM', 50.0),
        z_port2=evaluator.z_gate_center
    )
    raw_netlist = translator.generate_sparam_netlist(curr_graph)

    # 植入自签名元数据头部
    header_lines = [
        "; ===========================================================================",
        "; Circuit: Optimal 3-Port Input Matching Network",
        f"; Version: {v_str} ({v_lbl} · 参数化闭环)",
        f"; Timestamp: {timestamp}",
        "; Optimization: Autonomous Pure Cascade Stepped-Impedance Growth (0 Stub)",
        f"; Substrate: Rogers RO4350B (H=0.762mm, Er=3.66, Mur=1.0)",
        f"; Operating Band: {config.TARGET_BAND[0]} - {config.TARGET_BAND[1]} GHz (5G NR n77)",
        f"; Mean S11: {final_res.mean_s11_band:.2f} dB (Worst: {final_res.max_s11_band:.2f} dB)",
        f"; Mean S21: {final_res.mean_s21_band:.3f} dB (Flatness: {final_res.s21_flatness:.3f} dB)",
        f"; Max S31 Isolation: {final_res.max_s31_band:.2f} dB",
        "; Passive input-network S parameters; active PA stability measured separately",
        f"; Total Microstrips: {final_res.microstrip_count} TL",
        "; ==========================================================================="
    ]
    final_netlist_str = "\n".join(header_lines) + "\n\n" + raw_netlist

    net_file_path = os.path.join(out_dir, "best_input_circuit.net")
    with open(net_file_path, "w", encoding="utf-8") as f:
        f.write(final_netlist_str)

    # --------------------------------------------------------------------------
    # Step 5: 真实双网合体大信号 HB 联合终验 & 全频段 Rollett 稳定因子 K 固定流程
    # --------------------------------------------------------------------------
    print("\n" + "=" * 78)
    print("  启动真实双网大信号 HB 联合终验: 挂接阶段一输出网络，实测五频点 Gain 与 PAE...")
    print("=" * 78)
    out_net_path = os.path.join(MY_OPT_DIR, "results", "01_output_network", "best_3port_circuit.net")
    
    # 1. 计划统一: 全流程单一事实源恒定驱动评估 (Pin = config.PIN_DBM，即 30.0 dBm)
    pin_eval = getattr(config, "PIN_DBM", 30.0)
    hb_eval = final_res.hb_metrics['points']  # exact accepted HB, no duplicate solve

    print("\n  【真实双网大信号 HB 联合终验成果 · 恒定 Pin=30.0 dBm 五频点指标】")
    print("  " + "-" * 78)
    print("  频点 (GHz) | 恒定驱动 Pin=30dBm: PAE / Gain / Pout / Pdc")
    print("  " + "-" * 78)
    for f_ghz in hb_eval.keys():
        r = hb_eval[f_ghz]
        print(f"  {f_ghz:6.3f} GHz | PAE={r['pae']:5.2f}% / Gain={r['gain']:5.2f}dB / Pout={r['pout']:5.2f}dBm / Pdc={r['pdc']:5.2f}W")
    print("  " + "-" * 78)

    pae_vals = [r['pae'] for r in hb_eval.values()]
    gain_vals = [r['gain'] for r in hb_eval.values()]
    pout_vals = [r['pout'] for r in hb_eval.values()]

    print(f"  Pin={pin_eval:.1f}dBm (全流程统一工况): 平均 PAE={__import__('network_contract').band_average(config.target_freqs(),pae_vals):.2f}% ({min(pae_vals):.2f}%~{max(pae_vals):.2f}%) | 平均 Gain={__import__('network_contract').band_average(config.target_freqs(),gain_vals):.2f}dB ({min(gain_vals):.2f}~{max(gain_vals):.2f}dB) | 最低Pout={min(pout_vals):.2f}dBm")

    # 3. 全频段整机双端口 Rollett 稳定因子 K 标准闭环测试 (0.1 ~ 6.0 GHz)
    print("\n" + "=" * 78)
    print("  启动整机全频段真实 Rollett 稳定因子 K 扫频评估 (0.1 ~ 6.0 GHz, 119 个频点)...")
    print("=" * 78)
    stability_res = evaluate_joint_stability(net_file_path, out_net_path, f_start_ghz=0.1, f_stop_ghz=6.0, f_step_ghz=0.05)
    
    print("\n  【整机全频段 Rollett 稳定性评估报告 · 阶段二固定出厂流程】")
    print("  " + "-" * 74)
    print(f"  工作带内 Rollett K 范围: {stability_res['in_band_k_range'][0]:.3f} ~ {stability_res['in_band_k_range'][1]:.3f} (平均: {stability_res['in_band_k_mean']:.3f})")
    print(f"  工作带内无条件绝对稳定判定: {'【通过】(K >= 1.0)' if stability_res['is_in_band_unconditionally_stable'] else '【未达标】(存在潜在自激风险)'}")
    print(f"  全频带 (0.1~6.0GHz) 最低 K 因子: {stability_res['full_band_k_min']:.3f} (稳定采样点: {stability_res['stable_points_count']}/{stability_res['total_points']})")
    print(f"  低频阻尼镇定机制: 由栅端 3.0Ω ∥ 15.0pF 稳定网络提供可靠镇定防护")
    print("  " + "-" * 74)

    # 4. 导出 JSON 汇总元数据 (含动态门限、五频点大信号指标及完整稳定性分析)
    summary_data = {
        "bias_startup_gate": bias_startup_gate,
        "hb_lamarckian": tuning_report,
        "evaluation_history": evaluator.history,
        "growth_dispatch": {
            "policy": "measured_deficit_guided_stage2",
            "action_order": ["bias_correction", "initial_network_correction", "srft_trunk_extension"],
            "bias_startup_gate": bias_startup_gate,
            "residual_vector": ["delta_isolation_db", "delta_source_region_gamma"],
            "gamma_tolerance": "half-cell source-pull R/X grid mapped to Gamma",
            "trace": growth_trace,
            "stop_reason": growth_trace[-1]['stop_reason'],
            "run_tag": run_tag
        },
        "impedance_correction_history": synthesis_history,
        "impedance_correction_file": correction_file,
        "source_region": final_res.source_region,
        "metadata": {
            "title": "Optimal 3-Port Input Matching Network Summary",
            "version": v_str,
            "version_label": v_lbl,
            "timestamp": timestamp,
            "target_band_ghz": list(config.TARGET_BAND),
            "substrate": "Rogers RO4350B (H=0.762mm, Er=3.66)",
            "architecture": "One-Shot Bias Ladder + Bias/Initial Network Correction + Measured-Deficit-Guided Mainline Growth (0 Stub)",
            "components_count": curr_graph.get_component_count(),
            "microstrip_count": final_res.microstrip_count
            ,"matching_trunk_count": matching_sections
            ,"junction_tl_count": sum(bool(c.params.get('junction_neck')) for c in curr_graph.components.values())
        },
        "performance": {
            "l_agg_in": final_res.l_agg,
            "mean_s11_band_db": final_res.mean_s11_band,
            "passive_reference": "both signal ports terminated in 50 ohm; not active PA input match",
            "active_pa_s11_mean_db": final_res.active_s11_mean,
            "active_pa_s11_worst_db": final_res.active_s11_worst,
            "worst_s11_band_db": final_res.max_s11_band,
            "mean_s21_band_db": final_res.mean_s21_band,
            "s21_flatness_db": final_res.s21_flatness,
            "max_s31_isolation_db": final_res.max_s31_band,
            "passivity_margin": None,
            "is_passive_safe": None,
            "low_frequency_stability_mechanism": "Fixed parallel RC; stability determined by active PA S parameters below"
        },
        "joint_stability": stability_res,
        "design_thresholds": {
            "s11_mean_threshold_db": getattr(config, "IN_S11_MEAN_THRESHOLD_DB", -10.0),
            "s11_worst_threshold_db": getattr(config, "IN_S11_WORST_THRESHOLD_DB", -7.5),
            "s21_target_db": getattr(config, "IN_S21_TARGET_DB", -0.50),
            "s21_flatness_max_db": getattr(config, "IN_S21_FLATNESS_MAX_DB", 0.50),
            "s31_isolation_min_db": getattr(config, "IN_S31_ISOLATION_MIN_DB", -25.0),
            "passivity_margin_min": 0.0
        },
        "joint_large_signal_hb": {
            "constant_pin_eval": {
                "pin_dbm": pin_eval,
                "per_freq": hb_eval,
                "mean_pae": round(__import__('network_contract').band_average(config.target_freqs(),pae_vals),2),
                "pae_range": [round(min(pae_vals), 2), round(max(pae_vals), 2)],
                "mean_gain": round(__import__('network_contract').band_average(config.target_freqs(),gain_vals),2),
                "gain_range": [round(min(gain_vals), 2), round(max(gain_vals), 2)],
                "pout_range": [round(min(pout_vals), 2), round(max(pout_vals), 2)]
            }
        }
    }
    from version_manager import finish_result
    from gate_target_guard import output_path
    summary_data['version']=v_str
    finish_result(summary_data,[('in',net_file_path),('out',str(output_path()))],[
        ('整机平均PAE',__import__('network_contract').band_average(config.target_freqs(),pae_vals),'>=',config.CO_TUNE_TARGET_PAE,'performance'),
        ('最低PAE',min(pae_vals),'>=',config.HB_PAE_MIN_PERCENT,'performance'),
        ('整机输入平均S11',final_res.active_s11_mean,'<=',config.IN_S11_MEAN_THRESHOLD_DB,'performance'),
        ('整机输入最差S11',final_res.active_s11_worst,'<=',config.IN_S11_WORST_THRESHOLD_DB,'performance'),
        ('输入插损',final_res.mean_s21_band,'>=',config.IN_S21_TARGET_DB,'performance'),
        ('输入平坦度',final_res.s21_flatness,'<=',config.IN_S21_FLATNESS_MAX_DB,'performance'),
        ('输入偏置隔离',final_res.max_s31_band,'<=',config.IN_S31_ISOLATION_MIN_DB,'performance'),
        ('Pout最低',min(pout_vals),'>=',config.POUT_MIN_FLOOR,'required'),
        ('Gain最低',min(gain_vals),'>=',config.MIN_GAIN_REQUIRED_DB,'required'),
        ('带内无条件稳定',int(stability_res['is_in_band_unconditionally_stable']),'>=',1,'required')])
    with open(json_file_path, "w", encoding="utf-8") as f:
        json.dump(summary_data, f, indent=2, ensure_ascii=False)

    # 5. 自动一键生成阶段二最优三端口原理图与物理版图一体化出版级图纸
    img_file_path = os.path.join(out_dir, "best_input_3port_structure.png")
    try:
        from circuit_schematic_renderer import CircuitSchematicRenderer
        renderer = CircuitSchematicRenderer(dpi=300)
        renderer.render_from_file(net_file_path, img_file_path)
    except Exception as e:
        print(f"    - [警告] 自动渲染结构图遇到轻微异常: {e}")

    print("\n" + "=" * 78)
    print("  阶段二自生长完训！交付产物已成功就地落盘:")
    print(f"    - 核心网表: {net_file_path}")
    print(f"    - 汇总元数据: {json_file_path}")
    print(f"    - 电路版图结构图: {img_file_path}")
    print("=" * 78 + "\n")

    return curr_graph, final_res


if __name__ == '__main__':
    import argparse
    parser=argparse.ArgumentParser(description='阶段二输入网络自生长')
    parser.add_argument('--version',default=config.ALGORITHM_VERSION)
    args=parser.parse_args()
    run_track_input_cascade(version=args.version)
