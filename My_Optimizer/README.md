# My_Optimizer (三阶段端到端功放自动综合与演化系统)

> **项目负责人**：柳锐凯  
> **核心架构**：基于大信号非线性真值与物理失配导向的 Drain–RF–VDD 功放网络全自动生长与联合对标系统  
> **工作频段**：1.8 – 3.6 GHz (覆盖 5 个黄金特征频点：1.80, 2.25, 2.70, 3.15, 3.60 GHz)  
> **额定工况**：$V_{\text{DS}} = 28\text{ V}$, $V_{\text{GS}} = -2.8\text{ V}$, $P_{\text{in}} = 30.0\text{ dBm}$ (CGH40010F 真实器件模型)

---

## 一、 根目录文件时序架构 (严格对应研发逻辑与 Windows 文件排序)

在 Windows 资源管理器中按名称升序排列，文件天然锁定在标准的研发执行时序：

```text
My_Optimizer/
├── config.py                 # 1. 全局配置单一事实源 (频段、偏置、驱动功率、衬底参数、算法超参)
├── pipeline_launch.py        # 2. 【启动全流程】端到端一键点火启动 (自动顺序串联三大阶段，支持断点续跑与就地刷新)
├── pipeline_stage1_output.py # 3. 【阶段一：输出】输出三端口网络自生长联合演化 (Drain-RF-VDD 拓扑涌现与偏置低 Q 吸收)
├── pipeline_stage2_input.py  # 4. 【阶段二：输入】输入二端口网络物理失配自生长 (基于共轭栅极阻抗与 Bode-Fano 限自动匹配)
├── pipeline_stage3_joint.py  # 5. 【阶段三：联合】真实双网合体大信号 HB 联合评测 (5频点全波大信号真值、刷新 IEEE 对标大表)
├── README.md                 # 6. 本架构与使用说明规范文档
│
├── core/                     # 底层物理模型、大信号仿真器与拓扑算子库
├── results/                  # 规范化分槽成果目录 (严格按 01-05 研发逻辑时序编号，就地覆盖不累计)
├── runs/                     # ADS 2020 仿真瞬态工作区与网表临时目录
├── tests/                    # 单元测试与物理不变量校验
└── tools/                    # 辅助脚本、对标图生成器与提取工具
```

---

## 二、 results/ 成果目录划分与标准产出

`results/` 下所有成果按 01 至 05 研发逻辑时序编号，每次执行流水线均**自动就地覆盖旧数据，杜绝历史文件堆叠与版本冗余**：

```text
results/
├── 01_output_network/          # 【输出三端口】最新演化成果
│   ├── best_3port_circuit.net  # 阶段一最优输出三端口微带网表 (Drain-RF-VDD)
│   ├── best_output_3port_structure.png # 高分辨率电路结构原型图
│   ├── output_skeleton.net     # 最简单主干物理初始骨架网表
│   ├── output_skeleton.png     # 初始骨架结构图
│   └── output_summary.json     # 阶段一演化摘要与性能指标
│
├── 02_input_network/           # 【输入三端口】最新演化成果
│   ├── best_input_network.net  # 阶段二最优输入三端口微带网表 (50Ω -> 栅极 + 栅偏置)
│   ├── best_input_3port_structure.png  # 高分辨率输入匹配电路结构原型图
│   ├── input_skeleton.net      # 输入最简单主干初始骨架网表
│   ├── input_skeleton.png      # 输入初始骨架结构图
│   └── input_summary.json      # 阶段二演化摘要与 S11 性能指标
│
├── 03_joint_evaluation/        # 【双网合体大信号联合评测】
│   ├── joint_eval_report.txt   # 双网合体 5 频点真实大信号 HB 评测详报 (PAE, Pout, Gain)
│   └── joint_eval_summary.json # 联合评测结构化量化数据
│
├── 04_reports_and_figures/     # 【报告与出版级图表】
│   └── benchmark_table_latest.png # IEEE Transactions 顶刊标准三线对标大表高清图片
│
└── 05_benchmarks/              # 【学术标杆基准库】
    └── benchmarks_database.json# 杭电 He 等、滑铁卢 Chen 等学术文献基准数据集
```

---

## 三、 快速运行指南

### 1. 一键运行全流程 (强烈推荐)
从阶段一演化到阶段三合体评测，端到端全自动运行：
```bash
python pipeline_launch.py
```
*支持参数：*
- `--force-all`：强制全量重新演化 Stage 1、Stage 2、Stage 3（忽略已有中间结果）；
- `--stage <1|2|3>`：仅运行指定单阶段；
- `--force-stage <1|2|3>`：强制重跑指定单阶段并就地覆盖。

### 2. 独立运行各个阶段
- **仅运行阶段一（输出三端口网络自生长演化）**：
  ```bash
  python pipeline_stage1_output.py
  ```
- **仅运行阶段二（输入二端口网络自适应匹配演化）**：
  ```bash
  python pipeline_stage2_input.py
  ```
- **仅运行阶段三（双网合体大信号评测与刷新对标大表）**：
  ```bash
  python pipeline_stage3_joint.py
  ```

---

## 四、 核心学术与工程设计原则

1. **绝对拒斥人为修补（Autonomous Growth）**：
   输入与输出网络均严格从最简 1 根单主干物理骨架起步，多节阶梯变换与微带支节完全由带内失配自发涌现，捍卫 IEEE Transactions 顶级学术纯粹性。
2. **大信号非线性真值驱动（Large-Signal Fidelity）**：
   摒弃纯线性 S 参数近似代理，关键适应度计算与合体测试全面内嵌 Keysight ADS 真实非线性谐波平衡 (HB) 与真实 CGH40010F 非线性晶体管模型。
3. **就地覆盖与清爽整洁（Zero Clutter）**：
   执行过程自动更新规范分槽文件，严禁产生零碎临时脚本与乱码冗余，保持工业级工程整洁度。
