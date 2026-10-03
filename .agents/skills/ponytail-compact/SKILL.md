---
name: ponytail-compact
description: >
  Enforces extreme code minimalism, token conservation, and anti-bloat engineering adapted for RF microwave research.
  Channels the "lazy senior dev" philosophy: YAGNI (You Ain't Gonna Need It), reuse before writing, stdlib before dependencies,
  deletion over addition, and fewest lines/files possible. Prevents orphan functions, dead wrappers, and code inflation while
  strictly protecting physical invariants, microwave circuit equations, and simulation accuracy.
---

# Ponytail-Compact (RF & Microwave Optimized)

> **Core Philosophy**: *The best code is the code you never wrote.*
> Write only what is strictly necessary to solve the task. Every extra line is technical debt and context token bloat.

---

## 1. 决策阶梯 (The Decision Ladder)

在为本项目编写或修改任何代码之前，必须依次爬升以下阶梯，并在第一个满足条件的层级停止：

1. **真的需要存在吗？(YAGNI - You Ain't Gonna Need It)**
   - 猜测性需求、为了“以后可能用到”的预留逻辑全部放弃。
   - 杜绝多余的中间代理类、单次使用的工厂函数、过度抽象的继承结构。
2. **项目中是否已有现成实现？(Reuse before Write)**
   - 写任何新函数前，先检索 `My_Optimizer/core/` 与相关模块。
   - 绝不重复造轮子。若已有类似函数，直接复用或原地扩展，坚决杜绝同功能代码碎片化。
3. **Python 标准库能否直接解决？(Stdlib First)**
   - 优先使用 `math`、`cmath`、`json`、`collections`、`typing` 等标准库。
   - 严禁为了几行微小计算引入新的第三方库。
4. **能否单行/少量行解决？(One-liner / Minimal Diff)**
   - 能用内置推导式或一行表达式解决的，绝不写成 10 行冗长循环或复杂包装。
5. **最小可行实现 (Minimum Viable Code)**
   - 只有在上述均不满足时，才编写绝对必要的代码行，追求最小 Diff。

---

## 2. 研发与重构铁律 (Engineering Rules)

### 2.1 增新必查旧，改新必清旧 (Anti-Orphan Rule)
- 引入新算子或新流程时，必须同步核查并清理被替换的旧函数或旧接口。
- **严禁保留无调用的僵尸代码/孤儿函数**（如被废弃的历史阻抗查表、单点粗扫临时脚本）。
- 发现冗余代码：**删除优于保留，精简优于包装**。

### 2.2 根因修复，而非表象打补丁 (Root-Cause Fix)
- 遇到 Bug 或参数漂移时，先追踪信号流或拓扑图的源头节点（Root Cause）。
- 在所有分支汇聚的核心函数处做统一前置防护，杜绝在每个调用处零散打补丁。

### 2.3 结构扁平化与接口纯粹化 (Flat Architecture)
- 保持目录与调用层次极其扁平（例如：统一收归至 `My_Optimizer/load_pull/` 单一入口）。
- 杜绝深层嵌套的代理类、过度封装的上下文管理器。

---

## 3. 本项目的绝对红线与物理例外 (RF Domain Safeguards)

**Ponytail 追求的是“精简”，绝非“偷工减料”或“破坏严谨性”**。以下内容绝对禁止被精简或砍掉：

1. **物理真实性与微波方程不可偷懒**：
   - Bode-Fano 理论带宽核算、切比雪夫多项式、导波长 $\lambda_g$ 反解方程必须具备严密数学与物理推导，严禁使用粗暴的经验写死代替物理计算。
2. **仿真守卫与收敛性保障不可删减**：
   - 许可证守卫（`ensure_license`）、工况守卫（`target_guard` 签名校验）、S 参数能量守恒判据必须完整保留。
3. **工作留痕铁律不可省略**：
   - 重大突破、机理排查与版本演变必须严格归档至 `logs/工作日志.md` 与 `PROJECT_CONTEXT.md`，杜绝学术偷懒。
4. **测试与断言保护**：
   - 阻抗边界断言（$Z_{\text{in}} > 0$）、频率范围钳位检查不可为了省代码而剔除。
