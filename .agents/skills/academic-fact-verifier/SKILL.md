---
name: academic-fact-verifier
description: Verify microwave circuit parameters, transistor ratings, electromagnetic equations, and prior literature citations across the manuscript to prevent AI hallucinations and factual discrepancies.
---

# Academic Fact Verifier Skill (微波参数与电磁事实溯源校验技能)

## 核心目标
在论文草稿定稿前，对文中所引用的全部晶体管极限参数、基板物理参数、文献对比数据和数学公式展开地毯式交叉核验，坚决杜绝 AI 幻觉引发的数据前后矛盾或事实错误。

## 核心核验清单 (Checklist)
1. **晶体管参数真值**：Cree/Wolfspeed CGH40010F 数据手册核验：
   * 供电电压：Vds = 28 V（严禁写成 48 V 或 12 V）；
   * 静态电流：Idq = 100 mA；
   * 标称输出功率：10 W (40 dBm)，饱和功率上限 43~44 dBm；
2. **微波基板介电常数与厚度真值**：
   * 柳锐凯设计组：Rogers 4350B（Er=3.66, H=0.762 mm, TanD=0.0037, 1oz Cu 35μm）；
   * 滑铁卢对标组：Rogers RO4003C（Er=3.55, H=0.813 mm, TanD=0.0027）；
3. **公式前后编号与定义一致性**：
   * 检查 (1) 至 (9) 公式引用的变量符号是否在全文定义一致；
   * 确保正文中引用的式号（Eq. 1 ~ Eq. 9）与公式实际编号 100% 对应。
