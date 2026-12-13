"""阶段二无源输入生长与阶段三整机评价公用接口。"""
import argparse
import math
import os
import subprocess
import sys
import time
from typing import Any, Dict

MY_OPT_DIR = os.path.dirname(os.path.abspath(__file__))
CORE_DIR = os.path.join(MY_OPT_DIR, "core")
if CORE_DIR not in sys.path:
    sys.path.insert(0, CORE_DIR)
import config
from ads_hb_simulator import ADSHBSimulator
from license_manager import ensure_license


def evaluate_joint_hb(in_net_path,out_net_path,pin_start=None,pin_stop=None,pin_step=None):
    """统一固定可用输入功率下的实际双网 HB，失败不伪装为零指标。"""
    import hashlib
    from pathlib import Path
    key=hashlib.sha256(Path(in_net_path).read_bytes()+Path(out_net_path).read_bytes()+repr((config.PIN_DBM,config.VDS_VOLTAGE,config.VGS_VOLTAGE,config.HB_ORDER)).encode()).hexdigest()[:20]
    runs = Path(os.environ.get('MY_OPT_ADS_WORK_DIR', Path(MY_OPT_DIR)/'runs'))
    sim=ADSHBSimulator(work_dir=str(runs/'joint_hb'/key),pin_start=config.PIN_DBM,pin_stop=config.PIN_DBM,
        pin_step=config.PIN_STEP,hb_order=config.HB_ORDER,clean_temp=False)
    values={}
    for f in config.target_freqs():
        net=sim.build_dual_network_hb_netlist(in_net_path,out_net_path,run_id=f'joint_{f:.6f}',rf_freq_ghz=f)
        result=sim.simulate_netlist(net,run_id=f'joint_{f:.6f}')
        time.sleep(0.02)
        if not result.success or not result.pae_percent:
            raise RuntimeError(f'{f} GHz 双网HB失败: {result.error_msg}')
        pae=float(result.pae_percent[0]);pout=float(result.pout_dbm[0]);pdc=float(result.pdc_w[0])
        pae_acc=(float(result.pae_accepted_percent[0]) if getattr(result,'pae_accepted_percent',None)
                 else 100*(10**((pout-30)/10)-result.pin_accepted_w[0])/pdc)
        values[f]=dict(pae=pae,pout=pout,pdc=pdc,gain=pout-config.PIN_DBM,
            de=100*10**((pout-30)/10)/pdc,pin_sat=config.PIN_DBM,
            pin_accepted_w=result.pin_accepted_w[0],
            pae_available_percent=pae,
            pae_accepted_percent=pae_acc)
        if os.environ.get('MY_OPT_EXPERIMENT_GROUP'):
            print(f'[HB] {f:g} GHz {Path(in_net_path).stem} PAE={pae:.4f}% '
                  f'Pout={pout:.4f} dBm Gain={pout-config.PIN_DBM:.4f} dB', flush=True)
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
    runs = os.environ.get('MY_OPT_ADS_WORK_DIR',os.path.join(MY_OPT_DIR,'runs'))
    work_dir = os.path.join(runs, 'joint_stability_verify',key)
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
    proc = subprocess.run([sim_exe, f"{run_id}.net"], cwd=work_dir, capture_output=True, text=True, env=env, timeout=40)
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


def run_track_input_cascade(version=None, out_dir=None, *, source_target=None, smith_mode=None, calibration_path=None):
    from passive_growth import run_stage
    return run_stage('in',version=version,out_dir=out_dir,target_path=source_target,
                     smith_mode=smith_mode,calibration_path=calibration_path)


if __name__ == '__main__':
    parser=argparse.ArgumentParser(description='输入无源网络生长')
    parser.add_argument('--version',default=config.ALGORITHM_VERSION)
    parser.add_argument('--out-dir',default=None)
    parser.add_argument('--source-target',help='显式指定版本化的输入源牵引 JSON')
    parser.add_argument('--smith-mode',choices=('exhaustive','order_only','verified_pruning'))
    parser.add_argument('--direction-calibration')
    args=parser.parse_args()
    if (args.source_target or args.smith_mode or args.direction_calibration) and not args.out_dir:
        parser.error('对照实验需要 --out-dir 指向独立结果目录')
    run_track_input_cascade(version=args.version,out_dir=args.out_dir,
                            source_target=args.source_target,smith_mode=args.smith_mode,
                            calibration_path=args.direction_calibration)
