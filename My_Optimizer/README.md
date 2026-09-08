# My_Optimizer (我的优化算法)

> **研究项目**：基于物理约束图进化与连续轮廓协同的 Drain–RF–VDD 功放网络全自动设计  
> **核心突破**：**创新点二（Drain–RF–VDD 三端口一体化图模型与图拓扑不变量硬约束）**  
> **定位**：独立专属算法层（与早期 `top_paper_reproduce` 顶刊复刻彻底解耦）

---

## 一、 目录架构说明

```
My_Optimizer/
├── config.py                     # 集中参数配置文件 (目标阻抗、频段、供电电压、算法超参数)
├── demo_run.py                   # 【一键运行】启动三端口电路图进化优化 (快速S参数模式，输出至 results/baseline_sparam/)
├── run_dual_fidelity_evolution.py# 【一键运行】启动双保真度 S+HB 级联闭环驱动演化 (大信号真值驱动，输出至 results/proposed_dual_fidelity/)
├── run_hb_evaluation.py          # 【一键运行】对指定微带网络执行真实芯片大信号 HB 仿真
├── compare_ablation.py           # 【一键运行】生成消融实验同台竞技图表 (Ideal vs Baseline vs Proposed)
├── open_ads_gui.py               # 【一键运行】自动拉起 ADS 2020 图形界面查看波形与原理图
├── test_invariants.py            # 【单元测试】校验三大图拓扑不变量硬约束引擎
├── core/                         # 核心算法模块层
│   ├── circuit_graph.py          # 三端口无向二部图数据结构与图拓扑不变量引擎 (I_DC-Pass, I_DC-Block, I_RF-Bypass)
│   ├── graph_operators.py        # 基础拓扑生长、剪枝、退火参数变异
│   ├── physics_guided_operators.py# 【创新点一】物理敏感度导向生长、二次谐波陷阱、能流死区剪枝与不变量免死保护
│   ├── multi_fidelity_evaluator.py# 【创新点四】双保真度 S+HB 级联门禁评估器
│   ├── ads_translator.py         # 3-Port ADS 网表编译器 (支持微带、集中电容与全局参考地)
│   ├── ads_simulator.py          # 快速 S 参数仿真器 (毫秒级频域评估)
│   ├── ads_hb_simulator.py       # 大信号谐波平衡 (HB) 求解器 (移除理想 Choke，微带直接供电)
│   ├── evolutionary_search.py    # 遗传算法进化主循环
│   └── plotter.py                # 学术四合一全景图表绘制
├── results/                      # 规范化分槽成果目录
│   ├── baseline_sparam/          # 【对照组 A】仅小信号 S 参数演化成果 (demo_run.py)
│   ├── proposed_dual_fidelity/   # 【创新组 B】双保真度 S+HB 闭环演化成果 (run_dual_fidelity_evolution.py)
│   └── ablation_comparison/      # 【消融同台】Ideal vs Baseline vs Proposed 同台竞技图与报告 (compare_ablation.py)
└── runs/                         # ADS 仿真后台执行缓存目录 (包含 CGH40_r6 模型配置)
```

---

## 二、 核心创新壁垒（为什么区别于他人论文）

1. **物理敏感度与非线性态导向的自适应生长与剪枝（创新点一）**：
   - 阻抗失配梯度引导并联电容枝节与阶梯变换微带生长；
   - 时域动态波形反哺，针对 $2f_0$ 自动生长 $\lambda/4$ 短路谐波陷阱（Class-F 模式导向）；
   - 射频能流死区与盲肠支路概率剪枝，直流供电大电流通道享有图论“绝对免死保护”。
2. **三端口一体化联合生长与图拓扑不变量硬约束（创新点二）**：
   - 彻底淘汰理想电感，将 28V 直流馈电、隔直电容、射频旁路接地电容纳入图联合自适应演化；
   - $\mathcal{I}_{\text{DC-Pass}}$、$\mathcal{I}_{\text{DC-Block}}$、$\mathcal{I}_{\text{RF-Bypass}}$ 确保生成图个体 100% 具备物理可行性与加工安全性。
3. **宏观电路图进化 + 微观 CSTL 连续轮廓双层协同（创新点三）**：
   - 宏观拓扑定骨架，微观傅里叶连续轮廓消除阶梯不连续电磁寄生损耗。
4. **双保真度 S+HB 级联闭环驱动演化架构（创新点四）**：
   - Stage 1 小信号 S 参数超轻量门禁（<0.02s 阻断 80% 劣质图） + Stage 2 大信号非线性 HB 精英深度驱动（真实 PAE、Pout），首次攻克非线性 HB 深度内嵌的算力与收敛瓶颈！

---

## 三、 快速使用指南

### 1. 运行不变量单元测试
```bash
python test_invariants.py
```

### 2. 运行双保真度 S+HB 级联闭环驱动演化 (本方案核心创新，大信号真实驱动)
```bash
python run_dual_fidelity_evolution.py
```
运行完成后，算法自动在内循环评估真实非线性 PAE/Pout，成果独立保存至 `results/proposed_dual_fidelity/`。

### 3. 运行传统快速 S 参数图进化 (滑铁卢顶刊同款对照组)
```bash
python demo_run.py
```
运行完成后，成果独立保存至 `results/baseline_sparam/`。

### 4. 运行消融实验同台竞技对标 (IEEE 论文核心图表生成)
```bash
python compare_ablation.py
```
一键对标 `Ideal LC` vs `Baseline S-param` vs `Proposed Dual-Fidelity`，并在 `results/ablation_comparison/` 生成同台对比四合一曲线图与分析报告！

### 5. 运行指定拓扑的大信号 HB 全功率扫描 (Pin = -10 ~ 33 dBm)
```bash
python run_hb_evaluation.py          # 自动评估最新成果
# 或指定槽位:
python -c "import run_hb_evaluation; run_hb_evaluation.run_hb_evaluation(target='proposed')"
python -c "import run_hb_evaluation; run_hb_evaluation.run_hb_evaluation(target='baseline')"
```

### 6. 在 ADS 图形界面中查看原理图与瞬态波形
```bash
python open_ads_gui.py
```
一键打开 ADS 2020 软件，直接载入工程查看原理图与波形！
