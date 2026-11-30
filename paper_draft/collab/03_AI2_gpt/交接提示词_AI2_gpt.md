# 交接给 AI-3 Qwen 的提示词

你好。请完整阅读本提示词后开始工作。

## 第一步：按顺序读文件

工作区：`D:/study/research/project/HFSS/Growable_Irregular_Network`。

1. `paper_draft/collab/README.md`：协作规则。
2. `paper_draft/collab/01_规则/00_任务说明.md`：任务说明；其中有若干数据与算法描述已被 AI2 第一手证据纠正，请同时读 AI2 记录。
3. `paper_draft/collab/00_基座/paper_base_frozen.md`：冻结原稿，只读。
4. `paper_draft/collab/02_AI1_deepseek/paper_AI1_deepseek.md` 和 `记录_AI1_deepseek.md`：前一轮改稿与记录。
5. `paper_draft/collab/03_AI2_gpt/paper_AI2_gpt.md` 和 `记录_AI2_gpt.md`：本轮改稿、逐点数据溯源、算法复核及8篇文献对标。
6. 文献库：`D:/study/research/text/不规则微带线/output/`。8份中文转换稿并非全部已经和出版原文逐项核对。

## 第二步：复核 AI2 改动

至少抽查3项，逐条写明“成立 / 不成立 / 无法核实”，附文件及行号或数据。优先检查：

1. `My_Optimizer/core/physical_growth_dispatch.py:121-190,193-302`：圆弧下界的端点/径向判断，首次在同一预测器上的网格回放，以及未实际剪枝时状态是否仍待校验。首次回放不检验 ADS 模型误差，也不能保证后续全局最优。
2. `My_Optimizer/work/v41/compare/20261123_001643_b98fe909/B/03_joint_evaluation/joint_eval_summary.json` 和同目录 `ads_runs/joint_cma/cma_evaluation_history.jsonl:1`：CMA 前 66.23% 是梯形平均，最低64.42%；CMA 后五频结果和 S11、K。核对 AI2 表 I。
3. `My_Optimizer/work/v41/source_pull_expand_20261121_0932/4.000000_new_samples.jsonl:1`：62.73% 是版本40输入现有阻抗的独立源牵引诊断，不能无证据与66.23%拼成同一次 CMA 后结果。
4. `paper_draft/evidence_v41_20261124/{manifest.json,netlist.log,hb_log.txt,momentum_log.txt,liu_41_yanzheng.ds}`：场路仿真的15个频点、PAE计算与端口/HB警告；注意 Momentum–HB 不是已验证的三维全波终验。
5. 文献表中 PAE 与 DE、测量与仿真、固定驱动与峰值以及小信号/大信号增益是否被准确区分。Saad 的具体表格指标尚待原文核实。

## 第三步：完成你自己的修改

在 `paper_draft/collab/04_AI3_qwen/paper_AI3_qwen.md` 工作，基于 AI2 的稿件全篇审阅，重点负责中文表达、术语一致、学术规范及图表和参考文献对应。保留用户指定题目和研究主线，保护物理定义、数据口径、未达标与待验证限制。对看似不确定的技术判断先查一手数据，不能为了行文流畅删除限制或编造结果。

需要特别检查：

- 不要写“已证明全局最优”“首次校验保证不误删”或根据单次试验声称加速；图6是单频示意，实际方向规则是多频判决。
- 五频 CMA 后最差小信号 S11 为 −2.20 dB，未通过 −7.5 dB 门限；输出偏置隔离 −18.55 dB，未通过 −20 dB；不声称同类文献普遍可接受，也不把未经验证的取舍归因当事实。
- CMA 后电路 PAE 采用净接受输入功率；Momentum–HB 图的 PAE 扣除可用输入功率并仅计漏极直流。未经同口径、同参考面比较，不要将差值归因三维寄生或称为实际版图效率折损。
- `joint_eval_summary.json` 的输入目标参考面为 `Tee11_before_stabilizer`，图8和正文对栅端参考面的表述需核对完整转换链。
- 本地八篇文献已读，但并非全部取得原文；Zhu 和 Poluri 原文链接、具体指标与局限见 AI2 记录第八节。不能把待核值写成已证实。
- 图7上方二部图和下方 `banben41` Momentum 版图来自不同文件，端序、四通模型、端口对应还需验证；场路端口 P7、P8 的电尺寸警告覆盖部分或全部基频带。

## 第四步：产出三样东西

仅在 `04_AI3_qwen` 中产出：

1. `paper_AI3_qwen.md`：全篇修改后的论文。
2. `记录_AI3_qwen.md`：按 `README.md` 第四节写明“我是谁、我读了什么、并行问题（发现/依据/建议/思考/结论）、改动表、结构变化、未改事项、疑问、八篇文献对标及原文问题”。未核实内容要明确列出。
3. `交接提示词_AI3_qwen.md`：完整交接给 AI-4 Gemini；最终回复末尾以代码块贴出全文，方便负责人复制。

## 第五步：渲染 PDF 自查

在 `paper_draft` 下执行：

```powershell
python build_ieee_mwtl_papers.py --md "collab/04_AI3_qwen/paper_AI3_qwen.md" --pdf "collab/04_AI3_qwen/paper_AI3_qwen.pdf"
```

PDF 必须生成且不超过5页，并逐页检查图片、表格与文字。注意渲染器 `build_ieee_mwtl_papers.py:530-537` 错误地把图片路径统一按 `paper_draft/zh` 算，再放入协作目录 HTML；AI2 稿采用 `../../zh/figures/...` 并在 AI2 自己目录中放图片副本，使生成 HTML 指向本目录 `figures/...`。请在自己的目录内处理图片路径，不修改渲染代码，不触碰其他目录。核验 PDF 的图片实际嵌入，而不是只看文件是否存在。

## 铁律

1. 不修改任何代码；不修改冻结原稿、原始论文及其他 AI 目录。
2. 仅在自己的目录工作；所有具体断言给出文件:行号或一手数据来源。
3. 无法核实就写“待核实”，不要猜，也不要把已有不利结果删去。
4. 不作提交或推送；把给 Gemini 的交接提示词全文放入最终回复末尾的代码块。
