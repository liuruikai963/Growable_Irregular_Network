---
name: scientific-figure-making
description: Publication-ready scientific figure making system for IEEE Transactions and Nature-indexed journals, adapted from Yale Chen Liu's figures4papers framework. Covers semantic palettes, multi-metric radar charts, ablation bars, and spine-cleaned compact layouts for RF/microwave power amplifiers.
---

# Scientific Figure Making Skill (顶刊学术图表自动化生成与视觉设计技能)
> 融合自耶鲁大学 Chen Liu 开源项目 figures4papers 与微波功率放大器 IEEE T-MTT 专属科研场景。

## 1. 核心目标
本技能旨在将国际顶刊（Nature Machine Intelligence, IEEE Transactions on Microwave Theory and Techniques）的视觉设计哲学与配色规范全面注入本项目，彻底杜绝 Matplotlib 默认生成的学生作业感，为论文提供信息密度高、视觉冲击力强、印刷级无损矢量图表。

## 2. 顶级期刊语义配色体系 (Semantic Palette)
严格遵循语义化色彩逻辑，严禁随机取色：
- Anchor Blue (#0F4D92 / #3775BA)：固定用于 本文提出方法 (Proposed / This Work)
- Performance Green (#8BCF8B / #AADCA9)：用于展现效率提升、增量正收益
- Contrast Warm Red (#B64342 / #E9A6A1)：用于对比竞品与传统基准 (如 Chen 2026, He 2026)
- Neutral Support Gray (#767676 / #CFCECE)：用于参考线、无源损耗、背景柱与网格
- Accent Gold (#D4AF37 / #FFD700)：用于突出最高指标、峰值标记或最优解边界

## 3. 四大核心微波科研图表模式 (Microstrip & PA Patterns)
1. 多流派综合性能多维雷达图 (Radar Benchmark Chart)
2. 消融实验多指标定量柱状图 (Ablation Multi-Metric Bar Plots)
3. 500 次蒙特卡洛容差良品率区间图 (Composition Breakdown)
4. 多频点大信号 HB 功率扫描曲线 (Spine-Cleaned Dynamic Curves)

## 4. 出版级导出铁律
- 标准分辨率：dpi=300（矢量排版），关键细节可用 dpi=600；
- 输出路径：统一保存在 paper_draft/figures/ 或 My_Optimizer/results/；
- 紧致裁剪：fig.tight_layout(pad=1.5) 结合 bbox_inches=tight。
