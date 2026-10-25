# My_Optimizer

功放网络四阶段流水线。工作频段、晶体管型号、偏置工况、基板材料及收敛预算严格以 [config.py](config.py) 为准；项目约束与学术铁律见 [AGENTS.md](../AGENTS.md)。

## 运行入口

双击本目录 `一键运行全流程流水线.bat`，或在命令行执行：

```powershell
python -u pipeline_launch.py --version v28
```

| 参数 | 用途 |
|---|---|
| `--stage 1` 至 `--stage 4` | 运行指定阶段 |
| `--force-stage 1` 至 `--force-stage 4` | 强制重跑指定阶段并覆盖产物 |
| `--force-all` | 强制从头重跑全部四阶段并覆盖产物 |

阶段复用由启动器判据决定。若遇异常暂停，查看 `work/v28/pipeline_status.json` 及对应阶段日志。

## 程序分层

| 位置 | 职责 |
|---|---|
| `pipeline_launch.py` | 四阶段主调度、状态流转与日志监控 |
| `pipeline_stage1_output.py` | 阶段一：输出三端口网络自主自生长与大信号评估 |
| `pipeline_stage2_input.py` | 阶段二：输入匹配网络综合与预均衡优化 |
| `pipeline_stage3_joint.py` | 阶段三：双网参数大信号 CMA-ES 联合优化与整机协同评价 |
| `pipeline_stage4_em_filleted.py` | 阶段四：输出三端口 HFSS 3D 全波电磁仿真与大信号场路同台终验 |
| `core/` | 电路拓扑图、物理演化算子、微波几何契约、ADS HB 接口与多保真度评估器 |
| `common/` | 扫描目标元数据与签名契约 |
| `load_pull/` | Load-Pull 扫描引擎与目标阻抗轨迹 |
| `em_fullwave/` | HFSS 3D 电磁轮廓构建与参数化建模 |
| `tools/` | 版图渲染、制造工程图导出与三线表生成工具 |
| `tests/` | 物理不变性与算法回归测试集 |

## 结果目录与产物说明 (results/)

`My_Optimizer/results/` 严格与四阶段流水线一一对应，**所有产物均由流水线自动生成**，杜绝任何历史遗留混杂：

| 阶段目录 | 核心自动生成产物 | 产物说明 |
|---|---|---|
| `results/01_output_network/` | `best_3port_circuit.net`<br>`best_output_3port_structure.png`<br>`output_summary.json` | 阶段一冠军输出三端口电路网表、出版级原理图/版图一体化图纸及性能指标摘要 |
| `results/02_input_network/` | `best_input_circuit.net`<br>`best_input_3port_structure.png`<br>`input_summary.json` | 阶段二冠军输入匹配网络电路网表、原理图/版图一体化图纸及性能指标摘要 |
| `results/03_joint_evaluation/` | `best_joint_input_circuit.net`<br>`best_joint_output_circuit.net`<br>`input_layout.png` / `output_layout.png` / `joint_layout.png`<br>`joint_eval_summary.json` / `joint_eval_report.txt` | 阶段三联合优化后最佳双网网表、联合版图工程图、大信号 HB 指标摘要与纯文本报告 |
| `results/04_em_filleted_validation/` | `Filleted_Stepped_3Port.s3p`<br>`board_geometry.json` / `convergence.csv`<br>`em_dynamic_curves.json`<br>`stage4_hb_dynamic_response_4quad.png` & `.pdf`<br>`filleted_fabrication_layout.png`<br>`em_filleted_summary.json` | 阶段四 HFSS 3D EM 全波 S 参数、网格自适应收敛日志、5 黄金频点大信号动态连续功率扫描数据、IEEE Transactions 标准动态响应四联图、物理倒圆角版图与场路同台终验评估指标 |

> **历史归档说明**：过往旧版本基准测试、消融对比实验及多频段验证文件已全部统一归档至根目录 `archive/historical_results/`，不在当前核心流程中产生冗余。
