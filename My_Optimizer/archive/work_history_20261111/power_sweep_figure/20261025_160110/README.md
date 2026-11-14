# 阶段四真实五频点功率扫描图

已完成：复用20261025_122542已验证四阶S3P，五频率2.60/2.95/3.30/3.65/4.00 GHz，各Pin0–30dBm、步长1dB，共155个真实HB点。只有ADS补充扫描，没有重跑HFSS；没有插值补点或合成曲线。标称点与固定30dBm基准最大PAE差1.52e-5个百分点，最大Pout差1.76e-6dB。

新图：My_Optimizer/results/04_em_filleted_validation/stage4_power_sweep_response_4quad.png及.pdf。
新数据：同目录em_power_sweep.json；原始.net/.ds/stdout/stderr在power_sweep_runs/。JSON记录每组原件SHA、源摘要SHA、阶数、功率范围、逐点数据与标称差值。已经再次用dsdump读取全部原始数据，155点完全相符。

布局：12.8×9.2英寸，300dpi，顶部共享图例，增大行列间距；(a)Gain vs Pout，(b)PAE vs Pout，(c)Pout vs Pin，(d)Pdc vs Pout。曲线按Pin递增顺序连接真实样本，不按Pout重新排序。

旧频率横轴图stage4_fixed_drive_response_4quad.png/.pdf已从当前results目录删除，历史冻结归档保留。固定驱动出图函数已删除；tools/figure_sources/results/Fig06_Large_Signal_HB/draw_fixed_drive.py更换为draw_power_sweep.py。正式pipeline阶段四完成后显式调用collect_sweep=True补扫并出新图；独立重画默认不调用求解器。当前根摘要仍为五阶PAUSED历史，不替换其指标；本次显式选择冻结四阶摘要生成图。

仅重画本次已保存曲线（不求解）：
python -B My_Optimizer/core/stage4_plotter.py --source-summary archive/stage4_fourth_order_20261025_122542/My_Optimizer/results/04_em_filleted_validation/em_filleted_summary.json

显式补扫（仅ADS，不HFSS）：在上述命令增加--collect-sweep。

修改了出图模块与阶段四出图调用，旧前三阶段全源码签名会按既有严格守卫判为过期；没有重签或放宽。图形重画使用逐项网表/原始S3P/完整摘要/扫描原件验证，不声称重新完成前三阶段。后续从头运行会按新源码建立正常签名。冻结论文正文、PDF及历史论文图未修改。

检查：5项绘图一致性回归＋7项阶段四回归通过；4份AST；单页PDF；42份既有数值/网表/S3P/配置原件SHA不变。已核验PNG排版。实际补扫10.30秒，许可首次未就绪，正常本机权限自愈后完成；未绕过许可证守卫。
