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
        self.output_path=output_path()
        self.target_band=config.TARGET_BAND
        self.z_gate_center=50+0j
        freqs=config.target_freqs()
        self.sp_simulator=ADSSimulator(ads_root=config.ADS_ROOT,f_start_ghz=freqs[0],f_stop_ghz=freqs[-1],
            f_step_ghz=(freqs[-1]-freqs[0])/(len(freqs)-1),target_band=config.TARGET_BAND,
            z_port1=50,z_port2=50,clean_temp=clean_temp)
        self.hb=ADSHBSimulator(ads_root=config.ADS_ROOT,cgh40_lib_path=config.CGH40_LIB_PATH,
            vds=config.VDS_VOLTAGE,vgs=config.VGS_VOLTAGE,clean_temp=clean_temp)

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
        sp=self.sp_simulator.simulate(graph,run_id)
        if not sp.success:
            raise RuntimeError(f'{run_id}: ADS S参数失败，暂停: {sp.error_msg}')
        path=os.path.join(self.hb.work_dir,run_id+'_input.net')
        with open(path,'w',encoding='utf8') as handle:
            handle.write(ADSNetlistTranslator().generate_sparam_netlist(graph))
        paes=[];pouts=[];gains=[]
        for i,freq in enumerate(config.target_freqs()):
            run=f'{run_id}_hb_{i}'
            net=self.hb.build_dual_network_hb_netlist(path,str(self.output_path),run,rf_freq_ghz=freq)
            result=self.hb.simulate_netlist(net,run)
            if not result.success:
                raise RuntimeError(f'{run}: ADS/HB失败，暂停: {result.error_msg}')
            paes.append(result.pae_at_33);pouts.append(result.pout_at_33);gains.append(result.gain_at_33)
        mean=band_average(config.target_freqs(),paes)
        from pipeline_stage2_input import evaluate_joint_stability
        freqs=config.target_freqs()
        active=evaluate_joint_stability(path,str(self.output_path),freqs[0],freqs[-1],(freqs[-1]-freqs[0])/(len(freqs)-1))
        active_s11=[20*math.log10(max(p['s11_mag'],1e-15)) for p in active['points']]
        active_mean=band_average(freqs,active_s11);active_worst=max(active_s11)
        iso=max(0,sp.max_s31_band-config.IN_S31_ISOLATION_MIN_DB)
        cv=max(0,config.IN_HB_POUT_FLOOR_DBM-min(pouts))+max(0,config.IN_HB_GAIN_FLOOR_DB-min(gains))
        refl=max(0,active_mean-config.IN_S11_MEAN_THRESHOLD_DB)/config.IN_SCALE_S11_MEAN
        refl+=config.IN_WEIGHT_REFL_WORST*max(0,active_worst-config.IN_S11_WORST_THRESHOLD_DB)/config.IN_SCALE_S11_WORST
        trans=max(0,config.IN_S21_TARGET_DB-sp.mean_s21_band)/config.IN_SCALE_S21_TRANS
        flat=max(0,sp.s21_flatness_band-config.IN_S21_FLATNESS_MAX_DB)/config.IN_SCALE_S21_FLAT
        loss=-mean/100 + 5*cv + refl+config.IN_WEIGHT_TRANS*trans+config.IN_WEIGHT_FLAT*flat
        loss+=config.IN_WEIGHT_ISO*iso/config.IN_SCALE_S31_ISO+count*1e-4
        loss+=max(0,config.IN_HB_GAIN_TARGET_DB-band_average(freqs,gains))/config.IN_HB_GAIN_TARGET_DB
        loss+=max(0,max(gains)-min(gains)-config.IN_HB_GAIN_FLATNESS_MAX_DB)/config.IN_HB_GAIN_FLATNESS_MAX_DB
        stab=max(0,1-active['in_band_k_min'])+max(0,-active['in_band_b1_min'])
        if not active['is_in_band_unconditionally_stable']: stab=max(stab,config.HB_TUNE_MIN_IMPROVEMENT)
        loss+=config.IN_WEIGHT_STAB*stab
        answer=InputNetworkResult(True,sp_result=sp,l_agg=loss,l_iso=iso,constraint_violation=cv,
            mean_s11_band=sp.mean_s11_band,max_s11_band=sp.max_s11_band,
            mean_s21_band=sp.mean_s21_band,s21_flatness=sp.s21_flatness_band,
            max_s31_band=sp.max_s31_band,k_min_band=active['in_band_k_min'],microstrip_count=count,
            active_s11_mean=active_mean,active_s11_worst=active_worst,l_stab=stab)
        # 这里不把无源S参数的裕度冒称有源PA的Rollett K；整机稳定性由阶段三实际SS验证。
        answer.l_refl,answer.l_trans,answer.l_flat=refl,trans,flat
        answer.joint_stability=active
        answer.hb_metrics={'pae_mean':mean,'pae_min':min(paes),'pout_min':min(pouts),'gain_min':min(gains)}
        return answer
