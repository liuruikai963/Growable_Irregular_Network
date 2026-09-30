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
LOAD_PULL_DIR = os.path.join(PROJECT_ROOT, "Load_Pull_Engine")

if MY_OPT_DIR not in sys.path:
    sys.path.insert(0, MY_OPT_DIR)
if PROJECT_ROOT not in sys.path:
    sys.path.insert(0, PROJECT_ROOT)

import config  # noqa: E402  (My_Optimizer/config.py)
from common.target_signature import load_and_validate, extract_trajectory  # noqa: E402

TARGET_PATH = os.path.join(CORE_DIR, config.Z_TRAJECTORY_FILE)

RESCAN_COMMANDS = (
    "cd \"%s\"" % LOAD_PULL_DIR,
    "python scan_broadband_loadpull.py    # 粗扫 2 Ω (覆盖 1.8~3.6 GHz 全带)",
    "python refine_loadpull.py            # 二次细化 0.5 Ω (满足 <=1 Ω 铁律)",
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
    return load_and_validate(p, **target_expectations())


def _run_rescan() -> bool:
    print("=" * 78)
    print("[目标守卫] 检测到目标文件与当前工况不符, 自动触发重扫 (粗扫 -> 0.5Ω 细化)")
    print("=" * 78)
    steps = [
        ("scan_broadband_loadpull.py", 3600),
        ("refine_loadpull.py", 3600),
    ]
    if not os.path.isdir(LOAD_PULL_DIR):
        print(f"[目标守卫] 找不到 Load_Pull_Engine 目录: {LOAD_PULL_DIR}")
        return False
    for script, timeout in steps:
        script_path = os.path.join(LOAD_PULL_DIR, script)
        if not os.path.exists(script_path):
            print(f"[目标守卫] 缺少重扫脚本: {script_path}")
            return False
        print(f"[目标守卫] 执行 {script} ...")
        try:
            proc = subprocess.run(
                [sys.executable, script],
                cwd=LOAD_PULL_DIR,
                capture_output=True,
                text=True,
                timeout=timeout,
            )
        except Exception as e:
            print(f"[目标守卫] {script} 执行异常: {e}")
            return False
        if proc.returncode != 0:
            tail = (proc.stdout or "")[-1500:]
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
