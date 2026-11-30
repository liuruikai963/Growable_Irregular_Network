# -*- coding: utf-8 -*-
"""
目标真值前置守卫 (v19 / #74C)

职责: 在任何依赖"目标阻抗轨迹"的算法之前, 强制校验目标文件是否与当前 config 的
工况 (Pin / Vds / Vgs / 器件) 一致、频点是否覆盖目标带两端、网格是否细于 1 Ω。

守卫策略 (AGENTS.md《设计目标真值有效性铁律》第 4/5 条):
  1. 一致       -> 直接复用, 零开销;
  2. 不一致/缺失 -> 自动触发重扫 (粗扫 + 0.5 Ω 二次细化) -> 再校验 -> 继续;
  3. 重扫失败    -> 硬失败并打印可手工执行的重扫命令, 绝不静默沿用旧目标。
"""
import os
import subprocess
import sys
from typing import Any, Dict, List, Optional

CORE_DIR = os.path.dirname(os.path.abspath(__file__))
MY_OPT_DIR = os.path.dirname(CORE_DIR)
PROJECT_ROOT = os.path.dirname(MY_OPT_DIR)
LOAD_PULL_DIR = os.path.join(MY_OPT_DIR, "load_pull")

if MY_OPT_DIR not in sys.path:
    sys.path.insert(0, MY_OPT_DIR)
if PROJECT_ROOT not in sys.path:
    sys.path.insert(0, PROJECT_ROOT)

import config  # noqa: E402  (My_Optimizer/config.py)
import json
import math
from common.target_signature import load_and_validate, extract_trajectory  # noqa: E402

TARGET_PATH = os.path.join(CORE_DIR, config.Z_TRAJECTORY_FILE)

RESCAN_COMMANDS = (
    "cd \"%s\"" % LOAD_PULL_DIR,
    "python generic_loadpull.py    # 粗扫2Ω + 局部0.5Ω细化 (通用自适应引擎)",
)

_cached_trajectory: Optional[List[Dict[str, Any]]] = None


def target_expectations() -> Dict[str, Any]:
    return {
        "expect_pin_dbm": config.PIN_DBM,
        "expect_vds": config.VDS_VOLTAGE,
        "expect_vgs": config.VGS_VOLTAGE,
        "expect_device_model": config.DEVICE_MODEL,
        "expect_band": config.TARGET_BAND,
        "max_grid_step_ohm": config.TARGET_GRID_STEP_MAX_OHM,
    }


def check_target(path: Optional[str] = None):
    """只校验不重扫。返回 (ok, reasons, payload)。"""
    p = path or TARGET_PATH
    ok, reasons, payload = load_and_validate(p, **target_expectations())
    if payload:
        meta = payload.get('metadata',{})
        if meta.get('target_type') != 'load_terminal_region' or meta.get('source_boundary') != source_boundary():
            reasons.append('需要版本28负载区域及一致的理想输入边界')
        if meta.get('freq_list') != list(config.target_freqs()):
            reasons.append('目标频点与配置不一致')
        actual_freqs=[float(p.get('freq_ghz',-1)) for p in payload.get('trajectory',[])]
        if actual_freqs != list(config.target_freqs()):
            reasons.append('负载目标样本频点缺失、重复或顺序不一致')
        if any(not p.get('region') for p in payload.get('trajectory',[])):
            reasons.append('缺少有效负载区域')
        try:
            for point in payload.get('trajectory',[]):
                if point.get('scan_evidence')!=scan_evidence(point['samples_file']):
                    reasons.append('负载扫描样本或范围归档不一致')
        except (OSError,KeyError,ValueError):
            reasons.append('负载原始扫描样本缺失，必须重扫')
    return ok and not reasons, reasons, payload


def scan_evidence(path):
    """Derive actual sampled bounds/steps from complete raw records, never from a region."""
    import hashlib
    from pathlib import Path
    raw=Path(path).read_bytes();samples=json.loads(raw)
    phases={}
    for phase in sorted({s['phase'] for s in samples}):
        points=[s for s in samples if s['phase']==phase]
        axes={}
        for axis in ('r','x'):
            values=sorted({float(s[axis]) for s in points})
            axes[axis]=dict(min=min(values),max=max(values),steps=sorted({round(b-a,9) for a,b in zip(values,values[1:])}))
        phases[phase]=dict(count=len(points),axes=axes,successful=sum(bool(s.get('success')) for s in points))
    return dict(sha256=hashlib.sha256(raw).hexdigest(),phases=phases)


def verified_fine_samples(path, expected_evidence):
    """复用前验证原始样本哈希、完整二维细扫及所有点成功。"""
    evidence=scan_evidence(path)
    if evidence != expected_evidence:
        raise ValueError('扫描样本哈希或范围不一致')
    with open(path,encoding='utf8') as stream:
        samples=json.load(stream)
    fine=[s for s in samples if s.get('phase')=='fine']
    if not fine or any(not s.get('success') for s in fine):
        raise ValueError('细扫样本不完整或存在失败')
    rs=sorted({float(s['r']) for s in fine});xs=sorted({float(s['x']) for s in fine})
    if len(rs)<2 or len(xs)<2 or any(b-a>config.TARGET_GRID_STEP_MAX_OHM+1e-9
            for values in (rs,xs) for a,b in zip(values,values[1:])):
        raise ValueError('细扫网格间隔过大')
    actual={(float(s['r']),float(s['x'])) for s in fine}
    if len(actual)!=len(rs)*len(xs):
        raise ValueError('细扫不是完整二维网格')
    return samples


def source_boundary():
    from ideal_tuner import source_boundary as tuner_boundary
    import hashlib
    from pathlib import Path
    return dict(tuner_boundary(), model_sha256=hashlib.sha256(Path(config.CGH40_LIB_PATH).read_bytes()).hexdigest())


def region_from_samples(samples):
    valid = [s for s in samples if s.get('phase')=='fine' and s.get('success') and
             all(math.isfinite(float(s[k])) for k in ('r','x','pae','pout','gain')) and
             0 < s['pae'] <= 100 and s['pout'] >= config.POUT_MIN_FLOOR and
             s['gain'] >= config.MIN_GAIN_REQUIRED_DB]
    if not valid:
        raise RuntimeError('扫描无满足功率/增益底线的区域；保留样本诊断，不伪造目标或降低门限')
    peak = max(s['pae'] for s in valid)
    return [s for s in valid if s['pae'] >= peak-config.PULL_REGION_PAE_DROP_PP]


def read_explicit_target(path, role):
    """Read an experiment target without starting a solver or refreshing the default target."""
    import hashlib
    from pathlib import Path
    path = Path(path).resolve()
    raw = path.read_bytes()
    if role == 'in':
        from gate_target_guard import check_gate_target_validity
        valid, reasons = check_gate_target_validity(path)
    elif role == 'out':
        valid, reasons, _ = check_target(str(path))
    else:
        raise ValueError(f'无效目标端: {role}')
    if not valid or path.read_bytes() != raw:
        raise ValueError(f'{role} 目标无效或校验期间被修改: {path} {reasons}')
    data = json.loads(raw)
    meta = data['metadata']
    plane = 'Tee11_before_stabilizer' if role == 'in' else 'package_drain'
    if (meta.get('reference_plane') != plane or meta.get('hb_order') != config.HB_ORDER
            or meta.get('grid_step_ohm') != config.PULL_FINE_STEP_OHM):
        raise ValueError(f'{role} 目标参考面、HB 阶数或实际细扫步长不符: {path}')
    for point in data['trajectory']:
        samples = json.loads(Path(point['samples_file']).read_bytes())
        retained = region_from_samples(samples)
        order = lambda sample: (float(sample['r']), float(sample['x']))
        if sorted(point['region'],key=order) != sorted(retained,key=order):
            raise ValueError(f'{role} {point["freq_ghz"]} GHz 合格点与扫描样本/现行门限不符')
    return data, dict(target_path=str(path), target_sha256=hashlib.sha256(raw).hexdigest(),
                      target_reference_plane=plane, target_grid_step_ohm=meta['grid_step_ohm'])


def region_distance(z, region):
    """仅对已验证离散样本求距离，不把未经仿真的包络内部认定为合格。支持 dict 与 [r, x] 两种格式。"""
    gamma = (z-50)/(z+50)
    def _to_complex(s):
        if isinstance(s, dict):
            return complex(float(s['r']), float(s['x']))
        return complex(float(s[0]), float(s[1]))
    return min(abs(gamma-(_to_complex(s)-50)/(_to_complex(s)+50)) for s in region)


def _run_rescan() -> bool:
    print("=" * 78)
    print("[目标守卫] 检测到目标文件与当前工况不符, 自动触发重扫 (通用自适应 Load-Pull 引擎)")
    print("=" * 78)
    steps = [
        ("generic_loadpull.py", 7200),
    ]
    if not os.path.isdir(LOAD_PULL_DIR):
        print(f"[目标守卫] 找不到 load_pull 目录: {LOAD_PULL_DIR}")
        return False
    for script, timeout in steps:
        script_path = os.path.join(LOAD_PULL_DIR, script)
        if not os.path.exists(script_path):
            print(f"[目标守卫] 缺少重扫脚本: {script_path}")
            return False
        print(f"[目标守卫] 执行 {script} ...")
        try:
            proc = subprocess.run(
                [sys.executable, "-u", script],
                cwd=LOAD_PULL_DIR,
                text=True,
                timeout=timeout,
            )
        except Exception as e:
            print(f"[目标守卫] {script} 执行异常: {e}")
            return False
        if proc.returncode != 0:
            tail = "请查看上方实时求解输出和本轮样本日志"
            print(f"[目标守卫] {script} 失败 (code {proc.returncode}), 输出尾部:\n{tail}")
            return False
        print(f"[目标守卫] {script} 完成。")
    return True


def ensure_target(force_rescan: bool = False, verbose: bool = True) -> List[Dict[str, Any]]:
    """
    返回经校验的轨迹点列表。校验不通过时:
      - TARGET_GUARD_AUTORESCAN=True -> 自动重扫后重校验;
      - 仍失败 / 关闭自动重扫 -> 抛 RuntimeError (硬失败), 消息含手工重扫命令。
    结果在进程内缓存, 避免每代重复读盘。
    """
    global _cached_trajectory
    if _cached_trajectory is not None and not force_rescan:
        return _cached_trajectory

    ok, reasons, payload = check_target()
    if ok and not force_rescan:
        if verbose:
            meta = payload.get("metadata", {})
            print(f"[目标守卫] 目标有效: sig={meta.get('signature')} "
                  f"Pin={meta.get('pin_dbm')}dBm grid={meta.get('grid_step_ohm')}Ω "
                  f"freqs={meta.get('freq_list')}")
        _cached_trajectory = extract_trajectory(payload)
        return _cached_trajectory

    if not force_rescan:
        print("[目标守卫] 目标校验未通过:")
        for r in reasons:
            print(f"   - {r}")

    if not config.TARGET_GUARD_AUTORESCAN:
        raise RuntimeError(_hard_fail_message(reasons, "自动重扫已关闭"))

    _run_rescan()

    ok2, reasons2, payload2 = check_target()
    if not ok2:
        raise RuntimeError(_hard_fail_message(reasons2, "自动重扫后仍不合格"))

    meta = payload2.get("metadata", {})
    print(f"[目标守卫] 重扫后目标有效: sig={meta.get('signature')} "
          f"Pin={meta.get('pin_dbm')}dBm grid={meta.get('grid_step_ohm')}Ω "
          f"freqs={meta.get('freq_list')}")
    _cached_trajectory = extract_trajectory(payload2)
    return _cached_trajectory


def _hard_fail_message(reasons: List[str], headline: str) -> str:
    lines = [
        "",
        "=" * 78,
        f"[目标守卫][FATAL] {headline} —— 严禁在此基础上继续综合 (目标错则算法'精确地做错')。",
        "=" * 78,
        "不合格原因:",
    ]
    lines += [f"  - {r}" for r in reasons]
    lines.append("")
    lines.append("请手工执行以下命令重扫目标后重试:")
    lines += [f"  {c}" for c in RESCAN_COMMANDS]
    lines.append("=" * 78)
    return "\n".join(lines)


if __name__ == "__main__":
    ensure_target(force_rescan=True)
