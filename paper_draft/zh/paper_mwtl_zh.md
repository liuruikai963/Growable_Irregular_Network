# 基于阻抗轨迹引导的宽带功率放大器<br>匹配网络自主生长方法

**作者**：柳锐凯 (Ruikai Liu)
**单位**：杭州电子科技大学电子信息学院，浙江 杭州

### 摘要

本文提出一种基于阻抗轨迹导向的宽带功率放大器匹配网络自主生长方法。该方法以无向二部图表示输入、输出匹配网络，无需预设模板，除固定外围接口与集总器件外，内部主干、开路支路与偏置微带均按多频失配自适应生长。针对父代网络待扩展节点，算法提取等效两端口 $S$ 参数解析预测子代候选的多频阻抗位移，依据目标方向与瓶颈频点提前剪枝背离分支，避免冗余仿真。两侧并行收敛后接入晶体管联合优化尺寸。基于 CGH40010F，3 小时内完成 2.6–4.0 GHz（42.4% 带宽）功放设计，版图场路仿真获 40.09–42.80 dBm 输出功率、53.59%–67.87% 功率附加效率（PAE）与 10.09–12.80 dB 增益。

**关键词**—宽带功率放大器、匹配网络、无向二部图、阻抗轨迹引导、自主生长。

## 第一章 引言 (INTRODUCTION)

宽带高效率功率放大器（PA）是无线通信前端的核心部件，其性能高度依赖输入、输出匹配网络 [1]。宽带匹配需同步满足多频基波源、负载阻抗目标，并兼顾直流馈电与射频隔离 [2]；但晶体管最佳阻抗随频率剧变，偏置支路亦引入高频负载效应。传统阶梯线、L/Π/T 网络及渐变线受限于固定骨架与有限自由度，难以在全带内贴合目标轨迹 [3]。

为突破模板限制，轮廓叠加传输线（CSTL）[4]、傅里叶闭合轮廓 [5] 与多边形演化 [6] 通过边界变形抑制阶梯寄生，但连接骨架仍需人工预设，无法自主决定节数与支路挂点。像素化与碎片化网格 [7]、[8] 释放了几何自由度，却面临变量维数高、缺乏电路拓扑语义的问题。

一维序列枚举 [9] 与电路图演化 [10] 实现了无模板拓扑搜索，却依赖先生成、再完整仿真的事后筛选范式。由于在高维搜索空间中缺乏多频物理方向启发，大量算力耗散于背离目标的冗余评估，且难以协调宽带各频点的阻抗旋转冲突。

为此，本文提出基于阻抗轨迹导向的匹配网络自主生长方法：以无向二部图承载主干、支路与偏置扩展，每步扩展前利用父代等效两端口 $S$ 参数解析预测子代多频阻抗位移，按目标方向与瓶颈失配预剪枝背离分支，再经 ADS 校核并反馈实时轨迹维持多路线并行演化，最终接入晶体管联合精调尺寸。基于 CGH40010F，3 小时内完成 2.6–4.0 GHz 宽带功放综合并经版图场路验证。

## 第二章 阻抗轨迹引导的匹配网络自主生长方法 (PROPOSED METHOD)

图 1 给出了功放架构：晶体管封装、隔直与旁路电容及输入 RC 稳定电路预先固定，两处红色虚线框为匹配网络自主生长区，两处蓝色截面标出栅极与封装漏极参考面。

<div style="display: flow-root; break-inside: avoid;">
![图1. 功放的固定接口、自主生长区域与两处器件参考截面。](figures/Fig_V41_Regions.png)
</div>

图 2 给出了自主生长的三阶段闭环。阶段一完成二部图初始化及两处参考面的源、负载牵引目标提取；阶段二利用无源目标解耦特性，并行开展双侧轨迹导向生长与预剪枝直至达标；阶段三合并两侧拓扑与晶体管，经 CMA-ES 驱动谐波平衡（HB）联合精调尺寸，随后以 Momentum 场路仿真终验。

<div style="display: flow-root; break-inside: avoid;">
![图2. 阻抗轨迹引导的宽带功率放大器匹配网络自主生长总体框架。](figures/Fig_V41_Framework_Pipeline.png)
</div>

### A. 网络映射与多频目标

两处生长区分别映射为无向二部图 $\mathcal G=(\mathcal V_N\cup\mathcal V_C,\mathcal E)$。如图 4 左侧所示，连接节点 $\mathcal V_N$ 表示端点或交汇点，元件节点 $\mathcal V_C$ 表示微带段，边 $\mathcal E$ 仅连异类节点；主干 $\mathrm{TL1}$、$\mathrm{TL2}$ 与支路 $\mathrm{TL3}$ 汇于 $\mathrm{N2}$，对应版图微带三通 $\mathrm{MTEE}$。该映射将导体与连接解耦，使主干延伸、支路挂接与偏置馈电统一为局部图扩展算子，并从结构杜绝悬空线或短接。

生长方向由多频阻抗目标约束。本文经源、负载牵引 [2] 在图 1 两处蓝色参考面获取各频点合格样本集 $\mathcal R_m$。以图 3 输出参考面为例，阻抗 $Z_m$ 落入同色区即达标；对照右上放大框，红点 $Z_m$ 到同频最近目标黑圈 $Z_t$ 的箭头长度，即为第 $m$ 频点的 Smith 圆图失配距离 $d_m$：

<div style="display: flow-root; break-inside: avoid;">
$$
d_m=\min_{Z_t\in\mathcal R_m}|\Gamma(Z_m)-\Gamma(Z_t)| \tag{1}
$$
</div>

其中 $\Gamma$ 为 $50\,\Omega$ 归一化反射系数。因宽带性能受制于最差频点，算法按极小极大准则聚焦 $\max_m d_m$，优先拉动瓶颈频点收敛。

<div style="display: flow-root; break-inside: avoid;">
![图3. 输出侧多频目标阻抗与距离评价。不同颜色分别对应 2.60、2.95、3.30、3.65 与 4.00 GHz 五个频点的合格阻抗样本，各频点颜色见图内图例；插图以示意当前阻抗说明到同频最近目标样本的距离 $d_m$。](figures/Fig_V41_Target_MD.png)
</div>

### B. 阻抗轨迹导向的生长算子

每轮生长需评估主干延伸、开路支路与偏置微带三类候选（分别承担匹配、并联调抗与直流馈电）。若对每组 $(W,L)$ 均重跑完整仿真，开销将急剧膨胀。为此引入等效两端口解耦，端口配置如图 4(a)–(c) 所示：实线为父代网络，虚线为待接入子代候选。

端口 A 固定于器件参考面，端口 B 置于接入节点（主干从末端延伸，支路与偏置从主干节点接入）。父代确定后，A、B 间既有结构（支路与偏置情形含右侧既有主干及 $50\,\Omega$ 端口）对应固定散射矩阵 $[S]$；更换候选尺寸仅更新端口 B 端接反射系数 $\Gamma_{\mathrm B}(W,L)$，不改变 $[S]$。

每个待生长节点只需一次两端口 ADS 仿真提取多频 $[S]$。给定 $(W,L)$，由微带解析模型 [11] 算得 $Z_c(W)$ 与 $\beta(W)$；结合末端边界（主干接隔直电容与 $50\,\Omega$ 端口、开路支路开路、偏置经旁路电容射频短路）求得 $\Gamma_{\mathrm B}(W,L)$，再经式 (2) 解析映射得参考面反射系数 $\Gamma_{\mathrm A}$：

<div style="display: flow-root; break-inside: avoid;">
$$
\Gamma_{\mathrm A}=S_{11}+
\frac{S_{12}S_{21}\Gamma_{\mathrm B}}{1-S_{22}\Gamma_{\mathrm B}}. \tag{2}
$$
</div>

该解析代理映射免去重复 ADS 仿真，削减比例见第 III 章实测。

固定 $W$、改变无耗线长 $L$ 时，$\Gamma_{\mathrm B}$ 经式 (2) 映射后在参考面上描出圆弧。图 5 中，主干沿等反射系数幅度圆旋转，开路支路与射频短路偏置支路均呈并联纯电纳，沿等电导圆移动。同频同线宽下，理想开、短路的终端反射系数相位相差 $180^\circ$，等效线长相差四分之一导波波长。

偏置支路虽共用式 (2) 映射，但核心职责是直流馈电与射频扼流，故优先以全带低射频加载与高隔离度为目标，再兼顾参考面失配，仅在单段余量不足时按需级联，与承担阻抗变换的主干和开路支路明确分工。

记式 (2) 算得的第 $m$ 频点参考面反射系数为 $\Gamma'_m$。为免盲目全仿真，算法在第 $m$ 频点以 $\Gamma_{t,m}-\Gamma_m$ 为目标方向、$\Gamma'_m-\Gamma_m$ 为候选位移，由式 (3) 计算方向内积做预剪枝：

<div style="display: flow-root; break-inside: avoid;">
$$
p_m=\operatorname{Re}\left\{
(\Gamma_{t,m}-\Gamma_m)^*(\Gamma'_m-\Gamma_m)
\right\}. \tag{3}
$$
</div>

<div style="display: flow-root; break-inside: avoid;">
![图4. 等效两端口仿真端口及候选微带的接入位置。（a）主干延伸。（b）开路支路。（c）偏置接入。左侧为无向二部图，右侧为微带线原理图；Port A 位于器件参考面，Port B 位于候选结构的接入位置。](figures/Fig_V41_Probe_Candidates_3Rows.png)
</div>

图 5 中，$p_m<0$ 表示位移在该频点背离目标。多频剪枝还需考虑各瓶颈频点的失配增量。

宽带各频点常存在方向冲突，且离散牵引网格在不同阻抗处对应不同的反射系数尺度。为此，将步长 $\Delta Z$ 的网格半对角线 $\Delta Z/\sqrt{2}$ 经反射系数一阶导数折算为 Smith 圆图等效容差 $\varepsilon_m=\frac{2Z_0}{|Z_{t,m}+Z_0|^2}\cdot\frac{\Delta Z}{\sqrt{2}}$（$Z_0=50\,\Omega$，$Z_{t,m}$ 为最近目标样本），结合 $d_m$ 由式 (4) 定义归一化超差 $e_m$ 及全带最大值 $E_{\max}$：

<div style="display: flow-root; break-inside: avoid;">
$$
e_m=\frac{\max(0,d_m-\varepsilon_m)}{\varepsilon_m},\quad
E_{\max}=\max_m e_m. \tag{4}
$$
</div>

<div style="display: flow-root; break-inside: avoid;">
![图5. 主干与开路支路的方向预剪枝示意。（a）主干延伸，灰色圆为等反射系数幅度圆。（b）开路支路接入，灰色圆为等电导圆。棕黄色虚线为目标方向，青绿色实线和暗红色虚线分别表示该频点上 $p_m\ge 0$ 和 $p_m<0$ 的位移。](figures/Fig_V41_Guided_Candidates.png)
</div>

对同侧同类算子，取预测与 ADS 仿真的最大反射系数偏差为裕量 $\delta$，配对样本不足 3 个时不剪枝。父代中满足 $e_m>0$ 且 $(E_{\max}-e_m)\varepsilon_m\le\delta$ 的频点构成瓶颈集。记子代预测失配距离为 $d'_m$。仅当瓶颈集非空且各点均满足 $p_m/d_m<-\delta$ 和 $d'_m-d_m>\delta$ 时，才在仿真前剪除该候选。

### C. 网络进化与联合优化

图 6 展示了多路线逐轮进化流程（每框代表一个完整网络）。演化自初始网络出发，每代由父代展开子代候选并统一评价：先以直流连通与偏置射频隔离界定物理可行域，再对可行子代按 $\max_m d_m$ 排序，失配接近时比较带内传输损耗，以暗砖红实心框及跨代连线标出入选路线。

为抑制贪心搜索的早熟收敛，算法引入束宽为 3 的束搜索机制，对性能相近的子代优先维护拓扑多样性。如图 6 所示，第 2 代底部父代同时分叉出两条异构结构进入第 3 代。两侧达无源目标、无有效改进或耗尽预算时生长终止。

<div style="display: flow-root; break-inside: avoid;">
![图6. 多路线网络进化示意。深灰实心框为初始网络，灰色虚线框为待筛子代候选，暗砖红实心框与连线标出各代入选路线；每代最多保留三条路线作为下一代父代。](figures/Fig_V41_Growth_Routes.png)
</div>

无源阶段将双侧网络解耦处理，合入晶体管后大信号非线性与谐波交互会引发阻抗漂移。为此，阶段三合并双侧网络、晶体管非线性模型及外围电路，固定已收敛的离散拓扑，采用 CMA-ES [12] 驱动 HB 仿真开展连续尺寸参数联合精调以提升全带 PAE 与输出功率，随后提取 Momentum 电磁模型完成场路协同验证。

## 第三章 设计实例与仿真结果 (DESIGN EXAMPLE)

### A. 网络生长与阻抗轨迹

基于 CGH40010F 开展 2.6–4.0 GHz 宽带功放自主设计。无预设模板下，无源生长共生成 126 个候选，方向预剪枝剔除 50 个背离分支（剪枝率 39.7%）；同源对照下，输入侧完整无源 ADS 仿真由 91 次降至 61 次（削减 33.0%）。依托既有目标库，双侧并行生长与大信号优化总耗时在 3 小时以内。

同一套生长机制在两侧自发涌现出不同拓扑复杂度，正由两侧匹配难度决定。图 7 与图 8 分别给出了最终二部图、分阶段版图及 2.60/4.00 GHz 边频轨迹。输出侧仅 4 阶段即长出紧凑三端口：阶段 3 接入开路支路并分段主干后，图 8 中双边频大幅逼近橙色目标区，经阶段 4 与精修迅速收敛。

<div style="display: flow-root; break-inside: avoid;">
![图7. 输入、输出匹配网络的无向二部图及分阶段 ADS 版图。（a）、（c）输入侧。（b）、（d）输出侧。版图中浅灰色为固定外部接口与焊盘，淡橙色为自主生长微带，编号对应各生长阶段。](figures/Fig_V41_Graph_Layout.png)
</div>

反观输入侧，栅端寄生电容引发更剧烈的宽带色散，算法据此自主扩展至 8 阶段：图 7(a)、(c) 依次涌现偏置支路、级联主干、开路支路与十字交叉结并与 RC 稳定网络衔接；图 8 中经阶段 7–8 相位精修后双边频同步达标。这种“复杂度随失配按需涌现”的特性，正是无模板自主生长区别于固定阶数综合的核心优势。

图 9 给出五个设计频点中的最大失配距离 $\max_m d_m$。第 2 阶段接入偏置支路后，两侧的最大失配距离均短暂增大，随后总体下降。输入、输出网络分别经历 8 和 4 个生长阶段。末尾精修后，两侧的最大失配距离分别为 0.0061 和 0.0037，均满足 $E_{\max}=0$。

<div style="display: flow-root; break-inside: avoid;">
![图8. 输入与输出网络在 2.60 GHz 与 4.00 GHz 边频上的分阶段阻抗轨迹。编号与图 7 版图阶段对应，红菱形为末尾尺寸精修终点。](figures/Fig_V41_IO_Smith_Combined.png)
</div>

<div style="display: flow-root; break-inside: avoid;">
![图9. 全部 5 个设计频点下的最大单频距离随生长阶段演变曲线。](figures/Fig_V42_Max_SingleFreq_Distance.png)
</div>

### B. 大信号电路仿真

在 $V_{DS}=28\,\mathrm{V}$、$V_{GS}=-2.7\,\mathrm{V}$ 与 $P_{\mathrm{in,avail}}=30\,\mathrm{dBm}$ 工况下（PAE 与增益均按可用输入功率计算），无源生长直出的双侧网络 5 频点 PAE 即达 61.96%–65.82%（均值 63.62%），输出功率 41.23–42.65 dBm，增益 11.23–12.65 dB；经阶段三 CMA-ES 联合精调补偿大信号阻抗漂移后，平均 PAE 提至 64.86%，峰值达 68.50%。

终版原理图在 2.60–4.00 GHz（0.1 GHz 步进，15 频点五阶 HB）下获得 40.98–42.17 dBm 输出功率、57.57%–66.54% PAE 与 10.98–12.17 dB 增益。

### C. 版图场路仿真

为计入真实版图电磁耦合与介质导体损耗，对匹配网络版图开展 ADS Momentum 2.5D 电磁仿真并回接晶体管完成场路协同仿真。同工况下结果如图 10 所示：计入寄生后全带仍保持良好平坦度，输出功率达 40.09–42.80 dBm，增益 10.09–12.80 dB，PAE 达 53.59%–67.87%，15 个频点中 13 个超过 60%。

<div style="display: flow-root; break-inside: avoid;">
![图10. Momentum–HB 仿真的 PAE 与大信号增益（CGH40010F，$V_{DS}=28\,\mathrm{V}$，$V_{GS}=-2.7\,\mathrm{V}$，$P_{\mathrm{in,avail}}=30\,\mathrm{dBm}$）。](figures/Fig_V41_HB.png)
</div>

**表I. 宽带功率放大器设计结果对照**

| 指标 | [13] | [14] | [15] | [10] | **本工作** |
| :--- | :---: | :---: | :---: | :---: | :---: |
| 频段 (GHz) | 1.9–4.3 | 2.4–4.6 | 0.5–3.0 | 3.2–4.3 | **2.6–4.0** |
| 相对带宽 (%) | 77.4 | 62.9 | 142.9 | 29.3 | **42.4** |
| 设计方法 | 人工匹配 | 联合搜索 | 滤波反馈 | 图演化 | **自主生长** |
| 输出功率 (dBm) | >40 | 40–42.8 | 39.2–42.1 | 41.2–42.0 | **40.1–42.8** |
| PAE (%) | 50–62 | >44* | 56.3–72.7 | 40–63* | **53.6–67.9** |
| 增益 (dB) | 9–11 | 12.8–14.9 | 10.2–12.2 | 10.1–11.2* | **10.1–12.8** |
| 验证方式 | 实测 | 实测 | 实测 | 实测 | **场路仿真** |

注：均为 10 W GaN 器件（[14]、[15] 及本工作为 CGH40010F，[10] 为 CG2H40010F）。* 表示 [14] 为带内峰值 PAE 下限、[10] 为实测峰值 PAE 及原文图 19 读取的对应增益；本工作为 $P_{\mathrm{in,avail}}=30\,\mathrm{dBm}$ 下的 Momentum–HB 版图场路仿真范围。

表 I 将本工作与近年单管宽带 GaN 功放进行了对照。相比同为无预设拓扑、采用随机图演化的 Chen 等 [10]，本工作在相近器件上将相对带宽由 29.3% 拓宽至 42.4%，场路仿真 PAE 达 53.59%–67.87%。这得益于每步扩展前以两端口解耦预判全带阻抗走势，以方向预剪枝替代盲目试错，并优先拉动瓶颈频点、并行保留多路线，使算力集中于高潜力宽带结构。

与预设多节匹配或滤波反馈拓扑 [13]、[15] 及阻抗网络联合搜索 [14] 相比，本方法无需拓扑先验即可自动综合出 42.4% 带宽的高效率匹配网络。

## 第四章 结论 (CONCLUSION)

本文提出一种基于阻抗轨迹导向的宽带功放匹配网络自主生长方法。该方法在固定外围接口与集总骨架基础上，以无向二部图承载拓扑演化，通过等效两端口解析代理映射与瓶颈方向预剪枝提前剔除背离分支，再经 CMA-ES 连续尺寸精调完成整机收敛。基于 CGH40010F，3 小时内完成 2.6–4.0 GHz 宽带功放设计，无源剪枝率达 39.7%，输入侧完整仿真削减 33.0%；Momentum–HB 场路仿真获 40.09–42.80 dBm 输出功率、53.59%–67.87% PAE 与 10.09–12.80 dB 增益，无需人工拓扑模板即可实现高效率宽带综合。

## 参考文献 (REFERENCES)

[1] F. H. Raab et al., "Power amplifiers and transmitters for RF and microwave," IEEE Trans. Microw. Theory Techn., vol. 50, no. 3, pp. 814–826, Mar. 2002, doi: 10.1109/22.989965.

[2] S. C. Cripps, RF Power Amplifiers for Wireless Communications, 2nd ed. Norwood, MA, USA: Artech House, 2006.

[3] A. Ahsan and M. J. Akhtar, "Synthesis of broadband RF amplifier matching networks using continuously varying impedance lines," IEEE Microw. Wireless Technol. Lett., vol. 36, no. 2, pp. 273–276, Feb. 2026, doi: 10.1109/LMWT.2025.3624146.

[4] X. He, Z. Zhang, D. Zhou, and T. Zhang, "Design of power amplifiers based on contour-superposed transmission line structures with algorithm assistance," IEEE Trans. Microw. Theory Techn., 2026, doi: 10.1109/TMTT.2026.3703400.

[5] R. Gao, Z. Dai, W. Shi, M. Li, and J. Pang, "A novel Fourier series-based layout optimization approach for arbitrary-shaped microstrip networks," IEEE Microw. Wireless Technol. Lett., vol. 36, no. 5, pp. 665–668, May 2026, doi: 10.1109/LMWT.2026.3652151.

[6] Y. Lv et al., "Automated design of ultracompact broadband power amplifiers using polygonal evolution," IEEE Microw. Wireless Technol. Lett., 2026, doi: 10.1109/LMWT.2026.3707967.

[7] Z. Ni, J. Xia, X. Y. Zhou, W. Kong, H. Zhang, and X.-W. Zhu, "Optimization design of ultra-wideband PA with fragment-type structure using load impedance overlap and geometrical constraint," IEEE Trans. Microw. Theory Techn., vol. 73, no. 8, pp. 4866–4879, Aug. 2025.

[8] S. H. Chai, H. Chae, H. Yu, D. Z. Pan, and S. Li, "A D-band InP power amplifier featuring fully AI-generated passive networks," IEEE Microw. Wireless Technol. Lett., vol. 35, no. 6, pp. 824–827, Jun. 2025.

[9] S. L. de Pablo, J. Mesas, P. de Paco, and J. Verdú, "Algorithmic exploration of matching network topologies for power amplifiers," IEEE Trans. Microw. Theory Techn., vol. 74, no. 7, pp. 6221–6232, Jul. 2026, doi: 10.1109/TMTT.2026.3692744.

[10] Y. Chen, H. Yu, Z. J. Su, and S. Boumaiza, "Automated broadband power amplifier design via circuit-graph evolution and layout-aware synthesis," IEEE Trans. Microw. Theory Techn., 2026, doi: 10.1109/TMTT.2026.3724479.

[11] E. Hammerstad and O. Jensen, "Accurate models for microstrip computer-aided design," in IEEE MTT-S Int. Microw. Symp. Dig., Washington, DC, USA, May 1980, pp. 407–409, doi: 10.1109/MWSYM.1980.1124303.

[12] N. Hansen and A. Ostermeier, "Completely derandomized self-adaptation in evolution strategies," Evol. Comput., vol. 9, no. 2, pp. 159–195, Jun. 2001, doi: 10.1162/106365601750190398.

[13] P. Saad, C. Fager, H. Cao, H. Zirath, and K. Andersson, "Design of a highly efficient 2–4-GHz octave bandwidth GaN-HEMT power amplifier," IEEE Trans. Microw. Theory Techn., vol. 58, no. 7, pp. 1677–1685, Jul. 2010, doi: 10.1109/TMTT.2010.2049770.

[14] N. Poluri and M. M. De Souza, "Designing a broadband amplifier without load-pull," IEEE Microw. Wireless Compon. Lett., vol. 31, no. 6, pp. 593–596, Jun. 2021, doi: 10.1109/LMWC.2021.3061804.

[15] Z. Zhu et al., "Design of multi-octave power amplifier based on feedback structure of Butterworth filter," IEICE Electron. Express, vol. 21, no. 22, 2024, Art. no. 20240508, doi: 10.1587/elex.21.20240508.
