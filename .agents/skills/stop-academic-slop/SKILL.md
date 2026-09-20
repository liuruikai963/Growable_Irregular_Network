---
name: stop-academic-slop
description: Eliminate AI clichés, robotic rhetorical parallelism, and empty academic slop from IEEE papers. Enforces authentic engineering prose with concrete physical nouns, active verbs, and precise quantitative metrics.
---

# Stop Academic Slop & Humanizer Skill (去AI味与学术虚词清洗技能)

## 核心目标
本技能用于彻底清洗论文草稿中的“AI 假大空味”，清除过度对称的排比句、无意义的铺垫修饰词和空洞套话，重构为符合 IEEE Transactions 顶刊严谨、精炼、刀刀见肉的工科学术行文风格。

## 适用场景
1. 英文稿件（如 `paper_draft/en/IEEE_TMTT_Manuscript_EN.md`）提交前全文脱水精简；
2. 中文初稿向英文翻译时的学术正规化，防止中式英语与直译套话；
3. 降低 Turnitin / CrossCheck / iThenticate / GPTZero 等 AI 检测器的机器生成指数。

---

## 禁用学术套话清单 (Blacklist of Academic Slop)

| 禁用 AI 假大空词汇/短语 | 为什么禁用 | 推荐替换为工科硬核表述 |
| :--- | :--- | :--- |
| *delves into, sheds light on, paves the way* | 浮夸散文化表达，缺乏物理深度 | *investigates, calculates, formulates, synthesizes* |
| *testament to, beacon of, realm of* | 诗意赞美词，属于典型 AI 幻觉腔调 | *confirms, validates, demonstrates, parameterizes* |
| *crucial, pivotal, paramount, revolutionary* | 毫无根据的主观自吹，容易招致审稿人反感 | 直接用量化数据说话（如 *improves PAE by 7.85%*） |
| *Moreover, Furthermore, In addition* (通篇频繁出现) | 机械流水账式过渡，句式单调对称 | 采用因果承接或物理逻辑并列，或直接省去过渡词 |
| *It is worth noting that, It is important to remember* | 典型的无效铺垫水字数废话 | 直接陈述物理事实或结论 |
| *comprehensive framework, seamless integration* | 空洞泛化形容词 | 明确指出具体算法算子与数学接口 |

---

## 清洗执行铁律

1. **动词物理化**：将抽象的 *show, show that, discuss* 替换为具体的微波物理动作：
   * 抑制谐波：*suppresses the second/third harmonics by >35 dB*
   * 消除阶梯突变：*eliminates microstrip step discontinuities*
   * 压缩面积：*compresses the physical footprint by 41.2%*
   * 消除寄生电容：*diminishes junction parasitic capacitance from 92.71 fF to negligible level*
2. **打散机械结构**：严禁连续出现三个结构完全相同的复合长句。交替使用短句陈述事实与分词短语说明因果。
3. **数字说话，拒绝修饰**：凡出现 *significantly, drastically, remarkably* 时，必须替换为具体分贝（dB）、百分比（%）或毫米（mm）实测差值。
