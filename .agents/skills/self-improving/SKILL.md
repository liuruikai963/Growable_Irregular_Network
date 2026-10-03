---
name: self-improving
description: >
  Autonomous reflection and error-harvesting engine adapted from claude-reflect-system.
  Enforces the "Correct once, never again" rule. Whenever user points out an error, logic flaw,
  regression, or when simulation/physics checks fail, automatically analyzes root cause,
  documents lessons into logs/错题本.md, and checks past mistakes before major code modifications
  to prevent recurrent regressions.
---

# Self-Improving (射频科研错题反思与经验进化系统)

> **核心哲学**：*Correct once, never again (一次犯错，永不再犯)*。  
> 人的纠错是最宝贵的训练信号。AI 的智能体现在不重复犯下已指出的错误。

---

## 1. 触发与捕获机制 (Trigger & Capture)

当发生以下任意事件时，自动激活本技能：
1. **用户指出错误或表达不满**：
   - 柳锐凯指出：“你这里做错了”、“为什么又有旧代码”、“这不是计划里的”、“你刚才的数据算错了”；
2. **仿真或代码验证致命异常**：
   - ADS / HFSS 仿真跑出明显非物理异常（如 PAE=0.0%、S11 倒挂、能量不守恒、直流通路断开）；
3. **架构审计发现隐蔽破绽**：
   - 发现大面积孤儿函数、硬编码尺寸残留、工况参数外推或签名失效。

---

## 2. 错题反思四步法 (The 4-Step Reflection Cycle)

在回复用户或执行修复前，必须完成深度反思：
1. **真实症状 (Symptom)**：明确用户指出的具体错误表现（如：误调旧函数、表格乱生成图片）。
2. **物理/逻辑根因 (Root Cause)**：
   - 绝不浮于表面道歉，必须深入技术源头：是脱离了一手网表？是贪图省事直接写死尺寸？还是历史版本未清理干净？
3. **永久禁令与正确做法 (Permanent Guardrail)**：
   - 提炼出具有操作性的硬性准则（例如：凡读取阻抗必须校验元数据；凡主干生长必须从 1 根单线开始）。
4. **归档沉淀至错题本**：
   - 立即在 [`logs/错题本.md`](file:///d:/study/research/project/HFSS/Growable_Irregular_Network/logs/错题本.md) 追加一条结构化记录。

---

## 3. 前置避坑检索铁律 (Pre-Flight Check)

在执行以下高危任务前，AI **必须主动检索 [`logs/错题本.md`](file:///d:/study/research/project/HFSS/Growable_Irregular_Network/logs/错题本.md)**，防止重蹈覆辙：
- **涉及冠军与指标评价**：必须检查《错题 001》，强制查盘一手文件，绝不轻信系统上下文摘要；
- **涉及 Load-Pull 与阻抗综合**：必须检查《错题 002》，严禁工况不匹配与端点外推；
- **涉及微带尺寸与主干算子重构**：必须检查《错题 003》，严禁任何形式的固定尺寸写死；
- **涉及代码重构与新文件创建**：必须检查《错题 004》与《错题 005》，严格执行改新必清旧与文本表格优先。
