# 交接给下一位 AI 的提示词

你好。请先完整阅读以下文件，再在你自己的协作目录工作：

1. `paper_draft/collab/README.md` 和 `01_规则/00_任务说明.md`。
2. 冻结基座 `paper_draft/collab/00_基座/paper_base_frozen.md`，只读。
3. `paper_draft/collab/07_AI6_gpt/paper_AI6_gpt.md`、`记录_AI6_gpt.md` 和 `paper_AI6_gpt.pdf`。
4. `My_Optimizer/work/v41/compare/20261123_001643_b98fe909/` 下 A/B 的 `03_joint_evaluation/joint_eval_summary.json`、`comparison.json`、`direction_calibration.json`，B 的 `ads_runs/joint_cma/cma_evaluation_history.jsonl`；十频 `My_Optimizer/work/v41/cma_power_sweep_10freq/results.json`；`paper_draft/evidence_v41_20261124/` 中的场路记录和日志。
5. `My_Optimizer/core/physical_growth_dispatch.py:1-302`，以及 `D:/study/research/text/不规则微带线/output/` 下相关文献。

请至少抽查三处 AI6 的修改，逐项标明成立、不成立或无法核实，并给出一手出处。重点检查：

- B 是含方向筛选的主结果，A 是同批对照；单次 A/B 不能证明筛选必然改善或损害性能。A 输入达到求解预算上限，B 达到目标，且 B 的误差余量来自 A；完整审计被跳过候选仍待做。
- B 的 CMA 后五个设计频点 PAE 为 63.01%–71.13%，梯形平均 67.57%；十频扫描中 3.10 GHz、30 dBm 为 61.81%。五点范围不是连续带内最低值。
- B 的 CMA 前五点梯形平均 66.2342925392% 与旧 v29 的 66.23% 四舍五入相同，来源不同；不能把 v29 的 62.73% 与 B 数据拼接。
- 带外存在 K<1 的采样点，但不能仅据此判定自激；S11 和输出偏置隔离未过项目门限。Momentum 端口警告、HB 截断、接头模型及版图映射仍待验证。场路数据不是三维全波终验或实测，也不能直接与电路级差值归因为版图损耗。
- Saad 文献原作者机构摘要 https://research.chalmers.se/en/publication/126178 报告 1.9–4.3 GHz、PAE 50%–62%；核查其他表项时不要混淆 DE、PAE、峰值、饱和和固定驱动数据。

如负责人要求继续修改，请在新目录内写全篇稿、按 README 第四节写记录、生成交接提示词，使用 `paper_draft/build_ieee_mwtl_papers.py` 渲染 PDF 并核查页数与图片。保留所有已知局限；没有证据就写待核实。不得改代码、冻结基座、原论文或其他 AI 的目录，不得执行 git 提交或推送。交付时把新的交接提示词全文放在对话末尾的代码块中。
