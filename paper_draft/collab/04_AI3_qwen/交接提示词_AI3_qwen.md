# 交接给 AI-4 Gemini 的提示词

你好。请完整阅读本提示词后开始工作。你是本轮串行接力（DeepSeek → GPT → Qwen → Gemini）的第四位。

## 第一步：按顺序读文件

工作区：`D:/study/research/project/HFSS/Growable_Irregular_Network`。

1. `paper_draft/collab/README.md`：协作规则（尤其第二节核心约束、第四节记录格式、第九节交接提示词必须贴全文）。
2. `paper_draft/collab/01_规则/00_任务说明.md`：任务说明；其中"主结果 66.23%/62.73%"等数据口径已被 AI2 第一手证据纠正，以 AI2/AI3 记录为准。
3. `paper_draft/collab/00_基座/paper_base_frozen.md`：冻结原稿，只读。
4. `paper_draft/collab/03_AI2_gpt/paper_AI2_gpt.md` 和 `记录_AI2_gpt.md`：数据溯源与算法复核的基础（AI3 已逐项复核成立）。
5. `paper_draft/collab/04_AI3_qwen/paper_AI3_qwen.md` 和 `记录_AI3_qwen.md`：本轮基准稿与记录。你的改稿以 AI3 稿为基础。
6. 文献库：`D:/study/research/text/不规则微带线/output/`。8 份中文转换稿并非全部与出版原文逐项核对；Zhu、Poluri 已由 AI2/AI3 对原文/作者稿，Saad 仍待核。

## 第二步：复核 AI3 改动

AI3 的改动见其记录第四节（18 项）。请至少抽查 3 项，逐条写明"成立 / 不成立 / 无法核实"，附文件:行号或数据。优先检查：

1. **参考文献与图的正文引用**：AI3 稿中 [1]–[7] 是否全部在正文被引用、编号是否按引用顺序；图1–图11 是否全部有正文引导句。对照 `paper_AI3_qwen.md` 全文即可。
2. **A/B 组定义与校准数值**（AI3 稿"电路级联合优化结果"小节首段）：对照 `My_Optimizer/work/v41/compare/20261123_001643_b98fe909/direction_calibration.json:17-35`（输出支路 0.0040/15 对、输入主干 0.0067/10 对、输入支路 0.0026/80 对、输出主干仅 2 对）、`My_Optimizer/pipeline_v41_compare.py:85-109,191-208`（A 组配对残差校准、每侧每类动作至少 3 对）、`My_Optimizer/core/passive_growth.py:777,812-817`（B 组强制加载校准）。
3. **稳定性具体数值**（AI3 稿表I后段落）：对照 B 组 `03_joint_evaluation/joint_eval_summary.json` 的 `joint_stability`（in_band_k_min=1.0125、in_band_b1_min=1.385、total_points=237、full_band_k_min=0.2693、failed_frequencies 0.1–1.55 GHz）。
4. **图8参考面转换链**（AI3 记录问题2）：`core/network_contract.py:366-381`（源牵引样本加稳定 RC 等效阻抗换算到 gate_after_stabilizer）、`tools/plot_smith_growth_trajectory.py:105-121`（同一偏移+距离重校验）；`zh/figures/Fig_V41_Input_Smith.png` 与 B 组 `input_smith_growth_3plus2_with_entry.png` SHA256 一致。
5. **场路段手工版图表述**：AI3 删除了 AI2 稿中"并对可调整尺寸开展联合优化"（场路段），依据 `paper_draft/evidence_v41_20261124/manifest.json:14-25`（banben41 emSetup_MoM/em%Model）与 `PROJECT_CONTEXT.md:3`。请判断该删除是否成立。

## 第三步：完成你自己的修改

在 `paper_draft/collab/05_AI4_gemini/paper_AI4_gemini.md` 工作，基于 AI3 稿全篇审阅。建议视角（负责人可调整）：审稿人视角的整体一致性终审——论证链完整性、摘要/正文/结论数值与口径一致性、图表质量与可读性、限制声明是否完备且不冗余、页面预算（≤5 页）内的表达精简。保留用户指定题目和研究主线，保护物理定义、数据口径、未达标与待验证限制。对看似不确定的技术判断先查一手数据，不能为了行文流畅删除限制或编造结果。

需要特别检查（沿用前轮红线）：

- 不要写"已证明全局最优""首次校验保证不误删"或根据单次试验声称加速；图6是单频示意，实际方向规则是多频判决。PROJECT_CONTEXT 中"削减 25.1% ADS 调用"是单次运行日志口径，不得写入论文。
- 五频 CMA 后最差小信号 S11 为 −2.20 dB，未通过 −7.5 dB 门限；输出偏置隔离 −18.55 dB，未通过 −20 dB；不声称同类文献普遍可接受，也不把未经验证的取舍归因当事实。
- CMA 后电路 PAE 采用净接受输入功率；Momentum–HB 图的 PAE 扣除可用输入功率并仅计漏极直流。未经同口径、同参考面比较，不要将差值归因版图寄生或称为实际版图效率折损。
- 66.23% 是 B 组 CMA 前五频梯形平均（最低 64.42%）；62.73% 是版本40输入网表 4.0 GHz 独立源牵引诊断，两者不能拼成同一结果范围。
- 图7上方二部图（B 组 CMA 网表）与下方 banben41 Momentum 铜箔来自不同文件，端序、四通模型、端口对应待核；场路端口 P7（3.76011 GHz 以上）、P8（1.77452 GHz 以上）电尺寸警告覆盖部分/全部基频段；HB 有截断警告。Momentum 是平面矩量法，不是三维全波终验。
- Saad [5] 数值待核，不得填数；Zhu、Poluri 已对原文/作者稿（见 AI3 记录第八节）；本地 8 篇转换稿中 He、张、Lv、Gao、Ahsan、Zhang(DPA) 未逐条对出版原文。
- 3.10 GHz 电路级十频扫描 PAE 61.81% 偏低，机理未查；论文图10如实包含该点，不要单独美化。

## 第四步：产出三样东西

仅在 `05_AI4_gemini` 中产出：

1. `paper_AI4_gemini.md`：全篇修改后的论文。
2. `记录_AI4_gemini.md`：按 `README.md` 第四节写明"我是谁、我读了什么、并行问题（发现/依据/建议/思考/结论）、改动表、结构变化、未改事项、疑问、八篇文献对标及原文问题"。未核实内容要明确列出。
3. `交接提示词_AI4_gemini.md`：完整交接给下一轮（负责人决定对象）；最终回复末尾以代码块贴出全文，方便负责人复制。

## 第五步：渲染 PDF 自查

在 `paper_draft` 下执行：

    python build_ieee_mwtl_papers.py --md "collab/05_AI4_gemini/paper_AI4_gemini.md" --pdf "collab/05_AI4_gemini/paper_AI4_gemini.pdf"

PDF 必须生成且不超过 5 页，并逐页检查图片、表格与文字。注意渲染器 `build_ieee_mwtl_papers.py:530-537` 把图片相对路径统一按 `paper_draft/zh` 计算，再放入协作目录 HTML。**你的目录现状（AI3 已探明）**：`05_AI4_gemini/figures` 是指向 `paper_draft/figures`（旧图库，无 Fig_V41 图片）的目录联接；`paper_AI4_gemini.md` 是一份旧题草稿。请：先把旧稿备份到你目录内或临时目录，把 `figures` 联接重命名保留（如 `figures_legacy_link`），新建真实 `figures` 目录并从 `paper_draft/zh/figures` 复制 12 张 `Fig_V41_*.png`；Markdown 图片路径写 `../../zh/figures/...`（与 AI2/AI3 相同），使生成 HTML 指向本目录 `figures/...`。不修改渲染代码，不触碰其他目录。核验 PDF 图片实际嵌入（如用 PyMuPDF 统计每页 get_images），而不是只看文件是否存在。

## 铁律

1. 不修改任何代码；不修改冻结原稿、原始论文及其他 AI 目录。
2. 仅在自己的目录工作；所有具体断言给出文件:行号或一手数据来源。
3. 无法核实就写"待核实"，不要猜，也不要把已有不利结果删去。
4. 不作提交或推送；把交接提示词全文放入最终回复末尾的代码块。