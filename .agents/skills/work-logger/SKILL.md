---
name: work-logger
description: Automatically record major research breakthroughs, algorithm adjustments, debugging insights, and experimental milestones into logs/工作日志.md for project lead 柳锐凯. Trigger on any significant progress, bug fix, or architecture change.
---

# Work-Logger Skill (工作留痕与日志自动化技能)

## 触发条件 (When to trigger)
在任何涉及“柳锐凯可生长三端口漏极网络”项目的对话中，凡出现以下任一重大事件，必须立即触发并执行工作日志追加：
1. **重大技术纠错与机理排查**（如定位多端口能量守恒漏洞、物理死区、假匹配陷阱等）；
2. **核心算法与目标函数调整**（如修改适应度公式、生长剪枝算子、不变量判定逻辑等）；
3. **关键实验与仿真成果突破**（如跑出新的 PAE/Pout 记录、完成大信号 HB 对标、拓扑收敛等）；
4. **系统架构与工程重构**（如新建算法层、迁移模块、重构接口等）；
5. **重要学术决策与方向修正**（如导师指示落地、评审意见应对、频段参数调整等）。

## 目标文件
- 主工作日志：`d:/study/research/project/HFSS/Growable_Irregular_Network/logs/工作日志.md`
- 事实源索引：`d:/study/research/project/HFSS/Growable_Irregular_Network/PROJECT_CONTEXT.md` (文末变更记录)

## 日志模板格式
每次记录在 `logs/工作日志.md` 尾部追加，格式如下：

```markdown
---

## 日志记录：YYYY-MM-DD HH:MM

* **记录时间**：YYYY-MM-DD HH:MM:SS (GMT+8)
* **研发人员**：柳锐凯（项目负责人 / 算法与实验设计）
* **协作助手**：Antigravity (AI 科研与算法助手)
* **任务归属**：[模块名称，如 My_Optimizer / core]

### 一、 实验现象与问题背景
[清晰简要陈述问题或事件背景]

### 二、 根因剖析与物理机制
[从微波网络理论、电磁场机理、大信号非线性或算法离散数学层面进行深层分析]

### 三、 修改决策与实施方案
[明确修改的文件、代码段、参数调整或具体操作步骤]

### 四、 学术价值与论文贡献
[提炼服务于 IEEE T-MTT / MWTL 论文写作的理论创新点或消融实验论据]
```
