# -*- coding: utf-8 -*-
"""
Generic Broadband Load-Pull Engine (通用的宽带负载牵引引擎)

遵循《任意宽频参数驱动泛化铁律》与 Ponytail 极简工程规范：
1. 单一入口：输入任意频段 (f_min, f_max) 与工况参数，全自动完成：
   - 自适应代表频点解析 (严格覆盖频带两端)；
   - 粗扫 (2Ω) + 局部高精细化 (0.5Ω，满足铁律 ≤1Ω 精度要求)；
   - 折中优选准则：Pout >= 40.5 dBm 额定功率保底下最大化 PAE；
   - 内嵌元数据签名，原子化写入 My_Optimizer/core/broadband_zopt_trajectory.json。
"""
import os
import sys
import time
import json
import hashlib
from datetime import datetime
from typing import Dict, List, Optional, Tuple
from concurrent.futures import ThreadPoolExecutor, as_completed

LOAD_PULL_DIR = os.path.dirname(os.path.abspath(__file__))
MY_OPT_DIR = os.path.dirname(LOAD_PULL_DIR)
CORE_DIR = os.path.join(MY_OPT_DIR, "core")
PROJECT_ROOT = os.path.dirname(MY_OPT_DIR)
for p in (MY_OPT_DIR, CORE_DIR, PROJECT_ROOT):
    if p not in sys.path:
        sys.path.insert(0, p)

import config
from license_manager import ensure_license,ADSLicenseError
from common.target_signature import build_metadata, validate_payload
from ads_loadpull_simulator import ADSLoadPullSimulator, LoadPullPointResult

if sys.stdout:
    try:
        sys.stdout.reconfigure(encoding='utf-8', errors='replace')
    except Exception:
        pass


def derive_freq_points(target_band: Tuple[float, float], n_points: int = 5) -> List[float]:
    """严格覆盖频段两端的等间隔代表频点"""
    f_min, f_max = float(target_band[0]), float(target_band[1])
    span = f_max - f_min
    if n_points <= 2:
        return [round(f_min, 4), round(f_max, 4)]
    step = span / (n_points - 1)
    return [round(f_min + i * step, 4) for i in range(n_points)]


def _frange(start: float, stop: float, step: float) -> List[float]:
    n = int(round((stop - start) / step))
    return [round(start + i * step, 4) for i in range(n + 1)]


def select_best_impedance(
    valid_res: List[LoadPullPointResult],
    p_out_min_floor: float = 40.0,
) -> LoadPullPointResult:
    """At the same configured available Pin, rank feasible points by efficiency/power."""
    qualified = [r for r in valid_res if r.pout_at_anchor_pout >= p_out_min_floor]
    candidates = qualified if qualified else valid_res

    def _score(r: LoadPullPointResult) -> float:
        m_pae = r.pae_at_anchor_pout
        m_pout = r.pout_at_anchor_pout
        alpha = 0.5 if m_pout >= p_out_min_floor else 8.0
        return m_pae + alpha * (m_pout - p_out_min_floor)

    best = max(candidates, key=_score)
    return best


def run_generic_loadpull(
    target_band: Optional[Tuple[float, float]] = None,
    pin_dbm: Optional[float] = None,
    p_out_min_floor: Optional[float] = None,
    do_refine: bool = True,
    refine_step: float = 0.5,
    output_dest: Optional[str] = None
) -> List[Dict]:
    """执行通用的全自动 Load-Pull 求解与轨迹提取"""
    band = target_band if target_band is not None else getattr(config, "TARGET_BAND", (1.8, 3.6))
    pin = pin_dbm if pin_dbm is not None else getattr(config, "PIN_DBM", 30.0)
    # 额定输出功率底线：优先读 config，默认 40.0 dBm（10W 额定线）
    floor = p_out_min_floor if p_out_min_floor is not None else getattr(config, "POUT_MIN_FLOOR", 40.0)
    freq_points = list(config.target_freqs())
    if tuple(band)!=tuple(config.TARGET_BAND) or float(pin)!=float(config.PIN_DBM):
        raise ValueError('Load-pull band and Pin must match config and its shared source characterization')
    if not do_refine or not 0 < refine_step <= config.TARGET_GRID_STEP_MAX_OHM:
        raise ValueError('Load-pull target requires a fine scan within configured grid precision')

    print("=" * 78)
    print(f"  Generic Load-Pull Engine -- {band[0]:.2f} ~ {band[1]:.2f} GHz (v21)")
    print(f"  工况: Pin={pin:.1f} dBm, Vds={config.VDS_VOLTAGE}V, Vgs={config.VGS_VOLTAGE}V ({config.DEVICE_MODEL})")
    print(f"  频点: {freq_points} GHz (共 {len(freq_points)} 点)")
    print(f"  优选策略: 固定 Pin={pin:.1f} dBm，Pout >= {floor:.1f} dBm，保留近优效率区域")
    print("=" * 78)

    ensure_license()
    simulator = ADSLoadPullSimulator()
    max_workers = getattr(config, "MAX_WORKERS", 8)

    # 1. 粗扫网格 (步进 2.0 Ω)
    r_coarse = _frange(6.0, 32.0, 2.0)
    x_coarse = _frange(-10.0, 22.0, 2.0)

    from target_guard import region_from_samples, source_boundary
    boundary = source_boundary()  # complete characterization before starting concurrent pull calls
    def point_boundary(value, freq):
        result=dict(value,seed_conditions={k:v for k,v in value['seed_conditions'].items() if k!='freq_list'},
                    source_fundamental_ohm=[p for p in value['source_fundamental_ohm'] if abs(p[0]-freq)<1e-7])
        if len(result['source_fundamental_ohm'])!=1:
            raise ValueError('指定频点缺少唯一源终端')
        return result
    previous=None
    previous_path=output_dest or os.path.join(MY_OPT_DIR,'core',config.Z_TRAJECTORY_FILE)
    try:
        with open(previous_path,encoding='utf8') as handle: old=json.load(handle)
        valid,_=validate_payload(old,config.PIN_DBM,config.VDS_VOLTAGE,config.VGS_VOLTAGE,
                                 config.DEVICE_MODEL,None,config.TARGET_GRID_STEP_MAX_OHM)
        meta=old['metadata']
        if valid and meta.get('target_type')=='load_terminal_region' and meta.get('reference_plane')=='package_drain' and meta.get('hb_order')==config.HB_ORDER:
            previous=old
    except (OSError,ValueError,TypeError,KeyError):
        pass
    final_trajectory: List[Dict] = []
    total_start = time.time()
    solver_calls = 0
    grid_step_actual = refine_step
    os.makedirs(os.path.join(LOAD_PULL_DIR,'runs'), exist_ok=True)

    for f_idx, f_ghz in enumerate(freq_points):
        f_start = time.time()
        per_freq_boundary = point_boundary(boundary,f_ghz)
        conditions = dict(freq_ghz=f_ghz, source_boundary=per_freq_boundary,
            device_model=config.DEVICE_MODEL, vds=config.VDS_VOLTAGE, vgs=config.VGS_VOLTAGE,
            pin_dbm=pin, hb_order=config.HB_ORDER, fine_step=refine_step,
            coarse_r=r_coarse, coarse_x=x_coarse, fine_radius=3.0, version='load_pull_v33_point_1')
        cache_signature=hashlib.sha256(json.dumps(conditions,sort_keys=True).encode()).hexdigest()
        sample_path=os.path.join(LOAD_PULL_DIR,'runs',f'load_{cache_signature}_samples.json')
        cache_path=os.path.join(LOAD_PULL_DIR,'runs',f'load_{cache_signature}_target.json')
        if previous is not None:
            try:
                from target_guard import scan_evidence,verified_fine_samples
                old_meta=previous['metadata']
                matches=[p for p in previous['trajectory'] if abs(float(p['freq_ghz'])-f_ghz)<1e-7]
                if len(matches)==1 and point_boundary(old_meta['source_boundary'],f_ghz)==per_freq_boundary:
                    old_point=matches[0]; evidence=scan_evidence(old_point['samples_file'])
                    if evidence==old_point['scan_evidence']:
                        old_samples=verified_fine_samples(old_point['samples_file'],evidence)
                        region=region_from_samples(old_samples); preferred=max(region,key=lambda p:p['pae'])
                        final_trajectory.append(dict(region=region,samples_file=old_point['samples_file'],
                            scan_evidence=evidence,freq_ghz=f_ghz,r_opt=round(preferred['r'],2),
                            x_opt=round(preferred['x'],2),pae_percent=round(preferred['pae'],2),
                            pout_dbm=round(preferred['pout'],2),pdc_watts=round(preferred['pdc'],2),
                            cache_source=previous_path))
                        print(f'[load-pull] {f_ghz:.6f} GHz 复用已验证历史目标',flush=True)
                        continue
            except (OSError,ValueError,KeyError,TypeError,RuntimeError):
                pass
        if os.path.isfile(cache_path):
            try:
                from target_guard import scan_evidence,verified_fine_samples
                with open(cache_path,encoding='utf8') as handle: cached=json.load(handle)
                if cached['conditions'] != conditions or cached['scan_evidence'] != scan_evidence(sample_path):
                    raise ValueError('牵引缓存签名或原始样本不一致')
                cached_samples=verified_fine_samples(sample_path,cached['scan_evidence'])
                region=region_from_samples(cached_samples)
                preferred=max(region,key=lambda point:point['pae'])
                final_trajectory.append(dict(region=region,samples_file=sample_path,
                    scan_evidence=cached['scan_evidence'],freq_ghz=f_ghz,
                    r_opt=round(preferred['r'],2),x_opt=round(preferred['x'],2),
                    pae_percent=round(preferred['pae'],2),pout_dbm=round(preferred['pout'],2),
                    pdc_watts=round(preferred['pdc'],2), cache_source=cache_path))
                print(f'[load-pull] {f_ghz:.6f} GHz 复用已验证扫描 {cache_path}',flush=True)
                continue
            except (OSError, ValueError, KeyError, TypeError, RuntimeError) as exc:
                print(f'[load-pull] {f_ghz:.6f} GHz 缓存不可用，重新扫描: {exc}',flush=True)
        def stop_failed(results, phase, message, error=None):
            records = [dict(phase=phase,r=r.r_load,x=r.x_load,success=r.success,error=r.error_msg,
                pae=r.pae_at_anchor_pout,pout=r.pout_at_anchor_pout,
                gain=r.pout_at_anchor_pout-config.PIN_DBM,pdc=r.pdc_at_anchor_pout) for r in results]
            prior = samples if phase=='fine' else []
            with open(sample_path,'w',encoding='utf8') as handle:
                json.dump(prior+records,handle,ensure_ascii=False,indent=2)
            if error is not None: raise error
            raise RuntimeError(f'{f_ghz} GHz ADS失败，扫描暂停；样本 {sample_path}: {message}')
        print(f"\n[{f_idx+1}/{len(freq_points)}] 粗扫频点 f0 = {f_ghz:.2f} GHz ...")

        grid_pts = [(r, x, idx) for idx, (r, x) in enumerate([(r, x) for r in r_coarse for x in x_coarse])]
        results = []
        with ThreadPoolExecutor(max_workers=max_workers) as executor:
            fut_map = {executor.submit(simulator.simulate_point, r, x, i, f0_ghz=f_ghz): (r, x) for (r, x, i) in grid_pts}
            for fut in as_completed(fut_map):
                try:
                    result=fut.result()
                except Exception as exc:
                    for pending in fut_map: pending.cancel()
                    r,x=fut_map[fut]
                    results.append(LoadPullPointResult(r_load=r,x_load=x,success=False,error_msg=str(exc)))
                    stop_failed(results,'coarse',str(exc),exc)
                results.append(result)
                if not result.success:
                    for pending in fut_map: pending.cancel()
                    stop_failed(results,'coarse',result.error_msg)

        valid_res = [r for r in results if r.success and r.pae_at_anchor_pout > 0]
        solver_calls += len(results)
        if not valid_res:
            raise RuntimeError(f"频点 {f_ghz:.2f} GHz 粗扫无任何收敛有效点")

        best_coarse = select_best_impedance(valid_res, p_out_min_floor=floor)
        print(f"   -> 粗扫最优: ({best_coarse.r_load:.1f} + j{best_coarse.x_load:.1f}) Ω | PAE={best_coarse.pae_at_anchor_pout:.2f}% | Pout={best_coarse.pout_at_anchor_pout:.2f} dBm")

        samples = [dict(phase="coarse",r=r.r_load, x=r.x_load, success=r.success, error=r.error_msg,
            pae=r.pae_at_anchor_pout, pout=r.pout_at_anchor_pout,
            gain=r.pout_at_anchor_pout-config.PIN_DBM, pdc=r.pdc_at_anchor_pout) for r in results]
        # 2. 局部 0.5 Ω 高精二次细化 (若启用)
        best_pt = best_coarse
        grid_step_actual = 2.0
        if do_refine:
            print(f"   -> 启动局部 ±3.0 Ω 高精细化 (步进 {refine_step} Ω) ...")
            r_refine = _frange(best_coarse.r_load - 3.0, best_coarse.r_load + 3.0, refine_step)
            x_refine = _frange(best_coarse.x_load - 3.0, best_coarse.x_load + 3.0, refine_step)
            ref_pts = [(r, x, idx) for idx, (r, x) in enumerate([(r, x) for r in r_refine for x in x_refine])]

            ref_results = []
            with ThreadPoolExecutor(max_workers=max_workers) as executor:
                fut_map = {executor.submit(simulator.simulate_point, r, x, i, f0_ghz=f_ghz): (r, x) for (r, x, i) in ref_pts}
                for fut in as_completed(fut_map):
                    try:
                        result=fut.result()
                    except Exception as exc:
                        for pending in fut_map: pending.cancel()
                        r,x=fut_map[fut]
                        ref_results.append(LoadPullPointResult(r_load=r,x_load=x,success=False,error_msg=str(exc)))
                        stop_failed(ref_results,'fine',str(exc),exc)
                    ref_results.append(result)
                    if not result.success:
                        for pending in fut_map: pending.cancel()
                        stop_failed(ref_results,'fine',result.error_msg)

            samples.extend(dict(phase="fine",r=r.r_load, x=r.x_load, success=r.success, error=r.error_msg,
                pae=r.pae_at_anchor_pout, pout=r.pout_at_anchor_pout, gain=r.pout_at_anchor_pout-config.PIN_DBM,
                pdc=r.pdc_at_anchor_pout) for r in ref_results)
            solver_calls += len(ref_results)
            valid_ref = [r for r in ref_results if r.success and r.pae_at_anchor_pout > 0]
            if valid_ref:
                best_pt = select_best_impedance(valid_ref, p_out_min_floor=floor)
                grid_step_actual = refine_step

        f_cost = time.time() - f_start
        print(f"   ✓ 最终收敛: Z_opt = ({best_pt.r_load:.2f} + j{best_pt.x_load:.2f}) Ω | PAE={best_pt.pae_at_anchor_pout:.2f}% | Pout={best_pt.pout_at_anchor_pout:.2f} dBm (耗时 {f_cost:.1f}s)")

        with open(sample_path,"w",encoding="utf8") as handle:
            json.dump(samples,handle,ensure_ascii=False,indent=2)
        region = region_from_samples(samples)
        from target_guard import scan_evidence
        with open(cache_path,'w',encoding='utf8') as handle:
            json.dump(dict(conditions=conditions,scan_evidence=scan_evidence(sample_path)),handle,ensure_ascii=False,indent=2)
        preferred = max(region,key=lambda point:point['pae'])
        final_trajectory.append({
            "region": region, "samples_file": sample_path,
            "scan_evidence": __import__('target_guard').scan_evidence(sample_path),
            "freq_ghz": f_ghz,
            "r_opt": round(preferred['r'], 2),
            "x_opt": round(preferred['x'], 2),
            "z_opt_str": f"{preferred['r']:.2f} + j{preferred['x']:.2f} Ohm",
            "pae_percent": round(preferred['pae'], 2),
            "pout_dbm": round(preferred['pout'], 2),
            "pdc_watts": round(preferred['pdc'], 2),
        })

    # 3. 构造内嵌元数据签名
    meta = build_metadata(
        pin_dbm=pin,
        vds=config.VDS_VOLTAGE,
        vgs=config.VGS_VOLTAGE,
        device_model=config.DEVICE_MODEL,
        freq_list=freq_points,
        grid_step_ohm=grid_step_actual,
        scan_time=datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
        generating_script="generic_loadpull.py",
        band=band,
    )

    meta.update(target_type="load_terminal_region", reference_plane="package_drain",
        source_boundary=boundary, hb_order=config.HB_ORDER,
        region_definition="qualified_samples_within_pae_drop", pae_drop_pp=config.PULL_REGION_PAE_DROP_PP,
        hb_solver_calls=solver_calls, scan_elapsed_sec=time.time()-total_start)
    out_obj = {
        "metadata": meta,
        "trajectory": final_trajectory
    }

    # 4. 写入目标路径 (默认写入 My_Optimizer/core/broadband_zopt_trajectory.json)
    dest = output_dest if output_dest else os.path.join(MY_OPT_DIR, "core", getattr(config, "Z_TRAJECTORY_FILE", "broadband_zopt_trajectory.json"))
    os.makedirs(os.path.dirname(dest), exist_ok=True)
    with open(dest, "w", encoding="utf-8") as f:
        json.dump(out_obj, f, indent=2, ensure_ascii=False)
    print(f"\n✓ 成功写入主算法目标轨迹: {dest}")

    # 同时在 load_pull 目录下留存一份副本
    local_copy = os.path.join(LOAD_PULL_DIR, "broadband_zopt_trajectory.json")
    with open(local_copy, "w", encoding="utf-8") as f:
        json.dump(out_obj, f, indent=2, ensure_ascii=False)

    print(f"[Done] 全频带扫描完毕，总耗时 {time.time() - total_start:.1f}s")
    return final_trajectory


if __name__ == "__main__":
    run_generic_loadpull()
