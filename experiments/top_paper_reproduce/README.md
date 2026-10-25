# IEEE T-MTT 2026 顶刊电路图进化技术复刻工程

## 目录结构说明

```
top_paper_reproduce/
│
├── config.py              <-- 【用户参数设置】在这里修改管子最佳负载阻抗 (Z_TARGET)
├── demo_run.py            <-- 【一键运行入口】双击或命令行直接运行此脚本启动优化
│
├── core/                  <-- 【核心算法与仿真引擎】
│   ├── circuit_graph.py       # 无向二部图电路数据结构
│   ├── graph_operators.py     # 生长、剪枝、连续参数微调算子
│   ├── ads_translator.py      # 二部图到 ADS 网表文本编译器
│   ├── ads_simulator.py       # ADS (hpeesofsim) 后台静默极速求解器
│   └── evolutionary_search.py # 遗传算法主循环与精英保留机制
│
├── results/               <-- 【优化成果输出】
│   ├── best_evolved_circuit.net    # 最佳微带电路 ADS 网表 (可直接导入 ADS)
│   └── 最优结果报告_请双击打开.txt  # 中文易读优化数据报表
│
├── runs/                  <-- 【临时工作区】后台仿真缓存，自动生成与清理
└── archive_tests/         <-- 【底层探针与兼容性诊断脚本】
```

## 快速使用

1. 打开 `config.py`，确认目标阻抗（默认已预设为 Cree CGH40010F 在 2.4 GHz 的 $19.666 + j7.542\ \Omega$）；
2. 运行 `demo_run.py`；
3. 优化完成后，到 `results/` 文件夹查看最佳电路尺寸与 S 参数报告。
