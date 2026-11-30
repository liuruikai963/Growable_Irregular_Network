---
name: qwen-cli
description: Access three specialized external AI models (deepseek-v4.1-flash, qwen4-max, glm-5.3) as autonomous sub-agents, advisors, or reviewers. You have full discretion and autonomy to decide when, why, and how to invoke each model based on task complexity, domain depth, cost-efficiency, and verification needs.
---

# Qwen-CLI Multi-Model Advisory Skill

本技能为 AI 助手（Antigravity / Codex）赋予直接调度外部三款顶级 AI 模型的自主协作能力。**本技能不设任何教条式死板限制，你拥有 100% 的主观能动性与自由裁量权，可根据实时任务的具体工况自主决定何时、因何、如何使用它们。**

---

## 一、三位外部专家的能力画像（供你自主决策参考）

| 别名参数 | 对应官方模型 ID | 特质与能力画像（供判断何时调用） | 响应速度与特点 |
| :--- | :--- | :--- | :--- |
| **`--deepseek`** | `deepseek-v4.1-flash` | • **极速工程代码与批量数据流**：代码干净利落，废话极少。<br>• 适合：大规模数据提取、Python 脚本编写、格式重整、自动化工具批量实现。 | 极速（~1.5s），高性价比 |
| **`--qwen`** | `qwen4-max` | • **万亿级参数顶级数理物理大脑**：微波电磁理论、非线性复阻抗变换推演极度硬核。<br>• 适合：复杂数学推导、微波传输线机理分析、高维算法架构攻坚。 | 旗舰深度思考（~3-4s），攻坚利器 |
| **`--glm`** | `glm-5.3` | • **批判性与审稿人视角**：擅长逆向挑刺、找逻辑断层与前后矛盾，中文学术表达老练。<br>• 适合：推论严密性审查、审稿人式对抗性质询、检查结论是否有依据。 | 稳定标准（~2-3s），性价比高 |

---

## 二、调用接口规范

在终端或 Python 环境中，可通过以下命令按需调用：

```powershell
# 方式 1：全局系统命令调用（推荐）
qwen "<你的提问或提示词>" [--deepseek | --qwen | --glm]

# 方式 2：Python 包装器调用（沙箱/环境稳定穿透）
python "d:\study\research\project\HFSS\Growable_Irregular_Network\.agents\skills\qwen-cli\call_qwen.py" "<你的提问或提示词>" [--deepseek | --qwen | --glm]
```

---

## 三、自主决策指南（非死规定，完全由你相机行事）

你可以根据当前任务的上下文自由选择如下策略，也可以完全自主创新使用方式：

1. **自主决定调用时机**：
   - **日常简单任务**：你完全可以直接亲自快速解决，无需劳师动众；
   - **深层理论与物理攻坚**：涉及深层微波网络理论、阻抗变换轨迹、非线性谐波分析时，可随时调用 `--qwen` 协助推导公式或提供解题思路；
   - **繁琐代码与数据搬砖**：需要编写长篇数据清洗脚本、HFSS 几何解析脚本时，可派发给 `--deepseek` 快速产出代码骨架，由你终审；
   - **学术成果与论文质控**：刚完成一段重要物理机理阐释、实验结论或论文修改时，可将文本喂给 `--glm`，让其以 IEEE 顶刊审稿人身份对抗性挑刺，防漏补缺。

2. **自主决定协作模式**：
   - **单兵破局**：针对单一难点调用单个适合的模型突破；
   - **双模型/多模型交叉验证**：让两个模型针对同一难题独立给出解法，你作为主控进行交叉比对和择优融合；
   - **流水线分工**：一个模型推导理论，另一个编写验证脚本，你负责全局闭环。

3. **终审权在你**：
   无论外部专家返回什么建议，最终的逻辑整合、代码安全、物理真值核验以及向用户的交付质量，均由主控 AI 助手全权把关与最终负责。
