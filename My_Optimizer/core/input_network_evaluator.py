# -*- coding: utf-8 -*-
"""
Input Matching Network Evaluator (输入匹配网络综合评估器 · 版本二十一)
严格对标 IEEE 顶刊规范、Bode-Fano 变比极限与导师 EFJ3 工程实测黄金参数

物理使命:
1. 评估源–栅–偏置三端口输入匹配网络 (S11 源反射, S21 主通路传输与平坦度, S31 偏置射频隔离, Rollett K 因子绝对稳定);
2. 纯微带与物理安全定桩 (C_block_in + R_stab//C_stab + C_bypass_gate) 全程闭环仿真;
3. 归一化综合损失函数 L_agg,in 严格实现无量纲惩罚与充足区微调机制。
"""

import os
import sys
import json
import math
from dataclasses import dataclass, field
from pathlib import Path
from typing import Optional, List, Dict, Tuple

MY_OPT_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
CORE_DIR = os.path.dirname(os.path.abspath(__file__))
for p in (MY_OPT_DIR, CORE_DIR):
    if p not in sys.path:
        sys.path.insert(0, p)

import config
from ads_simulator import ADSSimulator, SimulationResult
from circuit_graph import CircuitGraph

if sys.stdout:
    try:
        sys.stdout.reconfigure(encoding='utf-8', errors='replace')
    except Exception:
        pass


@dataclass
class InputNetworkResult:
    """输入匹配网络三端口综合评估结果"""
    success: bool
    sp_result: Optional[SimulationResult] = None
    l_agg: float = 999.0                  # 归一化综合总损失 L_agg,in (越小越优)
    l_refl: float = 0.0                   # 反射损失
    l_trans: float = 0.0                  # 传输插损损失
    l_flat: float = 0.0                   # 增益平坦度损失
    l_iso: float = 0.0                    # 偏置隔离损失
    l_stab: float = 0.0                   # 稳定性惩罚
    constraint_violation: float = 0.0     # 几何工艺违规 CV
    mean_s11_band: float = 0.0            # 带内平均 S11 (dB)
    max_s11_band: float = 0.0             # 带内最劣 S11 (dB)
    mean_s21_band: float = 0.0            # 带内平均 S21 (dB)
    s21_flatness: float = 0.0             # 带内 S21 峰峰值起伏跨度 (dB)
    max_s31_band: float = 0.0             # 带内偏置端口最大泄漏 S31 (dB)
    active_s11_mean: float = 0.0
    active_s11_worst: float = 0.0
    k_min_band: float = 1.0               # 带内 Rollett K 因子最小值
    microstrip_count: int = 0             # 活跃微带数量
    error_msg: str = ""


def is_input_graph_geometrically_valid(graph: CircuitGraph) -> Tuple[bool, str]:
    """
    输入微带网络 DRC 几何工艺规则校验 (修改点 #36: 统一由 config 参数化驱动 · 拒斥硬编码)
    """
    from board_geometry import validate_geometry
    try:
        validate_geometry(graph,'in')
    except ValueError as exc:
        return False,str(exc)
    return True, "几何合法"


class InputNetworkEvaluator:
    """完整输入网的区域误差诊断与实际双网 HB 评价。"""
    def __init__(self,clean_temp=True):
        from gate_target_guard import extract_gate_z_trajectory, output_path
        from ads_hb_simulator import ADSHBSimulator
        self.target=extract_gate_z_trajectory(verbose=False)
        from ideal_tuner import REFERENCE_PLANE
        if self.target['metadata'].get('reference_plane')!=REFERENCE_PLANE:
            raise ValueError('source-pull参考面与输入综合不一致')
        self.output_path=output_path()
        self._eval_cache={}
        self.history=[]
        self.target_band=config.TARGET_BAND
        self.z_gate_center=50+0j
        freqs=config.target_freqs()
        self.sp_simulator=ADSSimulator(ads_root=config.ADS_ROOT,f_start_ghz=freqs[0],f_stop_ghz=freqs[-1],
            f_step_ghz=(freqs[-1]-freqs[0])/(len(freqs)-1),target_band=config.TARGET_BAND,
            z_port1=50,z_port2=50,clean_temp=clean_temp)
        self.hb=ADSHBSimulator(ads_root=config.ADS_ROOT,cgh40_lib_path=config.CGH40_LIB_PATH,
            vds=config.VDS_VOLTAGE,vgs=config.VGS_VOLTAGE,clean_temp=False)
        # 候选优劣在整组HB后才知道；阶段二保留每个候选的原始HB证据。

    def evaluate(self,graph,run_id='in_eval'):
        from ads_translator import ADSNetlistTranslator
        from network_contract import validate_graph_junctions, band_average
        count=sum(c.comp_type=='TL' for c in graph.components.values())
        valid,msg=is_input_graph_geometrically_valid(graph)
        if not valid: return InputNetworkResult(False,error_msg=msg,microstrip_count=count)
        try:
            validate_graph_junctions(graph)
        except ValueError as exc:
            return InputNetworkResult(False,error_msg=str(exc),microstrip_count=count)
        import copy
        from network_contract import evaluation_key,evaluation_record,hb_metrics,hb_objective,source_region_response
        import hashlib
        if hashlib.sha256(self.output_path.read_bytes()).hexdigest()!=self.target['metadata']['output_sha256']:
            raise ValueError('阶段二输出网改变，source-pull目标失效，暂停')
        context=self.output_path.read_text(encoding='utf8')+repr(self.target)
        key=evaluation_key(graph,'in',context)
        if key in self._eval_cache:
            cached=copy.deepcopy(self._eval_cache[key]);cached.hb_solver_calls=0
            return cached
        sp=self.sp_simulator.simulate(graph,run_id)
        if not sp.success:
            raise RuntimeError(f'{run_id}: ADS S参数失败，暂停: {sp.error_msg}')
        path=os.path.join(self.hb.work_dir,run_id+'_input.net')
        with open(path,'w',encoding='utf8') as handle:
            handle.write(ADSNetlistTranslator().generate_sparam_netlist(graph))
        paes=[];pouts=[];gains=[];points={};hb_runs=[]
        for i,freq in enumerate(config.target_freqs()):
            run=f'{run_id}_hb_{i}'
            hb_runs.append({suffix:str(Path(self.hb.work_dir,run+suffix))
                            for suffix in ('.net','.ds','.log','.stdout.txt','.stderr.txt')})
            net=self.hb.build_dual_network_hb_netlist(path,str(self.output_path),run,rf_freq_ghz=freq)
            result=self.hb.simulate_netlist(net,run)
            if not result.success:
                raise RuntimeError(f'{run}: ADS/HB失败，暂停: {result.error_msg}')
            paes.append(result.pae_at_33);pouts.append(result.pout_at_33);gains.append(result.gain_at_33)
            points[freq]=dict(pae=result.pae_at_33,pout=result.pout_at_33,pdc=result.pdc_at_33,
                gain=result.gain_at_33,pin_accepted_w=result.pin_accepted_w[0],pin_dbm=result.selected_pin,
                de=100*10**((result.pout_at_33-30)/10)/result.pdc_at_33,
                pae_available_percent=100*(10**((result.pout_at_33-30)/10)-10**((config.PIN_DBM-30)/10))/result.pdc_at_33)
        mean=band_average(config.target_freqs(),paes)
        from pipeline_stage2_input import evaluate_joint_stability
        freqs=config.target_freqs()
        active=evaluate_joint_stability(path,str(self.output_path),freqs[0],freqs[-1],(freqs[-1]-freqs[0])/(len(freqs)-1))
        active_s11=[20*math.log10(max(p['s11_mag'],1e-15)) for p in active['points']]
        active_mean=band_average(freqs,active_s11);active_worst=max(active_s11)
        metrics=hb_metrics(points,stability=active,s11_worst=active_worst,isolation={'in':sp.max_s31_band})
        objective=hb_objective(metrics)
        iso=max(0,sp.max_s31_band-config.IN_S31_ISOLATION_MIN_DB)
        answer=InputNetworkResult(True,sp_result=sp,l_agg=objective['loss'],l_iso=iso,
            constraint_violation=sum(objective['gaps']),
            mean_s11_band=sp.mean_s11_band,max_s11_band=sp.max_s11_band,
            mean_s21_band=sp.mean_s21_band,s21_flatness=sp.s21_flatness_band,
            max_s31_band=sp.max_s31_band,k_min_band=active['in_band_k_min'],microstrip_count=count,
            active_s11_mean=active_mean,active_s11_worst=active_worst,l_stab=metrics['stability_gap'])
        answer.hb_solver_calls=len(freqs)
        answer.joint_stability=active
        answer.hb_metrics=metrics
        answer.evaluation_key=key;answer.cache_context=context
        # Same source plane as SRFT/source-pull; this diagnostic is not an HB veto.
        source_sim=ADSSimulator(ads_root=config.ADS_ROOT,f_start_ghz=freqs[0],f_stop_ghz=freqs[-1],
            f_step_ghz=(freqs[-1]-freqs[0])/(len(freqs)-1),target_band=config.TARGET_BAND,
            z_port1=50,z_port2=50,clean_temp=True)
        source_sim.translator.bias_rf_short=True
        answer.source_region=source_region_response(graph,self.target['trajectory'],
            lambda model:source_sim.simulate(model,run_id=run_id+'_source_plane'))
        self._eval_cache[key]=copy.deepcopy(answer)
        record=evaluation_record(graph,answer,'in')
        record.update(run_id=run_id,source_region=answer.source_region,hb_runs=hb_runs)
        self.history.append(record)
        print(f"  [整机HB] {run_id} TL={count} 平均PAE={metrics['pae_mean']:.3f}% "
              f"最低PAE={metrics['pae_min']:.3f}% 最低Pout={metrics['pout_min']:.3f}dBm "
              f"实际S11最差={active_worst:.3f}dB 源区域误差={answer.source_region['max_distance']:.6g}",flush=True)
        return answer
