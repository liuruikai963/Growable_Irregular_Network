# -*- coding: utf-8 -*-
"""
设计目标真值契约 (v19 / #74C)

铁律依据: AGENTS.md《设计目标真值有效性铁律》
  - 第 1 条 覆盖完整性: 目标频点必须完整覆盖 TARGET_BAND 两端, 严禁端点钳位/外推;
  - 第 2 条 工况一致性: 驱动功率/偏置/器件模型必须与当前 config 完全一致;
  - 第 3 条 网格精度: 单频点网格步进不得大于 1 Ω;
  - 第 4 条 元数据契约: 目标文件必须内嵌元数据, 读取方必须先校验, 缺失或不符即必须重扫;
  - 第 5 条 变更联动: 任一工况变更后必须重扫。

本模块是"目标文件 ↔ 算法"之间的唯一契约实现, 生产者 (My_Optimizer/load_pull) 与
消费者 (My_Optimizer) 共用同一份签名算法, 杜绝两侧契约漂移。
"""
import hashlib
import json
import os
from typing import Any, Dict, List, Optional, Sequence, Tuple

MAX_GRID_STEP_OHM = 1.0
BAND_EDGE_TOL_GHZ = 1e-6

REQUIRED_METADATA_FIELDS = (
    "pin_dbm",
    "vds",
    "vgs",
    "device_model",
    "freq_list",
    "grid_step_ohm",
    "scan_time",
    "generating_script",
)


def compute_signature(
    pin_dbm: float,
    vds: float,
    vgs: float,
    device_model: str,
    freq_list: Sequence[float],
    band: Optional[Sequence[float]] = None,
) -> str:
    """由工况与频点集合计算目标签名 (确定性, 与浮点书写格式无关)。"""
    freqs = ",".join(f"{float(f):.4f}" for f in sorted(float(x) for x in freq_list))
    band_s = "" if band is None else f"{float(band[0]):.4f}-{float(band[1]):.4f}"
    raw = (
        f"pin={float(pin_dbm):.4f}|vds={float(vds):.4f}|vgs={float(vgs):.4f}"
        f"|dev={device_model}|freqs={freqs}|band={band_s}"
    )
    return hashlib.sha1(raw.encode("utf-8")).hexdigest()[:16]


def build_metadata(
    pin_dbm: float,
    vds: float,
    vgs: float,
    device_model: str,
    freq_list: Sequence[float],
    grid_step_ohm: float,
    scan_time: str,
    generating_script: str,
    band: Optional[Sequence[float]] = None,
) -> Dict[str, Any]:
    """生产者侧: 构造内嵌元数据 (含签名)。"""
    return {
        "pin_dbm": float(pin_dbm),
        "vds": float(vds),
        "vgs": float(vgs),
        "device_model": device_model,
        "freq_list": [float(f) for f in freq_list],
        "grid_step_ohm": float(grid_step_ohm),
        "scan_time": scan_time,
        "generating_script": generating_script,
        "band": None if band is None else [float(band[0]), float(band[1])],
        "signature": compute_signature(pin_dbm, vds, vgs, device_model, freq_list, band),
    }


def validate_payload(
    payload: Any,
    expect_pin_dbm: float,
    expect_vds: float,
    expect_vgs: float,
    expect_device_model: str,
    expect_band: Optional[Sequence[float]] = None,
    max_grid_step_ohm: float = MAX_GRID_STEP_OHM,
) -> Tuple[bool, List[str]]:
    """
    消费者侧: 校验目标文件载荷。返回 (是否有效, 失效原因列表)。
    任何一条不满足即视为目标作废 —— 严禁静默沿用。
    """
    reasons: List[str] = []

    if not isinstance(payload, dict):
        return False, ["目标文件根节点不是对象 (期望 {metadata, trajectory})"]

    meta = payload.get("metadata")
    traj = payload.get("trajectory")
    if not isinstance(meta, dict):
        return False, ["缺少 metadata 段"]
    if not isinstance(traj, list) or not traj:
        return False, ["trajectory 为空 (无任何实测最优阻抗点)"]

    missing = [f for f in REQUIRED_METADATA_FIELDS if f not in meta]
    if missing:
        reasons.append(f"metadata 缺失字段: {missing}")
        return False, reasons

    if "signature" not in meta:
        reasons.append("metadata 缺少 signature 字段 (无法追溯工况)")
    else:
        recomputed = compute_signature(
            meta["pin_dbm"], meta["vds"], meta["vgs"], meta["device_model"],
            meta["freq_list"], meta.get("band", expect_band),
        )
        if recomputed != meta.get("signature"):
            reasons.append("signature 与内部字段不自洽 (文件被手工篡改或半截写入)")

    if abs(float(meta["pin_dbm"]) - float(expect_pin_dbm)) > 1e-6:
        reasons.append(f"驱动功率不符: 文件 {meta['pin_dbm']} dBm ≠ 当前 config {expect_pin_dbm} dBm")
    if abs(float(meta["vds"]) - float(expect_vds)) > 1e-6:
        reasons.append(f"Vds 不符: 文件 {meta['vds']} V ≠ 当前 config {expect_vds} V")
    if abs(float(meta["vgs"]) - float(expect_vgs)) > 1e-6:
        reasons.append(f"Vgs 不符: 文件 {meta['vgs']} V ≠ 当前 config {expect_vgs} V")
    if str(meta["device_model"]) != str(expect_device_model):
        reasons.append(f"器件模型不符: 文件 {meta['device_model']} ≠ config {expect_device_model}")

    grid_step = float(meta["grid_step_ohm"])
    if grid_step > max_grid_step_ohm + 1e-9:
        reasons.append(f"网格步进过粗: {grid_step} Ω > {max_grid_step_ohm} Ω (须二次细化)")

    freq_list = [float(f) for f in meta["freq_list"]]
    if expect_band is not None:
        lo, hi = float(expect_band[0]), float(expect_band[1])
        f_min, f_max = min(freq_list), max(freq_list)
        if f_min > lo + BAND_EDGE_TOL_GHZ:
            reasons.append(f"频点未覆盖带内最低频: 最低实测 {f_min} GHz > 目标带下界 {lo} GHz (存在端点外推)")
        if f_max < hi - BAND_EDGE_TOL_GHZ:
            reasons.append(f"频点未覆盖带内最高频: 最高实测 {f_max} GHz < 目标带上界 {hi} GHz (存在端点外推)")

    return (len(reasons) == 0), reasons


def load_and_validate(
    path: str,
    expect_pin_dbm: float,
    expect_vds: float,
    expect_vgs: float,
    expect_device_model: str,
    expect_band: Optional[Sequence[float]] = None,
    max_grid_step_ohm: float = MAX_GRID_STEP_OHM,
) -> Tuple[bool, List[str], Optional[Dict[str, Any]]]:
    """读取 + 校验。文件不存在/不可解析亦视为失效。"""
    if not os.path.exists(path):
        return False, [f"目标文件不存在: {path}"], None
    try:
        with open(path, "r", encoding="utf-8") as f:
            payload = json.load(f)
    except Exception as e:
        return False, [f"目标文件解析失败: {e}"], None

    ok, reasons = validate_payload(
        payload, expect_pin_dbm, expect_vds, expect_vgs,
        expect_device_model, expect_band, max_grid_step_ohm,
    )
    return ok, reasons, payload


def extract_trajectory(payload: Dict[str, Any]) -> List[Dict[str, Any]]:
    """兼容新旧两种格式, 统一取轨迹点列表 (新格式带 metadata, 旧格式为裸列表)。"""
    if isinstance(payload, list):
        return payload
    if isinstance(payload, dict):
        traj = payload.get("trajectory")
        if isinstance(traj, list):
            return traj
    return []
