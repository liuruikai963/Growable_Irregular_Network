# 可生长不规则功放网络

项目负责人：柳锐凯。研究内容为输出网络生长、输入匹配、双网优化及 HFSS/ADS 场路验证。

## 使用入口

- 项目事实与决定：[PROJECT_CONTEXT.md](PROJECT_CONTEXT.md)。
- 开发约束：[AGENTS.md](AGENTS.md)。
- 算法说明：[My_Optimizer/README.md](My_Optimizer/README.md)。批处理入口位于 `My_Optimizer/一键运行全流程流水线.bat`。
- 当前计划：[docs/planning/版本二十八算法修改计划.md](docs/planning/版本二十八算法修改计划.md)。
- 研究资料：[docs/research/](docs/research/)。

## 目录职责

| 目录 | 内容 |
|---|---|
| `My_Optimizer/` | 当前算法、配置、扫描、四阶段流程及结果 |
| `paper_draft/` | 论文源稿、构建程序、正式图片及 PDF |
| `docs/` | 计划、研究说明与目录迁移记录 |
| `references/` | 只读参考工程快照 |
| `experiments/` | 独立实验及方法复现，各自保存结果 |
| `tools/` | 制图源文件、通用绘图与文档辅助程序 |
| `work/` | 工作工程、诊断现场、临时脚本与迁移审计 |
| `archive/` | 已退出主流程的代码、旧目标及历史结果 |
| `logs/` | 工作日志、研究决定与错题本 |

当前四阶段结果查看 `My_Optimizer/results/01_output_network` 至 `04_em_filleted_validation`。归档数据的适用性须另核对工况。

迁移说明见 [docs/目录整理与迁移.md](docs/目录整理与迁移.md)。历史日志保留原始路径，可按迁移表查找新位置。
