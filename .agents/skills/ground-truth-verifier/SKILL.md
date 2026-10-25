---
name: ground-truth-verifier
description: Penetrate upstream summary hallucinations, enforce zero-trust on LLM conversation compression artifacts, and verify first-hand ground truth from raw netlists, JSON metrics, and topology fingerprints.
---

# Ground Truth Verifier Skill (第一手真值穿透与防摘要虚构核验技能)

## 核心目标
根除大模型在长对话上下文压缩（`<CONTEXT_SUMMARY>`、`<Previous Session Summary>`）时产生的文本生成幻觉、张冠李戴与反事实臆断。强制执行“摘要零信任”与“第一手物理原件穿透核验”，确保算法血统、实验归属、拓扑结构和关键指标 100% 忠实于磁盘真实文件。

---

## 事故警示与机理根源 (2026-10-01 真实案例)
- **事故现象**：系统自动生成的上下文压缩摘要断言：“2026-09-30 跑出的 64.76% 冠军个体其实是 Track A（react_min，电抗极小点裂变）生成的，Lineage 为 Det_react_min”。AI 助手在未读取网表原件的情况下轻信了该摘要，险些将方案 B（等 Q 顺延 4 节主干）的胜利篡改。
- **机理剖析**：
  1. **上下文压缩失真（Compression Artifacts）**：LLM 摘要模块在压缩多轮对话时，会将“对方案 B 早期缺陷的讨论”错误联想为“方案 B 最终失败”，从而自作聪明地把冠军头衔凭空捏造给方案 A；
  2. **二手信息盲信（Secondary Blind Faith）**：AI 助手开口前未通过工具读取磁盘真实文件，形成了“假摘要指导假回答”的恶性循环；
  3. **拓扑指纹脱节**：忽略了电路结构自带的绝对物理指纹（4 节阶梯 + 2 偏置 + 1 支节只能来自前向顺延，不可能是局部切断插入）。

---

## 核心执行规范与操作清单 (Checklist)

### 1. 摘要与转述零信任原则 (Zero Trust on Summaries)
- **严禁采信摘要断言**：严禁直接引用 `<CONTEXT_SUMMARY>`、`<Previous Session Summary>` 或历史对话中的口头描述作为结论依据；
- **涉核心事实必查盘**：凡遇到以下场景，**必须无条件通过 `view_file` 或相关读取工具查验磁盘原始文件**：
  1. 判定哪个算法、方案或个体是“最优解/冠军”；
  2. 引用关键性能指标（PAE、Pout、Gain、S 参数、元件数量）；
  3. 描述当前电路的具体物理拓扑（节数、微带长宽、支节位置）；
  4. 确认当前运行的工况与频段（Pin、Vds、Target Band）。

### 2. 第一手真值穿透溯源矩阵 (Ground Truth Source Matrix)
判定任何事实时，严格锁定以下第一手源文件：

| 事实类型 | 唯一权威第一手源文件 (Ground Truth) | 核心查验字段 / 内容 |
| :--- | :--- | :--- |
| **输出网络冠军血统与拓扑** | `My_Optimizer/results/01_output_network/best_3port_circuit.net` | 头部 `; Lineage:`、`; Origin Action:` 及元件列表 `MLIN:` 数量 |
| **输出网络指标汇总** | `My_Optimizer/results/01_output_network/output_summary.json` | `"champion_lineage"`、`"pae_weighted"`、`"pae_band_min"` |
| **输入网络冠军与指标** | `My_Optimizer/results/02_input_network/best_input_2port_circuit.net` | 头部注释与 S 参数指标 |
| **当前基准与对标大表** | `docs/research/对照与评价矩阵.md` | 四行体系真实数值（学长基准、滑铁卢对标、当前最新版） |
| **算法全局工况参数** | `My_Optimizer/core/config.py` | `TARGET_BAND`、`PIN_DBM`、`VDS`、`VGS` |

### 3. 物理拓扑指纹自校验机制 (Physical Topology Fingerprinting)
在陈述算法生长机制与电路拓扑时，必须做“拓扑指纹与血统一致性比对”：
- **方案 A 指纹（驻波电抗极小点裂变法 `react_min`）**：
  - 机理：在既有线段中间“切断、分列两旁、插入过渡段”；
  - 拓扑特征：主干微带通常为 2~3 段，网表存在 `TL_main_front`、`TL_main_back` 或插入段，绝不会形成顺延式级联 4 阶阶梯。
- **方案 B 指纹（几何等 Q 轮廓顺延法 `forward_grow`）**：
  - 机理：以当前主干末端为起点，沿着等 Q 阻抗圆前向追加新微带；
  - 拓扑特征：严格呈现 `TL_fwd_1`、`TL_fwd_2`... 顺延递推命名，主干包含 4 节阶梯，总微带数通常为 7 根（4 主干 + 2 偏置 + 1 支节）。
- **指纹冲突熔断**：若发现口头描述与微带拓扑连接结构相违背，**立即以网表连接关系为唯一物理真理**，并在回复中直接纠错！

### 4. 认知偏见脱钩 (Cognitive Bias Decoupling)
- **过程波折 $\neq$ 最终失败**：算法在第 2 步出现阻抗倒挂或性能回撤，属于非线性高维探索的常态，严禁凭此臆断该方案最终不如其他方案；
- **以最终 Pareto 收敛解为准**：任何优劣评判必须严格以仿真收敛后的最终综合得分与实测真值为唯一判据。
