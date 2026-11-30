# 基于物理失配定向生长的宽带功率放大器<br>拓扑自动化设计

**作者**：柳锐凯 (Ruikai Liu)
**单位**：杭州电子科技大学电子信息学院，浙江 杭州 310018

---

### 摘要
本文提出一种基于无向二部图的宽带功率放大器匹配网络自适应定向生长方法。针对随机拓扑变异缺乏明确电气方向的问题，将输入、输出网络表示为无向二部图，从单主干骨架出发，依据馈电需求、谐波端接及多频阻抗失配组织偏置、支节与主干的生长。传输线关系用于结构定位与尺寸综合，实际网络响应与逐频源、负载目标区域的偏差用于反馈校正微带参数，并通过大信号评价筛选候选，最后联合优化双网尺寸。以CGH40010F为例，在2.6–4.0 GHz开展设计与场路协同验证。固定可用输入功率30 dBm时，五个评价频点的输出功率为40.0–41.6 dBm，PAE为57.47%–69.54%。该方法将物理目标与拓扑构建相联系，为宽带功放匹配网络提供了从简骨架逐步生成并反馈优化的设计路径。

**关键词**—功率放大器、拓扑自动化、物理导向生长、目标阻抗区域、阶梯阻抗支节、场路协同仿真。

---

## 第一章 引言 (Section I: INTRODUCTION)

宽带射频功率放大器需要在输出功率、效率、增益与带宽之间取得折衷[1]、[2]。器件的适宜源、负载阻抗随频率变化，谐波端接与偏置支路也会影响匹配网络响应。传统设计通常通过源、负载牵引获得频变目标，再结合网络综合与尺寸优化实现宽带匹配[3]、[4]。除微带尺寸外，主干、支节与馈电支路的连接方式同样影响网络性能，因此匹配拓扑的自动生成成为宽带功放设计中的研究方向。

已有工作通过规则生成或像素化设计探索匹配网络结构[5]、[6]。Chen等[7]将输入、输出网络表示为电路图，通过图演化联合搜索拓扑与参数，并结合大信号评价、布局校正和电磁优化获得可制造版图。该方法通过变异产生候选结构，再依据性能评价筛选；其设计实例约耗时1.5天。

为使结构探索具有更明确的电气方向，本文提出一种基于无向二部图的宽带功放匹配网络定向生长方法。算法从单主干骨架出发，根据馈电通路、谐波响应及基波匹配状态，组织偏置、支节与主干的生长。传输线关系用于确定结构位置和微带尺寸，实际终端阻抗与多频目标区域的偏差用于反馈校正，并通过大信号评价筛选候选。

输入、输出网络分别生成后，通过联合优化调整双网微带尺寸。图1给出固定外置骨架、可生长区域及局部拓扑演进；本文以2.6–4.0 GHz功放设计实例验证所提出流程。

<!-- column-break -->

![图1. PA生长区域与网络生长过程。](figures/Fig01_Growth_Scope_Lifecycle.png)
*图1. PA生长区域与网络生长过程：(a) 固定外置骨架及输入、输出匹配和偏置微带生长区域，虚线框留白表示待生成网络；(b) 单主干经偏置接入、支节挂载及主干顺延的二部图与微带结构演进。连接器和器件为概念示意，非具体封装或加工尺寸。*

---

## 第二章 功放自动化设计方法论框架 (Section II: PROPOSED METHODOLOGY)

本文将匹配网络表示为无向二部图$\mathcal G=(\mathcal V_N\cup\mathcal V_C,\mathcal E)$。其中，$\mathcal V_N$为电气连接节点，$\mathcal V_C$包含微带、固定器件及端口，$\mathcal E$记录元件端子与连接节点之间的关联。拓扑生长通过增加微带和重接局部边实现，尺寸校正则调整当前结构中允许变化的宽度与长度。

### A. 物理失配驱动的自适应生长判决

算法从单主干种子出发，根据晶体管端与偏置接口之间的直流通路识别馈电需求。当通路缺失时，调用偏置算子生成阶梯馈电支路，并通过带内最差$S_{31}$检查射频隔离。

偏置支路建立后，算法提取当前网络的二次谐波阻抗、漏极电压与电流波形，以及各评价频点的基波负载阻抗，定义谐波诊断量和负载区域偏差：
$$
\begin{array}{l}
\Delta_H=\max\left(0,\frac{\max_{m\in\mathcal H}|Z_L(2f_m)|}{Z_{H,\mathrm{ref}}}-1,\frac{\overline{\eta}_{\mathrm{ov}}}{\eta_{\mathrm{ref}}}-1\right),\\
\Delta_L=\max_m\left[\frac{d_m^L}{\varepsilon_m^L}-1\right]_+ .
\end{array}
\tag{1}
$$
其中，$\mathcal H$为二次谐波位于工作带外的评价频点集合，$Z_{H,\mathrm{ref}}$为二次谐波阻抗的工程参考值；$\overline{\eta}_{\mathrm{ov}}$为多频点漏极电压、电流波形重叠度的加权值，$\eta_{\mathrm{ref}}$为其参考门限。$d_m^L$为第$m$个频点的实际负载阻抗与load-pull目标区域之间的反射系数距离，$\varepsilon_m^L$为对应容差，$[x]_+=\max(x,0)$。

当$\Delta_H>0$时，表明带外二次谐波阻抗或波形重叠度超过参考门限。若当前网络满足支节生长条件，算法调用支节算子。当$\Delta_L>0$时，表明至少一个频点的实际负载阻抗偏离对应目标区域且超出容差；若主干仍可扩展，算法调用主干顺延算子。两个动作的触发状态表示为
$$
\mathbf u_{\mathrm{out}}(\mathcal G_k)=
\begin{bmatrix}
u_{\mathrm{branch}}\\
u_{\mathrm{trunk}}
\end{bmatrix}
=
\begin{bmatrix}
\chi_B(\mathcal G_k)\,\mathbb I(\Delta_H>0)\\
\chi_T(\mathcal G_k)\,\mathbb I(\Delta_L>0)
\end{bmatrix}.
\tag{2}
$$
其中，$\mathbb I(\cdot)$为指示函数，$\chi_B$和$\chi_T$表示相应动作是否满足当前结构条件与搜索预算。当两类需求同时存在且均可实施时，算法优先调用支节算子；网络更新后，重新计算物理偏差，再判断主干生长需求。候选网络通过多频点谐波平衡（HB）评价，并与已有候选比较；算子的尺寸计算与反馈校正见B节。

### B. 物理反馈驱动的定向生长算子

各算子依据传输线关系与目标阻抗要求，构建拓扑并综合微带尺寸。

匹配网络连接外部50 Ω端口与晶体管，使器件参考面呈现满足功率、效率要求的源、负载阻抗。宽带终端需求随频率变化，单一阻抗点难以表征。因此，本文通过load-pull建立五个评价频点的负载目标区域；固定生成的输出网络后，通过source-pull获得源目标区域。同一网络需在各频点分别逼近对应区域。记负载与源目标集合为$\mathcal R_m^L$与$\mathcal R_m^S$，定义
$$
\begin{array}{l}
d_m^\rho=
\operatorname{dist}_{\Gamma}
\!\left(
Z_{\mathrm{act}}^\rho(f_m;\mathcal G),
\mathcal R_m^\rho
\right),\\
D_\rho=
\max_m[d_m^\rho-\varepsilon_m^\rho]_+,
\quad \rho\in\{L,S\}.
\end{array}
\tag{3}
$$
其中，$\operatorname{dist}_{\Gamma}$为统一50 Ω参考下，实际终端与最近合格样本的反射系数距离；$\varepsilon_m^\rho$为扫描网格分辨率确定的容差，$[x]_+=\max(x,0)$。扫描目标直接作为器件所需的终端阻抗，与网络响应在同一参考面比较。各频点目标区域如图2所示。

![图2. 五频点目标阻抗区域。](figures/Fig02_Target_Regions_Smith.png)
*图2. 五频点目标阻抗区域示意，采用50 Ω参考归一化；不同颜色对应各频点的合格样本，插图为局部放大。各区域独立定义，不取跨频点交集；填色仅辅助显示，距离计算依据离散样本。*




三类算子的图连接变化及对应局部原理图见图3。

![图3. 定向生长算子。](figures/Fig03_Growth_Operators.png)
*图3. 定向生长算子的局部示意：左侧为无向二部图，右侧为对应电路原理图；(a) 偏置支路接入，(b) 支节挂载，(c) 主干顺延。右侧矩形表示微带元件，三通采用MTEE符号；符号尺寸不按实际W/L比例，局部拓扑不代表最终完整网络。*

#### 1）馈电约束引导的阶梯偏置生成

偏置算子在单主干种子上生成高、低阻抗阶梯馈电支路，使晶体管端与偏置接口形成完整馈电连接：
$$
\mathcal G^{(0)}
=
\mathcal O_{\mathrm{bias}}
(\mathcal G_{\mathrm{seed}}),
\qquad
\mathcal I_{\mathrm{feed}}(\mathcal G^{(0)})=1 .
\tag{4}
$$
其中，$\mathcal I_{\mathrm{feed}}$表示晶体管端至相应偏置接口的馈电连通条件。输入与输出网络共享这一构建原则，具体端点和尺寸参数依据各自电路角色确定。

阶梯偏置采用给定高、低阻抗线宽及中心频率相关的电长度生成初值，线长随工作频段和基板导波波长更新。旁路器件、接头及主干加载保留在完整电路中，生成后的实际隔离响应进入网络评价。偏置结构通过一次算子调用完成初始构建，其未锁定尺寸继续参与后续大信号优化。

#### 2）物理端面定位与阶梯开路支节构造

支节的挂接位置影响晶体管参考面的谐波端接，同时改变基波通路的阻抗。算法依据近似补偿电抗与前置微带特性阻抗，估算支节挂接位置对应的偏移长度：
$$
L_{\mathrm{off}}^{(0)}
=
\frac{\lambda_g(2f_c,W_{\mathrm{pre}})}{2\pi}
\left[
\arctan
\left(
\frac{X_{\mathrm{seed}}(2f_c)}
{Z_{0,\mathrm{pre}}}
\right)
\right]_{\bmod\,\pi}.
\tag{5}
$$
其中，$f_c=\sqrt{f_{\min}f_{\max}}$；$X_{\mathrm{seed}}$由近似容性电抗与串联感性电抗的补偿关系估算；$Z_{0,\mathrm{pre}}$根据负载目标轨迹的电阻分量确定。该关系用于估算支节挂接位置，后续结合完整网络响应校正微带尺寸。

在所确定的端面，算子挂接由高阻根部段和低阻末端段组成的阶梯支节。支节物理末端开路，两段电长度依据阻抗比与谐波中心频率计算，线宽结合工艺约束选取。

支节接入后，算法计算晶体管参考面各频点的实际负载阻抗，并与对应的阻抗目标区域比较。以各频点中的最大区域距离为反馈，调整支节及相关微带的宽度与长度；若调整后最大距离减小，则采用新的尺寸。完整网络的校正规则见第4小节，校正后的候选再通过多频点HB评价。

#### 3）基于实频响应的主干尺寸综合

主干算子在射频通路末端增加微带与连接节点，逐节扩展阻抗变换自由度。借鉴实频综合思想[8]，算法在已有微带拓扑上，利用各频点的阻抗数据数值综合新增段及允许调整的已有后级段尺寸：
$$
\min_{\mathbf p_{\mathrm{post}}\in\Omega_{\mathrm{post}}}
\max_m
\left|
\frac{
Z_{\mathrm{seen}}^{\mathrm{TL}}
(f_m;\mathbf p_{\mathrm{pre}},\mathbf p_{\mathrm{post}})
-Z_{t,m}
}{
Z_{\mathrm{seen}}^{\mathrm{TL}}
(f_m;\mathbf p_{\mathrm{pre}},\mathbf p_{\mathrm{post}})
+Z_{t,m}^{*}
}
\right|.
\tag{6}
$$
其中，$Z_{t,m}$为相应频点的代表目标阻抗，$Z_{\mathrm{seen}}^{\mathrm{TL}}$由简化传输线模型计算；$\mathbf p_{\mathrm{pre}}$和$\mathbf p_{\mathrm{post}}$分别为前置段与后级段参数。算法保持前置段尺寸，在允许范围内调整后级主干的宽度与长度。对于每组候选尺寸，计算各评价频点的终端阻抗，并与对应的代表目标阻抗比较；通过减小各频点中的最大失配确定后级主干尺寸。搜索域$\Omega_{\mathrm{post}}$由尺寸窗口、制造边界及接口跳变条件限定。

#### 4）基于目标阻抗区域的完整网络反馈校正

主干综合及支节挂接后，算法在包含固定器件、偏置、支节和接头的完整ADS网络中，计算晶体管参考面各频点的实际终端阻抗，并与同频点目标区域比较。以各频点中的最大区域距离为反馈，调整当前步骤允许变化的微带宽度和长度。记区域距离目标为$J_\rho(\mathbf p)=\max_m d_m^\rho(\mathbf p)$，反馈校正采用
$$
\mathbf p^{(t+1)}=
\begin{cases}
\mathbf p_{\mathrm{trial}}^{(t)},
&\mathbf p_{\mathrm{trial}}^{(t)}\in\Omega_a
\ \text{且}\
J_\rho(\mathbf p_{\mathrm{trial}}^{(t)})
<J_\rho(\mathbf p^{(t)}),\\
\mathbf p^{(t)},&\text{其他情况}.
\end{cases}
\tag{7}
$$
其中，$\Omega_a$为当前算子的参数可行域。若候选尺寸满足约束且最大区域距离减小，则采用该组尺寸；否则保留调整前的尺寸。未参与调整的元件仍保留在模型中，使反馈包含当前电路的加载作用。校正后的网络进一步通过多频点HB评价PAE与输出功率。

输入侧在阶梯偏置构建后，先校正偏置尺寸，再联合校正初始网络。进入主干顺延阶段后，尺寸校正限定于指定主干集合，偏置保持该阶段既定状态，并继续参与完整网络响应计算。输出侧的完整网络校正由相应构建步骤调用。后续末端HB与双网联合优化再独立调整全部未锁定微带。网络响应进一步返回A节，确定下一次可实施的生长动作。

### C. 双网接力生长与大信号协同优化

#### 1）输出—输入接力综合与HB反馈

输出侧在与load-pull一致的理想输入边界下生长。确定输出网络后，在该实际输出网络及相同偏置、驱动条件下开展source-pull，形成输入侧各频点的源阻抗目标集合。输入网络利用实际源阻抗反馈接近目标区域，再连接晶体管开展整机HB评价。

候选比较以优先级最高的未满足约束及其缺口作为首要依据，依次考虑带内稳定性、最低输出功率和最低PAE要求，随后持续比较带内平均PAE、最低PAE及实际匹配、隔离指标。记这一比较顺序为$\mathbf r$，全程最佳候选更新为
$$
\mathcal G_{\mathrm{best}}^{(k+1)}
=
\underset{
\mathcal G\in
\{\mathcal G_{\mathrm{best}}^{(k)},
\widetilde{\mathcal G}^{(k+1)}\}
}
{\arg\min}_{\mathrm{lex}}
\mathbf r(\mathcal G).
\tag{8}
$$
其中，$\widetilde{\mathcal G}^{(k+1)}$为本次完成有效评价的构建候选。当前最低PAE比较门限为55%，平均PAE超过期望值后仍持续参与比较。带内平均PAE采用频率梯形积分计算，最低PAE单独保留；PAE中的输入功率取功放参考面的净接受射频功率。稳定性、匹配与隔离依据相应电路评价获得。

探索状态随构建过程推进，全程最佳候选依据式（8）独立保留，因此生长路径允许出现性能回撤。每次有效评价后，更新物理偏差与结构状态，供下一轮判决使用。

阶段一、二末端各执行一轮独立坐标HB微调。所有未锁定微带的宽度和长度均可独立试探，步长分别为0.2 mm和0.4 mm。正、反方向从同一坐标基准生成，每组有效提案按完整频点集合评价，并依据式（8）保留最佳状态。对于$N$根可调微带，一轮最多产生$4N$组提案。

#### 2）独立尺寸联合优化与全波回接

双网拓扑确定后，将全部未锁定微带的宽度和长度纳入CMA-ES联合优化[9]。输入与输出网络的每根微带保留独立坐标，各维依据自身搜索窗口归一化。优化器根据候选的代内性能顺序更新采样分布，并在全部有效评价中保留最佳网络。联合优化采用固定30代预算。

随后，依据所选网络的微带尺寸、连接关系及接头区域生成规则建立输出版图，对满足几何条件的角部施加倒圆角，并检查连通性、间距和端口位置。输出网络在HFSS中提取Drain、隔直电容前RF及VDD三个参考面的S参数，再整体替换ADS中相应的输出无源区域；输入网络、非线性晶体管及外置电容继续保留在ADS中。

全波频率覆盖根据阶段四HB所需谐波范围确定。阶段四采用四阶HB，前三阶段及pull扫描采用五阶。提取结果经端口映射、频率覆盖和无源性检查后回接HB，在相同工况下评价输出版图实现后的PAE与输出功率。

![图4. 物理判决与生长反馈流程。](figures/Fig04_Growth_Decision_Flowchart.png)
*图4. 物理判决与生长反馈流程。输入、输出从单主干种子建立阶梯偏置，随后分别按源目标与谐波/负载目标需求调用已有算子；完整网络区域反馈用于尺寸校正，大信号HB用于保留最佳候选。图中五频点为本次应用的离散评价设置，不表示已连续验证整个频带。*


---

## 第三章 所提出框架在宽带功率放大器设计中的应用 (Section III: APPLICATION OF PROPOSED FRAMEWORK IN BROADBAND PA DESIGN)

将上述方法应用于2.6–4.0 GHz、相对带宽为42.4%的CGH40010F单管功率放大器设计。目标扫描、拓扑生成及评价采用2.60、2.95、3.30、3.65和4.00 GHz五个频点。

### A. 功放电路环境与自动化生成版图

仿真采用厚度0.762 mm、相对介电常数3.66、损耗角正切0.0037的基板，铜厚0.035 mm，电导率5.813×10⁷ S/m。CGH40010F封装非线性模型在VDS=28.0 V、VGS=−2.7 V下工作，可用输入功率固定为30.0 dBm。外部RF端口均为50 Ω。隔直、偏置旁路及输入稳定电容取15 pF，输入稳定电阻为3 Ω；当前采用ADS理想集总器件，器件型号注释不代表已包含厂商模型及全部封装寄生。

两侧由单主干种子构建双节阶梯偏置。输出网络在偏移定位及开路阶梯支节挂载后顺延主干；输入网络在偏置专门校正和初始全网校正后延伸主干。最终输出拓扑含5段主干、2段偏置和2段支节，共9段微带；输入拓扑含5段主干和2段偏置，共7段微带。图5展示阶段一、二所得网络，CMA阶段保持这些连接关系并调整全部16段微带的32个独立W/L坐标。

联合优化采用30代预算，本次共完成421组网络评价，记录耗时2702.83 s。五频点最低PAE由阶段二实际双网的50.87%提高至57.36%。这些差值对应本次固定拓扑优化，不证明全局最优。阶段三小信号带内采样满足K>1、B1>0，但更宽扫描范围仍存在未满足点，且输入回波和偏置隔离未全部达到设定要求，不能仅凭稳定RC宣称全频无条件稳定。

![图5. 输入输出拓扑与共享几何版图。](figures/Fig05_Networks_Topology_Layout.png)
*图5. 阶段一、二生成的输入、输出网络：(a)、(b) 实际网表对应的无向二部图及微带W/L，单位mm；(c)、(d) 对应共享几何版图。连接器、器件外观和放大焊盘为非等比例概念示意，未全部纳入EM模型；图中尺寸为CMA前网络，不是阶段四最终倒圆角几何。基板及偏置条件见正文。*

### B. 全波电磁与大信号协同仿真性能

采用Ansys HFSS 2023 R1对CMA所选输出网络的微带与接头进行3D FEM全波提取，端口依次为Drain、隔直电容前RF和VDD。输入网络、非线性晶体管及外置电容保留在ADS中，输出S3P替换相应无源电路区域。该验证未包含整板输入/输出间EM互耦、真实连接器和完整器件封装。倒圆角上限为主干0.30 mm、支路0.12 mm；其效果由场路响应评价，不从几何外观推断寄生已消除。

本次HFSS扫频覆盖2.6–16 GHz，共导出269点，以覆盖阶段四四阶HB在当前频带内所需谐波。自适应求解最大ΔS为0.0124，S参数经端口映射及无源性检查后回接。前三阶段与pull采用五阶HB，阶段四采用四阶，因而电路级与全波结果之差不宜全部归因于铜箔损耗或倒圆角。HFSS外层进程耗时约750.13 s，不与其他设置下的历史耗时拼接成完整流程时间。

在五个正式评价频点、可用输入30 dBm下，场路仿真的PAE范围为57.47%–69.54%，输出功率40.0–41.6 dBm，转换增益10.0–11.6 dB。PAE扣除PA输入参考面净接受RF功率；转换增益为输出功率减外部可用输入功率。固定驱动指标不自动等同于饱和功率或最佳驱动性能。

图6给出了12个频点在不同驱动功率下的输出功率、转换增益、PAE及直流功耗响应。



![图6. 阶段四12频点功率扫描响应。](figures/Fig06_HB_Power_Sweep_12freq.png)
*图6. 输出网络HFSS S3P与输入网络ADS模型回接后的四阶HB响应，VDS=28 V、VGS=−2.7 V，可用Pin=0–30 dBm、步进1 dB。12频点在3.8–4.0 GHz加密：(a) 转换增益对Pout，(b) PAE对Pout，(c) Pout对可用Pin，(d) Pdc对Pout。PAE使用净接受RF输入功率，曲线连接已求解样本；该扫描用于结果展示，优化和正式验收仍为五频点。*

### C. 与前沿设计方法性能对比

表I比较了不同架构和设计方法的宽带功率放大器，包括单管、两级MMIC和双管Doherty实现。

Poluri与De Souza[12]联合优化源、负载阻抗与匹配网络；本文则利用逐频目标区域和算子反馈引导网络构建。

**表I. 不同架构及设计方法与本工作结果比较**

| Ref. & Year | 晶体管型号 | 设计范式与方法 | 工作频段 [相对带宽] | 输出功率 Pout | 最高 PAE | 效率范围 PAE Range | 增益 |
| :--- | :--- | :--- | :--- | :--- | :--- | :--- | :--- |
| **P. Saad等 [3]** (T-MTT, 2010) | 10-W GaN | 单管；源/负载牵引与宽带综合（实测） | 1.9–4.3 GHz [77.4%] | >40 dBm | 62% | 50%–62% | 9–11 dB |
| **C. M. Andersson等 [4]** (IMS, 2012) | GaN HEMT | 单管；阻性谐波加载（实测） | 0.4–4.1 GHz [164.4%] | 40–42 dBm | 59% | 38%–59% | 10–15 dB |
| **L. Hu等 [10]** (Micromachines, 2022) | 0.25 μm GaN/SiC | 两级MMIC；增益均衡/低损耗匹配（实测） | 2–6 GHz [100%] | 44.4–45.2 dBm | 51.3% | 35.8%–51.3% | 16.4–17.2 dB |
| **H. Zhang等 [11]** (MWTL, 2025) | 双管CGH40010F | Doherty；不规则三端口合成网络（实测） | 1.2–2.8 GHz [80%] | 43.1–44.5 dBm | —— | —— | 7.1–8.9 dB |
| **Chen等 [7]** (T-MTT, 2026) | CG2H40010F | 单管；图演化/双网参数/布局EM（实测） | 3.2–4.3 GHz [29.3%] | 41.23–42.04 dBm | 63% | 40%–63% | —— |
| **This Work: Proposed** (场路仿真) | CGH40010F | 单管；物理判决/定向生长/双网CMA | 2.6–4.0 GHz [42.4%] | 40.0–41.6 dBm | 69.54% | 57.47%–69.54% | 10.0–11.6 dB |

注：Andersson的40–42 dBm及38%–59% PAE取自[7]表II，其中PAE为由DE估算的二手值，非[4]直接报告的PAE。[11]报告饱和DE为54.1%–74.2%、6 dB回退DE为50.9%–56.5%，未换算PAE。[7]正文报告转换增益14.49–16.12 dB，表中未列饱和增益；器件型号按测量章节记为CG2H40010F。文献数值对应原文所列工况；本工作列出固定可用Pin=30 dBm结果，饱和状态尚未验证。功率/增益保留一位小数，达标判断采用未舍入值；PAE扣净接受输入。“——”表示未报告或未取得可确认的对应数值。

---

## 第四章 结论 (Section IV: CONCLUSION)

本文提出从单主干种子出发的PA匹配网络定向生长方法，以馈电边界、谐波端接及多频目标区域组织算子调用，通过完整网络区域反馈和HB筛选校正尺寸并保留候选，再以CMA-ES联合调整输入、输出网络。2.6–4.0 GHz实例在输出网络全波提取后的场路仿真中，固定可用Pin=30 dBm时，五频点PAE为57.47%–69.54%，输出功率为40.0–41.6 dBm。该流程为物理目标牵引的拓扑生成提供了可追溯的设计与验证路径。

---

## 参考文献 (REFERENCES)

[1] F. H. Raab et al., "Power amplifiers and transmitters for RF and microwave," *IEEE Trans. Microw. Theory Techn.*, vol. 50, no. 3, pp. 814–826, Mar. 2002, doi: 10.1109/22.989965.
[2] S. C. Cripps, *RF Power Amplifiers for Wireless Communications*, 2nd ed. Norwood, MA, USA: Artech House, 2006.
[3] P. Saad, C. Fager, H. Cao, H. Zirath, and K. Andersson, "Design of a highly efficient 2–4-GHz octave bandwidth GaN-HEMT power amplifier," *IEEE Trans. Microw. Theory Techn.*, vol. 58, no. 7, pp. 1677–1685, Jul. 2010, doi: 10.1109/TMTT.2010.2049770.
[4] C. M. Andersson, J. Moon, C. Fager, B. Kim, and N. Rorsman, "Decade bandwidth high efficiency GaN HEMT power amplifier designed with resistive harmonic loading," in *IEEE MTT-S Int. Microw. Symp. Dig.*, 2012, pp. 1–3, doi: 10.1109/MWSYM.2012.6258274.
[5] S. López de Pablo, J. Mesas, P. de Paco, and J. Verdú, "Algorithmic exploration of matching network topologies for power amplifiers," *IEEE Trans. Microw. Theory Techn.*, vol. 74, no. 7, pp. 6221–6232, Jul. 2026, doi: 10.1109/TMTT.2026.3692744.
[6] J. Bi, X. Zhou, J. Xia, W. Feng, Y. Wang, and W. S. Chan, "AI-driven pixelated matching network design with automated impedance clustering constraints for power amplifiers," in *IEEE MTT-S Int. Wireless Symp. (IWS)*, 2025, doi: 10.1109/IWS65943.2025.11177942.
[7] Y. Chen, H. Yu, Z. J. Su, and S. Boumaiza, "Automated broadband power amplifier design via circuit-graph evolution and layout-aware synthesis," *IEEE Trans. Microw. Theory Techn.*, early access, pp. 1–16, Aug. 2026, doi: 10.1109/TMTT.2026.3724479.
[8] B. S. Yarman and H. J. Carlin, "A simplified 'real frequency' technique applied to broad-band multistage microwave amplifiers," *IEEE Trans. Microw. Theory Techn.*, vol. 30, no. 12, pp. 2216–2222, Dec. 1982, doi: 10.1109/TMTT.1982.1131411.
[9] N. Hansen, "The CMA evolution strategy: A tutorial," arXiv:1604.00772, 2016, doi: 10.48550/arXiv.1604.00772.

[10] L. Hu, X. Liao, F. Zhang, H. Wu, S. Ma, Q. Lin, and X. Tang, "A wideband high-efficiency GaN MMIC power amplifier for sub-6-GHz applications," *Micromachines*, vol. 13, no. 5, art. 793, 2022, doi: 10.3390/mi13050793.
[11] H. Zhang et al., "Optimization design of output combining network using irregular structure for broadband DPA," *IEEE Microw. Wireless Technol. Lett.*, vol. 35, no. 4, pp. 480–483, Apr. 2025, doi: 10.1109/LMWT.2025.3534192.
[12] N. Poluri and M. M. De Souza, "Designing a broadband amplifier without load-pull," *IEEE Microw. Wireless Compon. Lett.*, vol. 31, no. 6, pp. 593–596, Jun. 2021, doi: 10.1109/LMWC.2021.3061804.

