# 阶段四（HFSS 3D 全波终验）—— 已停用归档

## 停用决定

2026-11-20，项目负责人柳锐凯决定：**全流程跑到 CMA-ES 联合优化（阶段三）结束即完成，不再运行 HFSS 全波终验。**

原因：当前验证路径改用 **ADS Momentum + HB 场路协同**；版图由负责人在 ADS 中手动用原理图自动导出，再读取网格文件绘制。HFSS 全波周期长、成本高，与本阶段目标不匹配。

## 本目录内容

| 路径 | 原位置 | 说明 |
|---|---|---|
| `pipeline_stage4_em_filleted.py` | `My_Optimizer/pipeline_stage4_em_filleted.py` | 阶段四主脚本（HFSS 建模与场路评估） |
| `em_fullwave/` | `My_Optimizer/em_fullwave/` | HFSS 3D 电磁轮廓构建与参数化建模 |

## 配套改动

`My_Optimizer/pipeline_launch.py` 已同步修改：

- `STAGES` 列表已移除阶段四条目，全流程在阶段三结束后终止；
- `--force-all` 现在只重跑阶段 1→2→3；
- `_stage4_done()` 函数保留但不再被 `STAGES` 引用，作为将来恢复时的校验入口。

## 恢复方式

若日后需重新启用 HFSS 终验：

1. 把本目录下的 `pipeline_stage4_em_filleted.py` 和 `em_fullwave/` 移回 `My_Optimizer/` 根目录；
2. 在 `pipeline_launch.py` 的 `STAGES` 列表末尾追加阶段四条目：

```python
{
    "n": 4,
    "name": "三维仿真HFSS（3D EM 场路协同终验）",
    "script": "pipeline_stage4_em_filleted.py",
    "summary": "04_em_filleted_validation/em_filleted_summary.json",
    "done": _stage4_done,
    "force": "--force-stage 4"
},
```

3. 确认 `results/04_em_filleted_validation/` 目录存在且 HFSS 许可证可用。

## 注意

- `results/04_em_filleted_validation/` 中的**历史结果未删除**，但已不代表当前流程产物，引用时须标明工况与版本。
- 本目录代码未做任何修改，与停用时状态一致。