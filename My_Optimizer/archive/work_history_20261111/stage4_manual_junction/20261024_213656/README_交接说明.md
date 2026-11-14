# 阶段四连接矩形独立试验：交接说明

状态：仅生成文件并通过几何/脚本静态检查，未运行HFSS或ADS。没有现成.aedt工程；运行下面的建模脚本后才会创建。

## 本次具体做什么

读取本目录frozen_output.net（阶段三最终输出网）和frozen_input.net，复用现有共享三通矩形：沿主干尺寸=支路根宽，垂直主干尺寸=max(两侧主干宽度)，矩形在原节点居中，与微带合并，再应用既有倒圆角。没有额外补第二块铜、移动支路、修改冻结网表W/L/拓扑或改变前三阶段算法。

重要事实：本目录board_geometry.json与当前results/04_em_filleted_validation/board_geometry.json完全相同，SHA256均为afbb5671eb373ab0cab28438abd44592726e7498317a2f3f31ec63f9a1cb21e7。因此此前保存的阶段四也已包含此矩形。不能把重跑结果称为新增接头铜带来的性能改善；此次是同几何独立复验。

此处使用阶段三最终尺寸，不是阶段一截图尺寸。模型仍未证明与ADS原生MTEE_ADS完全等效。

## 文件

- layout_preview.png：直接由本次HFSS铜箔多边形生成的预览。
- board_geometry.json：实际铜箔外边界、内孔、三个端口与板边界。
- solve_output_3port.py：AEDT内置IronPython脚本，建模、保存工程、求解并导出S3P和收敛记录。
- build_output_3port.py：同一模型，只建模和保存，不求解。可先在HFSS GUI中通过Tools > Run Script执行，检查工程再手动分析。
- frozen_output.net / frozen_input.net：本试验冻结的阶段三网表。
- ads_runs/output_em_*.net：五个频点的ADS回接网表，引用本目录将来生成的S3P。
- run_ads_after_hfss.py：HFSS成功完成后才运行，检查冻结文件和源码指纹、S3P有效性/覆盖/被动性/互易性以及自适应收敛，随后顺序运行五点ADS HB；失败即抛错停止，保留现场。
- preparation_manifest.json：文件/源码/模型指纹、工况、矩形边界和检查结果。
- stage3_reference_summary.json：历史阶段三原摘要，只作原始记录，不改签名。

## 给另一个AI的运行步骤

这是用户授权的独立历史网表阶段四试验，不代表当前源码已重新完成前三阶段。不要重签或修改历史阶段三摘要，不要执行正式pipeline_stage4_em_filleted.py绕过其reusable_result，也不要改原始导师工程。按本包脚本直接建立独立HFSS模型。

1. 保持文件夹路径不变（生成脚本内嵌绝对路径），检查许可证和配置；先查看layout_preview.png。
2. 选择一种方式：在HFSS 2023 R1中执行build_output_3port.py建模后手动分析/导出；或用下面PowerShell命令执行solve_output_3port.py完成建模和求解。

```powershell
& 'D:\study\scientific research\HFSS\AnsysEM\v231\Win64\ansysedt.exe' -ng -RunScriptAndExit 'D:\study\research\project\HFSS\Growable_Irregular_Network\work\stage4_manual_junction\20261024_213656\solve_output_3port.py'
```

如用手动分析方式，必须导出与solve_output_3port.py同设置的Setup1收敛报告到convergence.csv，以及Setup1:Sweep1的完整3端口S参数到Filleted_Stepped_3Port.s3p。不要把其他工程或旧结果复制冒充本轮数据。HFSS脚本如报错应暂停并保留完整日志。

3. 全波通过后执行：

```powershell
$env:PYTHONIOENCODING='utf-8'
python -B -u 'D:\study\research\project\HFSS\Growable_Irregular_Network\work\stage4_manual_junction\20261024_213656\run_ads_after_hfss.py'
```

该后处理会调用现有ADS许可证守卫；如执行环境无法访问本机许可，换到用户可正常运行的本机终端，不能删除许可证检查。它不会修改正式results或pipeline状态，结果保存在本目录manual_ads_points.json与manual_em_hb_summary.json。

## 端口和求解条件

P1=Drain，P2=隔直电容前RF端，P3=VDD，均50Ω。不是图中带外置隔直电容后的RF端，也不是S9P。
基板Er=3.66、H=0.762 mm、铜厚0.035 mm；输入网/晶体管/理想外置电容留在ADS，不在HFSS重复画。
输出EM覆盖2.6–20 GHz，步长0.05 GHz；自适应频率20 GHz，MaxDeltaS=0.02，最多12轮，要求连续2轮收敛。固定输入30 dBm，HB阶数5，五频点2.60/2.95/3.30/3.65/4.00 GHz。
HFSS输出整体替代输出MLIN/MTEE，不重复计算输出接头；直流沿用已有RF/DC分路及有限铜阻。电容是冻结网表中的理想集总模型，器件型号注释不意味着已接入厂商模型。

## 已完成与未完成

已完成：共享几何碰撞/间距检查、一个铜箔岛、两个支路根部全宽接触、倒圆角后全部端口面完整接触；建模/求解脚本和ADS入口通过Python语法检查；五份HB网表无重复OUT微带/MTEE；图源与JSON一致。
未完成：原生HFSS建模执行、端口验收、网格收敛、S3P、真实ADS HB与本轮性能；也未做官方接头等效验证。

不要将生成文件或几何检查通过报告为HFSS仿真成功。只运行一次，任一求解/验收失败暂停汇报。
