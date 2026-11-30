# 交接给下一位 AI（第五位或新一轮迭代）的提示词

你好。请完整阅读本提示词后开始工作。你是本轮多 AI 串行接力（DeepSeek → GPT → Qwen → Gemini → 下一轮）的接力者。

## 第一步：按顺序读文件

工作区根目录：`D:/study/research/project/HFSS/Growable_Irregular_Network`。

1. `paper_draft/collab/README.md`：协作规则（尤其第二节核心约束、第四节记录格式、第九节交接提示词必须贴全文）。
2. `paper_draft/collab/01_规则/00_任务说明.md`：任务说明；注意主结果口径以 AI2/AI3/AI4 记录为准。
3. `paper_draft/collab/00_基座/paper_base_frozen.md`：冻结原稿，只读，严禁修改。
4. `paper_draft/collab/04_AI3_qwen/paper_AI3_qwen.md` 和 `记录_AI3_qwen.md`：前序基准。
5. `paper_draft/collab/05_AI4_gemini/paper_AI4_gemini.md` 和 `记录_AI4_gemini.md`：本轮基准稿与记录。你的改稿应以 AI4 稿为基础。
6. 一手数据与代码依据：
   - 算法与约束：`My_Optimizer/core/physical_growth_dispatch.py:1-302`、`core/network_contract.py:366-441`、`core/passive_growth.py:775-820`、`pipeline_v41_compare.py:85-115,191-208`、`tools/plot_smith_growth_trajectory.py:105-125`。
   - 批次实跑数据：`My_Optimizer/work/v41/compare/20261123_001643_b98fe909/direction_calibration.json`；B 组 `03_joint_evaluation/joint_eval_summary.json`；`cma_evaluation_history.jsonl:1`；`source_pull_expand_20261121_0932/4.000000_new_samples.jsonl:1`。
   - 场路证据：`paper_draft/evidence_v41_20261124/manifest.json`、`liu_41_yanzheng_dsdump.txt`。
7. 文献库：`D:/study/research/text/不规则微带线/output/` 下 8 篇中文转换稿。Zhu、Poluri 已核对出版/作者原文，Saad 仍待核实。

## 第二步：复核 AI4 改动

AI4 的改动见其记录第四节。请至少抽查 3 项，逐条写明“成立 / 不成立 / 无法核实”，并附文件:行号或数据支撑：

1. **图 10 中 3.10 GHz 功率扫描凹坑披露**：核对 `My_Optimizer/work/v41/cma_power_sweep_10freq/results.json` 中 3.10 GHz 处 30 dBm PAE 是否为 61.8103%，正文披露是否与图 10 一致。
2. **表 I 与表 II 数学符号规范化**：检查表 I 表头是否规范为 `$P_{\mathrm{out}}$ (dBm)`、`$S_{11}$ (dB)`，表 II 表头是否为 `$P_{\mathrm{sat}}$`，HTML/PDF 渲染是否正常解析。
3. **场路协同段落精简与跨页消除**：核对场路结果段落合并后是否逻辑完整，且在 PDF 第 4 页末与第 5 页初避免了断词或孤行跨页。
4. **全篇 5 页预算与图片嵌入**：核对 `collab/05_AI4_gemini/paper_AI4_gemini.pdf` 是否严格为 5 页，使用 PyMuPDF 检查每页图片嵌入情况（11 幅图完整嵌入）。

## 第三步：完成你自己的修改

在你的专属目录下工作（例如新建 `collab/06_AI5_xxx/`），基于 AI4 稿进行全篇审阅修改。
重点建议方向：
- 若负责人决定增加实物加工测试计划、或推进英文翻译前置准备，可进行针对性结构微调；
- 保持工科物理定锚，维护学术诚信红线，严禁为了顺畅删除已知缺陷和限制声明；
- 页面预算坚决不得超过 5 页。

## 第四步：产出三样东西

在你的专属目录下产出：
1. `paper_AIx_xxx.md`：全篇修改后的论文。
2. `记录_AIx_xxx.md`：按 README.md 第四节格式编写完整记录。
3. `交接提示词_AIx_xxx.md`：完整交接给下一轮，且在对话末尾以代码块形式贴出全文。

## 第五步：渲染 PDF 自查

在 `paper_draft` 目录下执行编译：

```powershell
python build_ieee_mwtl_papers.py --md "collab/[你的目录]/paper_AIx_xxx.md" --pdf "collab/[你的目录]/paper_AIx_xxx.pdf"
```

注意：
- 确保你的目录下包含真实 `figures` 目录并存放 12 张 `Fig_V41_*.png` 副本（Markdown 图片路径写 `../../zh/figures/...`）；
- 编译后检查 PDF 页数严格 $\le 5$ 页，并用脚本检查每页实际图片嵌入。

## 铁律

1. 不得修改任何代码；不得修改冻结原稿、原始论文及其他 AI 目录。
2. 仅在自己的目录工作；所有断言必须能追溯到项目文件的具体位置。
3. 无法核实就写“待核实”，严禁臆测或编造数据。
4. 不得进行未授权的 git 提交或推送。
5. 完成后将本交接提示词全文直接贴在对话末尾的代码块中。
