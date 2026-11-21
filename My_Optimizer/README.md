# My_Optimizer

功放网络三阶段流水线（阶段四 HFSS 全波已停用）。工作频段、晶体管型号、偏置工况、基板材料及收敛预算严格以 [config.py](config.py) 为准；项目约束与学术铁律见 [AGENTS.md](../AGENTS.md)。

> **阶段四说明（2026-11-20）**：全流程在阶段三 CMA-ES 联合优化结束即完成，不再运行 HFSS 3D 全波。阶段四代码归档于 `archive/stage4_hfss_disabled/`，恢复方式见该目录 README。版图由负责人在 ADS 中手动用原理图导出后，助手读取网格文件绘制。

## 运行入口

从本目录启动版本40三阶段全流程。

```powershell
python -u pipeline_launch.py --force-all --version v40
```

| 参数 | 用途 |
|---|---|
| `--stage 1` 至 `--stage 3` | 运行指定阶段 |
| `--force-stage 1` 至 `--force-stage 3` | 强制重跑指定阶段并覆盖产物 |
| `--force-all` | 归档旧产物，并行重跑阶段 1 和 2，验收后进入阶段 3 |

阶段复用由启动器判据决定。实时状态和阶段控制台日志在 `work/v40/`。每侧匹配网络的 `growth_history_*.jsonl` 记录探针、Smith 排序、尺寸剪枝和筛选结果。全流程安排和回放口径见 [版本40计划](../docs/planning/版本40计划.md)。

## 程序分层

| 位置 | 职责 |
|---|---|
| `pipeline_launch.py` | 三阶段主调度、状态流转与日志监控 |
| `pipeline_stage1_output.py` | 阶段一：输出三端口无源匹配网络生长 |
| `pipeline_stage2_input.py` | 阶段二：输入三端口无源匹配网络生长 |
| `pipeline_stage3_joint.py` | 阶段三：双网参数大信号 CMA-ES 联合优化与整机协同评价（**全流程终点**） |
| `core/` | 电路拓扑图、物理演化算子、微波几何契约、ADS HB 接口与多保真度评估器 |
| `common/` | 扫描目标元数据与签名契约 |
| `load_pull/` | Load-Pull 扫描引擎与目标阻抗轨迹 |
| `tools/` | 版图渲染、制造工程图导出与三线表生成工具 |
| `tests/` | 物理不变性与算法回归测试集 |
| `archive/stage4_hfss_disabled/` | 已停用的 HFSS 3D 全波终验代码（保留备查） |

## 结果目录与产物说明 (results/)

`My_Optimizer/results/` 严格与三阶段流水线一一对应，**所有产物均由流水线自动生成**，杜绝任何历史遗留混杂：

| 阶段目录 | 核心自动生成产物 | 产物说明 |
|---|---|---|
| `results/01_output_network/` | `best_3port_circuit.net`<br>`best_output_3port_structure.png`<br>`output_summary.json` | 阶段一冠军输出三端口电路网表、出版级原理图/版图一体化图纸及性能指标摘要 |
| `results/02_input_network/` | `best_input_circuit.net`<br>`best_input_3port_structure.png`<br>`input_summary.json` | 阶段二冠军输入匹配网络电路网表、原理图/版图一体化图纸及性能指标摘要 |
| `results/03_joint_evaluation/` | `best_joint_input_circuit.net`<br>`best_joint_output_circuit.net`<br>`input_layout.png` / `output_layout.png` / `joint_layout.png`<br>`joint_eval_summary.json` / `joint_eval_report.txt` | 阶段三联合优化后最佳双网网表、联合版图工程图、大信号 HB 指标摘要与纯文本报告（**全流程最终产物**） |
| `results/04_em_filleted_validation/` | — | ⚠️ **历史产物，已停用**：阶段四 HFSS 全波结果，不代表当前流程输出，引用须标明工况与版本 |

> **历史归档说明**：过往旧版本基准测试、消融对比实验及多频段验证文件已全部统一归档至根目录 `archive/historical_results/`，不在当前核心流程中产生冗余。
