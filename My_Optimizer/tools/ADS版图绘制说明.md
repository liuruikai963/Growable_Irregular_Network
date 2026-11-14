# ADS 导出版图绘制

入口 `ads_dxf_layout.py` 读取 ADS ASCII DXF、同次原理图网表及经核对的摆放配置，输出左右等比例 PNG、仅含铜图的派生 DXF 和来源记录。网格位于铜图下方；图中 0402 器件为 1.0×0.5 mm 标称本体，不含焊盘和接地。脚本不运行 ADS/HFSS，也不验证可制造性。

本次 liu_final 复现示例（在项目根目录运行）：

```powershell
python My_Optimizer/tools/ads_dxf_layout.py --dxf work/hfss_ads_dxf/liu_final_corrected_20261110.dxf --netlist work/hfss_ads_dxf/liu_final_legacy_evidence/netlist.log --placement My_Optimizer/tools/ads_layout_liu_final_placement.json
```

默认直接输出到 `My_Optimizer/results/04_em_filleted_validation`，以固定文件名覆盖上一套预览、派生 DXF、来源记录和摆放配置；若需要单独检查，可显式传入 `--output` 指定其他目录。运行前会核对输入与摆放配置，新的设计仍需先准备匹配的配置。

摆放配置中记录 DXF 与网表 SHA-256、输入输出分组、每个块的平移量、0402 本体位置以及视图范围。程序核对来源、MLIN 与网表的宽长、元件集合、单位、块缩放和轮廓；不匹配即停止。MTEE 轮廓保留 DXF 原始几何，但程序尚不能证明其端口连通性。

此配置只对应本次已审核的导出。新设计不能直接套用此配置；需要基于新 DXF 与网表逐项核对并重新建立摆放配置。自动识别网络连接和求解摆放尚未实现，不能声称新设计已自动完成布局。物理焊盘、接地与可制造性仍需另行设计验证。
