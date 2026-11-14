# 结果图片一致性修复记录

完成时间：2026-10-24 17:59 (GMT+8)。范围为 `My_Optimizer/results` 全部图片。

## 当前交付物与来源

| 图片 | 来源及本轮处理 |
|---|---|
| `01_output_network/best_output_3port_structure.png` | 原始 `best_3port_circuit.net`；物理视图复用共享铜箔，包含原模型的三通区域；原理图及表格使用 MLIN 净长 |
| `02_input_network/best_input_3port_structure.png` | 原始 `best_input_circuit.net`；移除独立拼贴、任意焊盘/位置，改绘共享模型与真实节点连接 |
| `03_joint_evaluation/input_layout.png` | 原始阶段三输入网表；共享铜箔与内孔，尺寸表保留六位小数 |
| `03_joint_evaluation/output_layout.png` | 原始阶段三输出网表；同上 |
| `03_joint_evaluation/joint_layout.png` | 当前阶段三两份网表；显示同一布局定义及原始 MLIN 尺寸 |
| `04_em_filleted_validation/filleted_em_layout.png` | 与本次 HFSS attempt 逐字节一致的 `board_geometry.json`；保留内孔与端口参考面，不标作加工/制造定稿 |
| `04_em_filleted_validation/stage4_fixed_drive_response_4quad.png` / `.pdf` | 阶段四 `em_filleted_summary.json.results`，与本次 `ads_points.json` 完全一致；源网表、S3P 指纹通过检查，按保存频点显示固定 30 dBm 驱动结果 |

## 已纠正的问题

1. 阶段一旧图遗漏三通中心铜箔，出现支路半宽接触；旧图还把包含接头参考面延长量的中心距当作 MLIN 净长。现在绘制共享模型的原始多边形，尺寸取原始 MLIN；没有增加或修改模型铜箔、改变 W/L 或移动挂载位置。
2. 阶段二原先另算物理位置并使用固定器件/接口尺寸。现与共享几何一致，器件连接用蓝色虚线表示，未把它画成导电铜箔；并联 R/C 保持并联。
3. 三个阶段的物理视图共用 `draw_copper_polygons`，内孔使用真实路径留空；不再以白色矩形或补铜掩盖几何。接头模型与具体工艺/电磁行为的有效性仍需另行验收。
4. 阶段四原 `em_dynamic_curves.json` 虽与摘要末端值吻合，但未在当前运行/工作/整理归档目录中找到相应10–30 dBm扫描原始数据或源签名，不能确认整个扫描曲线。旧图、旧缓存及制造图已移入本审计目录 `retired/`，没有断言这些曲线必然为伪造。现只显示可核对的五频点固定驱动结果，不用它们推算饱和或动态压缩曲线。
5. 阶段四出图成为纯读取/绘图操作；缺少或不匹配的来源直接报错，不自动启动扫描，不静默沿用旧缓存，不同步改写冻结论文。

## 验证

- 7张PNG均检查来源指纹并逐张查看；PDF为1页，已用Poppler渲染并查看。
- 4项无求解器回归通过：阶梯三通完整图形/MLIN净长、内孔像素留空、旧缓存被忽略及变更网表被拒绝、每个绘制曲线点与保存结果相同。
- 127份保护文件的SHA-256无变化，覆盖当前结果网表、数值摘要、S3P/AEDT、配置、接头契约及正式论文资产。未重签旧结果，也没有重新认定或改变性能。
- 未运行训练、ADS/HFSS求解或Git提交/推送。

逐文件检查、图源指纹及备份索引见同目录 `audit.json`；原图和原代码见 `before/`。
