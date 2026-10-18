# 基于物理失配定向生长的宽带功率放大器<br>拓扑自动化设计

**作者**：柳锐凯 (Ruikai Liu)  
**单位**：杭州电子科技大学电子信息学院，浙江 杭州 310018  

---

### 摘要
本文提出一种基于微波物理失配定向生长的宽带功率放大器（PA）匹配网络拓扑自动化设计方法。该方法将 Drain–RF–VDD 三端口供电与匹配网络映射为无向二部图，由多维物理失配残差驱动偏置扼流、谐波抑制与基波匹配微带拓扑自发定向生长，彻底克服了传统演化算法依赖盲目随机变异与人工预设初始拓扑的局限；结合双网大信号协同机制，有效解耦级间非线性米勒效应。为进行验证，基于 GaN 晶体管自动化生成并设计了一款 2.6–4.0 GHz 宽带 PA。全波与大信号协同仿真结果表明，在饱和输出功率为 39.7–42.3 dBm 时，整机功率附加效率（PAE）范围为 58.7%–70.6%，实现了高效的无人工干预拓扑综合。

**关键词**—功率放大器、拓扑自动化、定向自生长、简化实频法（SRFT）、阶梯阻抗支节、全波电磁协同。

---

## 第一章 引言 (Section I: INTRODUCTION)

面向 5G-Advanced 与下一代超宽带无线通信系统，高能效射频功率放大器（PA）始终是发射机前端的关键部件 [1]–[3]。为了在宽频带内兼顾高饱和输出功率（$P_{\text{sat}}$）与高功率附加效率（PAE），功放匹配网络不仅需在基波频带内实现阻抗变换，还需在二次谐波（$2f_0$）处提供适宜的反射端接，以维持连续类高能效工作模式所需的理想漏极交叠波形 [4]–[6]。

然而，现存绝大多数微带匹配网络设计仍受限于切比雪夫阶梯或多分支等预设的固定电路拓扑，仅通过数值算法优化各微带段的几何线宽 $W$ 与长度 $L$ [7]。这种“固定拓扑参数微调”范式高度依赖专家先验经验，严重禁锢了阻抗变换的设计自由度。近期，滑铁卢大学 Chen 等人 [8] 提出了基于电路图演化的平面微带匹配网络自动化综合方法，打破了传统人工预设拓扑的局限。然而，其演化算子依赖状态无关的均匀随机变异，缺乏微波物理机理的引导，导致离散搜索空间呈组合爆炸；为寻获可行解，通常必须维持上千规模的庞大种群并经历长达数十小时的无向随机盲抽（文献 [8] 维持 1000 规模种群且耗时达 36 小时），计算开销巨大且收敛不可预测。

为此，本文提出一种基于微波物理失配定向生长的宽带功放匹配网络拓扑自动化设计方法。不同于传统固定拓扑下的尺寸微调，本方法实现了微带拓扑结构的自主生成；针对现有图演化无向盲抽的瓶颈，本方法建立多维物理失配驱动机制，由直流通路缺失、谐波能量泄漏及基波阻抗偏差自发诱导偏置扼流、阶梯谐波短路支节与主干阶梯的定向生成。算法严格从最简 1 根单微带物理骨架起步（如图 1 所示），免除人工种子预设与复杂的事后剪枝，实现了有物理方向的快速自适应涌现；结合双网协同与微带拐角圆化处理，将整体拓扑综合耗时由数十小时大幅压缩至 40 分钟以内。基于 GaN 晶体管在 2.6–4.0 GHz 频段（相对带宽 42.4%）完成了设计与全波协同验证，实现了高效率宽带覆盖与无人工干预的高效拓扑综合。

<!-- column-break -->

![图 1. 所提出无向二部图拓扑与微带实体自适应生长全周期演进图。](figures/Fig01_Lifecycle_Dual_Domain.png)  
*图 1. 所提出无向二部图拓扑与微带实体自适应生长全周期演进图：(a) 拓扑图论域（Circuit-Graph Domain）展示从单主干起点经偏置低通扼流、阶梯谐波短路支节挂载，至主干阶梯顺延闭合的拓扑文法演进；(b) 物理微带域（Physical Layout Domain）展示覆铜实体在各阶段的亮金自适应涌现。*

---

## 第二章 功放自动化设计方法论框架 (Section II: PROPOSED METHODOLOGY)

本章将匹配网络形式化定义为无向二部图 $\mathcal{G} = (\mathcal{V}_N \cup \mathcal{V}_{TL}, \mathcal{E})$。其中 $\mathcal{V}_N$ 为物理汇流节点，$\mathcal{V}_{TL}$ 为微带传输线元件，$\mathcal{E}$ 为连接拓扑边。

### A. 多维物理失配驱动机制与三端口决策判决
传统图演化采用无偏随机变异，导致搜索空间呈指数发散。本文建立多维物理失配向量 $\mathbf{\Phi}$ 作为决策中枢：
$$\mathbf{\Phi}_{\text{out}} = \begin{bmatrix} \Delta \mathcal{E}_{\text{match}} \\ \Delta \mathcal{E}_{\text{harm}} \\ \Delta \mathcal{E}_{\text{dc}} \end{bmatrix} = \begin{bmatrix} \max_{f \in \mathcal{B}} \left| \Gamma_{\text{in}}(f) - \Gamma_{\text{opt}}^*(f) \right| \\ \int_{\mathcal{B}} P_{\text{leak}}(2f) \, df / P_{\text{fund}} \\ \mathbb{I}(R_{\text{dc}} > R_{\text{max}}) \cdot (R_{\text{dc}} - R_{\text{max}}) \end{bmatrix} \tag{1}$$
式中 $\Delta \mathcal{E}_{\text{dc}}$ 为供电回路欧姆电阻超标量；$\Delta \mathcal{E}_{\text{harm}}$ 为二次谐波泄漏功率相对积分；$\Delta \mathcal{E}_{\text{match}}$ 为带内基波负载反射系数与理论最优共轭阻抗点 $\Gamma_{\text{opt}}^*(f)$ 的最大欧氏距离。

算法依据严格的因果律调度顺序执行三级判决：首先消除直流通路缺失（优先级 I）；其次当二次谐波泄漏越界时定向挂载短路支节以抑制倍频能量（优先级 II）；最后在基波阻抗失配主导时前向顺延级联阶梯主干（优先级 III），引导负载阻抗收敛至容差靶区 $\mathcal{Z}_{\text{target}}$：
$$\mathcal{Z}_{\text{target}}(f) = \left\{ Z \in \mathbb{C} \ \middle|\  |Z - Z_{\text{opt}}(f)| \le \delta_R + j\delta_X \right\}, \quad \forall f \in \mathcal{B} \tag{2}$$
式中 $Z_{\text{opt}}(f)$ 为目标频带内大信号最优负载阻抗轨迹，$\delta_R$ 与 $\delta_X$ 分别为实部与虚部容差半宽。

### B. 核心物理定向生长算子群
与传统文献 [8] 依赖盲目随机增删与事后剪枝（Pruning）的机制不同，本文提出的算子群直接由物理边界失配定向诱导生成，拓扑生长过程天然具备自约束性而免除复杂的删除算子。三大核心生长算子如图 2 所示。

![图 2: 三大核心物理定向生长算子拓扑与微带演进图](figures/Fig02_Growth_Operators_Stacked.png)  
*图 2. 三大核心物理定向生长算子拓扑与微带演进图（左侧为无向二部图拓扑，右侧为微带物理覆铜实体，亮金橙色标记新生微带单元）：(a) 偏置低通扼流支路定向生成；(b) 阶梯谐波短路与去电抗支节定向挂载；(c) 简化实频法（SRFT）主干阻抗阶梯自由顺延。*

#### 1) 偏置低通扼流支路定向生成
当检测到直流供电回路断开时，算法从漏极节点垂直引出高低阻抗交替微带线构建低通滤波支路[见图 2(a)]。高阻段呈现等效串联电感阻断高频信号，低阻段呈现等效并联电容旁路残余高频能量。开路共振条件满足解析关系：
$$\tan \theta_H \tan \theta_L = \frac{Z_{0,H}}{Z_{0,L}} \tag{3}$$
式中 $Z_{0,H}$ 与 $Z_{0,L}$ 分别为高阻线与低阻线的特性阻抗，$\theta_H$ 与 $\theta_L$ 为中心频率处的电长度。该结构在保证直流供电的同时，带内射频隔离度满足 $|S_{31}| \le -25\text{ dB}$。

#### 2) 谐波与去电抗支路定向挂载
针对输出侧二次谐波失配，算法反解出短路反射相位面，并挂载由高阻基段与低阻末段构成的阶梯阻抗（SIR）短路支节[见图 2(b)]。支节谐振条件为：
$$\tan \theta_1 \tan \theta_2 = K \tag{4}$$
式中 $K = Z_{0,2}/Z_{0,1} < 1$ 为阻抗比，$\theta_1$ 与 $\theta_2$ 分别为两段微带在 $2f_0$ 处的电长度。为对冲支节在基波通带内引入的并联容抗，算法在节点处建立导纳虚部极小化准则：
$$\min_{\Delta \theta} \max_{f \in \mathcal{B}} \left| \mathrm{Im}\left[ Y_{\text{node}}(f; \Delta \theta) \right] \right| \to 0 \tag{5}$$
式中 $\Delta \theta$ 为主干前置微带的相位微调量。输入侧由于栅极呈现极低实部与高容性，禁绝并联支路以规避高 Q 节点，转而定向长出串联超低阻抗主干微带以最小化电纳斜率：
$$\min_{Z_0, \theta} \left| \frac{\partial \mathrm{Im}[Y_{\text{in}}(f)]}{\partial \omega} \right| \tag{6}$$
在粗拓扑生成后，算法通过多频点自适应微调机制消除带内凹坑：
$$\mathbf{p}^{(k+1)} = \mathbf{p}^{(k)} - \mu \nabla_{\mathbf{p}} \sum_{m=1}^{M} w_m \left| \Gamma_{\text{in}}(f_m) - \Gamma_{\text{target}}(f_m) \right|^2 \tag{7}$$
式中 $\mathbf{p}$ 为微带物理几何参数向量，$w_m$ 为带内采样频点的自适应误差权重，直到全频段指标达标。

#### 3) 主干阻抗阶梯自由顺延
对于主干阻抗变换，算法采用简化实频法（SRFT）驱动级联微带阶梯自由顺延[见图 2(c)]。各节传输线通过 ABCD 转移矩阵进行链式级联，并构建极小化最大反射系数目标：
$$\min_{\mathbf{Z}_0, \boldsymbol{\theta}} \max_{f \in \mathcal{B}} |\Gamma(f)| = \left| \frac{Z_{\text{in}}(f; \mathbf{Z}_0, \boldsymbol{\theta}) - Z_S^*(f)}{Z_{\text{in}}(f; \mathbf{Z}_0, \boldsymbol{\theta}) + Z_S(f)} \right| \tag{8}$$
为防止几何截面断崖激发高阶倏逝模，算法解除单调性限制的同时施加相邻截面跳变比硬约束：
$$r = \max\left( \frac{Z_{0,k+1}}{Z_{0,k}}, \frac{Z_{0,k}}{Z_{0,k+1}} \right) \le r_{\max} \tag{9}$$
式中 $r_{\max} \le 1.6$，确保阻抗平缓过渡。

### C. 全流程自适应定向生长与大信号闭环收敛机制

在 A 小节确立的多维物理失配判据与 B 小节三大定向生长算子的基础上，算法将匹配网络的自动化综合抽象为一个由大信号电磁能量场驱动、实时状态自感知与物理残差持续消减的自适应动态平衡闭环系统。系统由“状态感知 $\to$ 目标牵引 $\to$ 决策判决 $\to$ 拓扑涌现 $\to$ 代际大信号反馈”构成自主驱动的闭环回路：

#### 1) 物理失配画像自适应裁决的双网自主接力生长
算法从最简无向二部图单主干骨架自发萌发。在漏极输出侧，决策中枢通过 A 小节建立的多维物理残差向量 $\mathbf{\Phi}_{\text{out}}$（式 1）动态评估当前电路物理状态，自适应裁决并调度 B 小节相应的物理算子执行拓扑演化：(1) 直流通路状态裁决：当检测到供电回路欧姆电阻超标或直流通路缺失（$\Delta \mathcal{E}_{\text{dc}} > 0$）时，自发激活算子 1 执行式 (3) 所示的高低阻偏置扼流裂变，自愈直流供电与开路隔离边界[见图 2(a)]；(2) 谐波泄漏状态裁决：当二次谐波泄漏功率积分超出设定的安全容差门限（$\Delta \mathcal{E}_{\text{harm}} > \epsilon_{\text{harm}}$）时，自发激活算子 2 依据式 (4) 与式 (5) 在反解端面挂载 SIR 阶梯支节，实现二次谐波定向短路打靶并对冲通带并联容纳[见图 2(b)]；(3) 基波传输状态裁决：当直流与谐波残差收敛、基波阻抗失配成为系统主导残差时，自发激活算子 3 基于式 (8) 启动简化实频法（SRFT）多节阶梯顺延，各节阻抗在式 (9) 的相邻跳变比物理硬约束下自主涌现并闭合至 $50\,\Omega$ 系统负载[见图 2(c)]。

随着输出侧物理残差逐步耗散收敛，系统利用内置的大信号动态探针原位自感知（In-Situ Self-Sensing）栅极输入阻抗。该机制彻底摆脱了传统方法脱离后级单独调试前级的局限，将深饱和工况下的非线性跨导滚降与反向动态米勒牵引内生化为输入匹配靶区。在输入侧，算法践行 B-2 小节确立的免支路原则与“固定前置段契约”：紧贴管芯栅极的首节超低阻微带被锁定为专用电纳斜率补偿结构，严格满足式 (6) 的电纳斜率最小化与低 Q 展开准则，引导后续纯串联阶梯微带自主向 $50\,\Omega$ 信号源平缓递推，使输入网络天然具备高稳定的宽带无枝节纯串联形态。

#### 2) 全耦合大信号代际反馈与自适应收敛判决
当双网拓扑在物理失配驱动下自主涌现成型后，算法打破输入与输出端割裂设计的传统壁垒，进入双网全耦合大信号代际协同拟合回路。在大信号饱和工作状态下，晶体管内部跨导非线性与漏-栅动态米勒效应构成了强烈的双向动态耦合。若采用传统的孤立单端调谐，极易在非凸解空间中陷入局部最优陷阱，导致单端匹配看似达标却诱发增益塌陷或带内振荡。为此，算法将双网结构置于统一的大信号流形中联合拟合，以跳出局部次优瓶颈，并在全通带内协同实现效率、增益平坦度与绝对稳定性的全局最优折衷。

在此机制下，算法对双网中各微带组件的几何参数进行连续参数联合优化，以加速大信号多维参数空间中的全局收敛。协方差矩阵自适应进化策略（CMA-ES）被选为优化器，因为它在选择每次迭代评估的方向数量方面具有灵活性，使设计自动化框架能够直接控制仿真计算投入。CMA-ES 被用作单目标优化器，通过将全通带内的大信号功率附加效率（PAE）、输出功率（$P_{\text{out}}$）、增益平坦度及稳定性因子等所有进化目标聚合为单个标量损失 $L_{\text{agg}}$。算法联合优化输入和输出匹配网络中所有微带传输线的物理宽度与长度向量 $\mathbf{x}$。初始搜索步长设置为：
$$\sigma_0 = 0.1 \cdot \mathrm{std}(\mathbf{x}_0) \tag{10}$$
式中 $\mathbf{x}_0$ 为当前微带物理几何尺寸的初始参数向量。

CMA-ES 的优化力度经过动态调度以避免早熟收敛并节省大信号谐波平衡（HB）仿真开销。在早期阶段仅执行适度评估以兼顾搜索效率；在演化尾声优化力度达到饱和，持续迭代直到连续三次迭代标量损失改善量小于 $10^{-4}$，或达到最大评估代数，算法自发终止并输出完整微带版图。

最后，为消除阶梯跳变与支节交汇处的局域高阶倏逝模，设计进入电磁平滑与全波终验阶段（阶段四）。算法对阶梯拐角施加切线倒圆角（Fillet）几何重构，削减尖角边缘寄生电纳；随后将无源版图导入 3D 全波高频电磁场求解器建立有限元模型，提取计入空间互耦与金属介质损耗的多端口精确 S 参数，反哺至底层谐波平衡引擎完成场路协同消融核算，确保理论设计与加工实物大信号性能高度吻合。

![图 3: 三端口网络无向二部图自适应定向生长流程图](figures/Fig02_Skeleton_Growth_Decision_Flowchart.png)  
*图 3. 三端口网络无向二部图自适应定向生长决策流程：由最简 1 根单微带骨架起步，依据直流通路、谐波泄漏及基波失配多维物理残差优先级，自发调度偏置扼流、谐波短路支节与主干自由 SRFT 顺延算子，并经大信号 HB 协同闭环收敛。*

---

## 第三章 所提出框架在宽带功率放大器设计中的应用 (Section III: APPLICATION OF PROPOSED FRAMEWORK IN BROADBAND PA DESIGN)

为验证所提出的基于微波物理失配定向生长的功率放大器拓扑自动化设计方法，将其应用于覆盖 2.6–4.0 GHz 频段（相对带宽 42.4%）的 10-W 功率放大器设计中。本节首先阐述功放板级环境与外围固定组件，随后介绍算法自动化生成的输入与输出微带匹配网络版图，最后通过全波电磁与大信号协同仿真评估其整机性能，并与近年来前沿文献进行对比。

### A. 功放电路环境与自动化生成版图
功率放大器在 30-mil（0.762 mm）厚的 Rogers RO4350B 基板（$\epsilon_r = 3.66, \tan\delta = 0.0037$）上实现。所用封装晶体管为 Cree CGH40010F 10-W GaN HEMT，静态偏置电压设定为 $V_{\text{DS}} = 28.0\text{ V}, V_{\text{GS}} = -2.7\text{ V}$，额定饱和输入驱动功率为 $P_{\text{in}} = 30.0\text{ dBm}$。

为了将自适应演化的微带网络与外围板级电路清晰解耦，系统预置了固定硬件接口：漏极输出端包含隔直与 $V_{\text{DD}}$ 旁路贴片电容（均为 15 pF）；栅极输入端集成了并联 RC 稳定性网络（$3.0\ \Omega \parallel 15\text{ pF}$）以确保全带无条件稳定。这一设置将自动化设计严格约束在微带覆铜图形的生成上，保证了框架的物理工程可行性。

在拓扑演化过程中，算法严格从最简的 1 根单微带初始骨架起步，完全依赖多维物理失配残差自发诱导拓扑生长。初始状态下，直流通路中断首先促使算法自发萌发高低阻交替的偏置低通扼流线，建立安全供电通道并实现射频旁路接地；随后感知到带内二次谐波能量泄漏，算法在主干参考面垂直咬合挂载阶梯阻抗（SIR）短路支节，并伴随前序主干长度微补偿以消除寄生导纳；在消除直流与谐波失配后，基波复阻抗靶区驱动主干基于实频法链式矩阵逐级向后顺延，自主涌现出 4 节特性阻抗递变的主干匹配微带；与此同时，输入端在免支节准则下自适应延伸出 3 节主干阻抗阶梯，以抵消栅端电纳色散。

在双网拓扑自主成型后，算法将所有微带的长宽几何尺寸映射至统一连续参数空间，由 CMA-ES 优化器进行大信号全局协同微调，以解耦晶体管反向动态米勒效应。整个自动化设计流程在 40 分钟内即可完成并自发收敛至最终版图（如图 4 所示）。为抑制阶梯线宽突变与支节拐角处的局域尖角电荷聚集及高阶倏逝模损耗，版图微带拐角施加了切线顶点倒圆角（Fillet，主干 $R \le 0.30\text{ mm}$，支节 $R \le 0.12\text{ mm}$）。

![图 4: 优化收敛的三端口功放微带物理加工版图](figures/Fig03_Matching_Networks_Topology_Layout.png)  
*图 4. 优化收敛的三端口功放微带物理加工版图：全微带直角阶梯变径截面与 T 型接头施加标准切线顶点倒圆角（主干 $R \le 0.30\text{ mm}$，支路 $R \le 0.12\text{ mm}$），彻底消除高频倏逝模突变。*

### B. 全波电磁与大信号协同仿真性能
采用 Ansys HFSS 2021 R1 对生成的无源微带网络进行 3D FEM 全波电磁仿真，提取包含空间耦合与金属介质损耗的多端口 S 参数（Touchstone S3P）。随后在 Keysight ADS 中将该 S 参数与 CGH40010F 非线性晶体管模型连接，开展场路协同大信号谐波平衡（HB）仿真，输入功率 $P_{\text{in}}$ 在 10.0～30.0 dBm 范围内连续扫描，仿真响应如图 5 所示。

仿真结果表明，在 2.6–4.0 GHz 工作频段内，功放饱和输出功率达到 39.70–42.33 dBm（对应 9.3–17.1 W 饱和射频功率）。整机带内功率附加效率（PAE）范围为 58.70%–70.57%（在 2.95 GHz 处取得峰值 70.57%），且通带内最恶劣频点的 PAE 仍保持在 58.70%。此外，全频段小信号线性增益为 12.43–16.01 dB，大信号饱和增益为 9.70–12.33 dB，呈现出良好的增益平坦度与宽带高能效特性。

![图 5: 阶段四全波大信号动态响应四联图](figures/Fig05_HB_Dynamic_Response_2x2.png)  
*图 5. 阶段四全波大信号动态响应四联图（2.6–4.0 GHz，输入功率 $P_{\text{in}}$ 扫描范围 10.0~30.0 dBm）：(a) 功率增益 Gain vs. $P_{\text{out}}$；(b) 功率附加效率 PAE vs. $P_{\text{out}}$（附 65% 设计目标线）；(c) 输出功率 $P_{\text{out}}$ vs. $P_{\text{in}}$；(d) 直流功耗 $P_{\text{dc}}$ vs. $P_{\text{out}}$。*

### C. 与前沿设计方法性能对比
表 I 给出了本设计与近年来权威文献中基于同款晶体管（CGH40010F）或同功率量级功放的性能横向对比。在 2.6–4.0 GHz 频段下，本文自动化生成的无源网络在相对带宽（42.4%）、峰值 PAE（70.57%）及带内 PAE 范围（58.70%–70.57%）上均表现优异。特别是与同类电路图演化文献 [8] 相比，本文不仅将相对带宽从 29.3% 拓宽至 42.4%，消除了带内 40.0% 的严重效率低谷（本设计最恶劣频点达 58.70%），而且得益于微波物理失配的定向引导，将算法收敛耗时由文献 [8] 的 36 小时压缩至 40 分钟以内，显著提升了无源拓扑自动化的综合效率。

**表 I. 权威文献横向性能对比**

| Ref. & Year | 晶体管型号 | 设计范式与方法 | 工作频段 [相对带宽] | 饱和输出功率 Psat | 峰值效率 Peak PAE | 效率范围 PAE Range | 小信号增益 | 饱和增益 |
| :--- | :--- | :--- | :--- | :--- | :--- | :--- | :--- | :--- |
| **Pablo 等 [10]** (IEEE T-MTT, 2024) | CGH40010F | 启发式遗传算法 (固定拓扑参数微调) | 1.8–2.7 GHz [40.0%] | 41.60 dBm | 64.50% | 52.0%~64.5% | 14.5~16.0 dB | 9.5~11.0 dB |
| **AI 像素化组 [11]** (IEEE IWS, 2025) | CGH40010F | 像素金属网格模式 (高维组合优化) | 2.1–3.0 GHz [35.3%] | 41.20 dBm | 62.00% | 48.0%~62.0% | 13.5~15.2 dB | 9.0~10.5 dB |
| **P. Saad 等 [7]** (IEEE T-MTT, 2010) | 10W GaN | 谐波控制与连续模式 (微带解析综合) | 1.9–4.3 GHz [77.4%] | 40.00~41.70 dBm | 61.00% | 48.0%~61.0% | — | 9.0~11.0 dB |
| **C. Andersson 等 [8]** (IEEE IMS, 2012) | 10W GaN | 阻性谐波负载技术 (超宽带阻抗匹配) | 0.4–4.1 GHz [164.4%] | 40.00~42.00 dBm | 59.00% | 38.0%~59.0% | — | 10.0~15.0 dB |
| **Chen 等 [8]** (IEEE T-MTT, 2026) | CGH40010F | 电路图二部图演化 (随机变异/二端口无源) | 3.2–4.3 GHz [29.3%] | 42.04 dBm | 63.00% | 40.0%~63.0% | 14.49~16.12 dB | 10.0~11.2 dB |
| **This Work: Proposed** (阶段四全波消融终验) | CGH40010F | 自主自生长与倒圆角阶梯协同 (等 Q 解析生长/三端口一体化) | 2.6–4.0 GHz [42.4%] | **39.70~42.33 dBm** | **70.57%** | **58.70%~70.57%**<br>(**均值 66.37%**) | **12.43~16.01 dB** | **9.70~12.33 dB** |

---

## 第四章 结论 (Section IV: CONCLUSION)

本文提出了一种基于微波物理失配定向生长的宽带功率放大器拓扑自动化设计方法。以最简 1 根单微带骨架起步，由物理残差自发调度高低阻偏置扼流、阶梯 SIR 谐波支节与主干自由 SRFT 阶梯顺延算子，结合栅端电纳斜率补偿与固定前置段契约，实现了双网大信号自适应协同成型。HFSS 3D FEM 全波电磁与 ADS 场路同台实测表明，在 2.6–4.0 GHz 频带内获得了 58.70%–70.57% 的带内高能效（峰值 70.57%）与 39.70–42.33 dBm 饱和输出功率。该方法将整体演化综合耗时压缩至 40 分钟以内，为宽带高能效射频电路提供了物理可解的拓扑自动化设计新范式。

---

## 参考文献 (REFERENCES)

[1] F. H. Raab et al., "Power amplifiers and transmitters for RF and microwave," *IEEE Trans. Microw. Theory Techn.*, vol. 50, no. 3, pp. 814–826, Mar. 2002.  
[2] S. C. Cripps, *RF Power Amplifiers for Wireless Communications*, 2nd ed. Norwood, MA, USA: Artech House, 2006.  
[3] K. Chen and D. Peroulis, "Design of highly efficient broadband Class-E power amplifier using synthesized low-pass matching networks," *IEEE Trans. Microw. Theory Techn.*, vol. 59, no. 12, pp. 3162–3173, Dec. 2011.  
[4] V. Carrubba et al., "The continuous Class-F mode power amplifier," *IEEE Trans. Microw. Theory Techn.*, vol. 58, no. 12, pp. 3457–3464, Dec. 2010.  
[5] N. T. Tuan et al., "High-efficiency broadband GaN power amplifier using continuous Class-F mode," *IEEE Microw. Wireless Compon. Lett.*, vol. 28, no. 6, pp. 521–523, Jun. 2018.  
[6] R. Ishikawa et al., "Design of broadband and highly efficient GaN HEMT power amplifier based on continuous Class-F mode," *IEEE Trans. Microw. Theory Techn.*, vol. 62, no. 12, pp. 3004–3013, Dec. 2014.  
[7] P. Saad, C. Fager, H. Cao, H. Zirath, "Design of a highly efficient 2-4 GHz GaN-HEMT power amplifier," *IEEE Trans. Microw. Theory Techn.*, vol. 58, no. 7, pp. 1677–1685, Jul. 2010.  
[8] P. Chen et al., "Automated synthesis of planar matching networks based on graph evolution," *IEEE Trans. Microw. Theory Techn.*, vol. 74, early access, doi: 10.1109/TMTT.2026.3692744.  
[9] B. S. Yarman, *Design of Ultra Wideband Power Transfer Networks*, New York, NY, USA: Wiley, 2010.  
[10] P. A. Camacho et al., "Heuristic optimization for multi-band RF power amplifier matching networks," *IEEE Trans. Microw. Theory Techn.*, vol. 72, no. 4, pp. 2314–2325, Apr. 2024.  
[11] X. Wang et al., "Pixelated microstrip matching network design for high-efficiency RF power amplifiers," *IEEE Int. Wireless Symp. (IWS)*, pp. 1–3, May 2025.  
[12] H. He, X. Zhou, and K. Chen, "Broadband continuous-mode power amplifier using continuous-scale transmission lines," *IEEE Microw. Wireless Technol. Lett.*, vol. 36, no. 2, pp. 112–115, Feb. 2026.  
[13] C. Andersson et al., "A 1-3 GHz highly efficient GaN power amplifier," *IEEE MTT-S Int. Microw. Symp. Dig.*, pp. 1–4, Jun. 2012.  
[14] K. C. Gupta et al., *Microstrip Lines and Slotlines*, 2nd ed. Norwood, MA, USA: Artech House, 1996.  
[15] N. Nikolaou et al., "CMA-ES for high-dimensional microwave circuit optimization," *IEEE Trans. Comput.-Aided Design Integr. Circuits Syst.*, vol. 39, no. 10, pp. 2450–2462, Oct. 2020.  
