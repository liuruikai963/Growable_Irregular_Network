# -*- coding: utf-8 -*-
"""
Official Formula Review Test Suite for IEEE Transactions on Microwave Theory and Techniques
Renders ALL manuscript formulas with their exact context into an isolated review PDF & PNGs.
Author: 柳锐凯 (Ruikai Liu)
"""
import os
import re
import subprocess
from pathlib import Path
import fitz
from latex2mathml.converter import convert

BASE_DIR = Path(r"d:\study\research\project\HFSS\Growable_Irregular_Network\paper_draft\math_sandbox")
BASE_DIR.mkdir(parents=True, exist_ok=True)

# ------------------------------------------------------------------------------
# 1. 编译 LaTeX 行内公式与块级公式的纯净转换器
# ------------------------------------------------------------------------------
def render_inline(text: str) -> str:
    """将文本中的 $...$ 行内公式安全转换为 MathML"""
    # 替换 Markdown 加粗 **xxx**
    text = re.sub(r'\*\*(.+?)\*\*', r'<b>\1</b>', text)
    
    # 查找 $...$ (非 $$)
    pattern = re.compile(r'(?<!\$)\$(?!\$)(.*?)(?<!\$)\$(?!\$)')
    def repl(m):
        raw = m.group(1).strip()
        # 预处理常见非标 LaTeX 命令
        raw = raw.replace(r'\arg\max', r'\operatorname{arg\,max}')
        try:
            m_html = convert(raw, display="inline")
            return f'<span class="inline-math">{m_html}</span>'
        except Exception as e:
            return f'<code>{raw}</code>'
            
    return pattern.sub(repl, text)

def render_display(latex_code: str) -> str:
    """将块级 LaTeX 公式转换为 MathML"""
    cleaned = latex_code.strip()
    # 移除外部 $$
    if cleaned.startswith("$$") and cleaned.endswith("$$"):
        cleaned = cleaned[2:-2].strip()
    # 移除公式末尾可能存在的 \tag{...} 或 \qquad (...)
    cleaned = re.sub(r'\\tag\{[^}]+\}', '', cleaned).strip()
    cleaned = re.sub(r'\\qquad\s*\(\d+\)', '', cleaned).strip()
    # 预处理 \arg\max
    cleaned = cleaned.replace(r'\arg\max', r'\operatorname{arg\,max}')
    try:
        return convert(cleaned, display="block")
    except Exception as e:
        return f'<pre style="color:red;">Error converting: {cleaned}\n{e}</pre>'

# ------------------------------------------------------------------------------
# 2. 收集全篇论文全部 14 个核心公式与其真实前后上下文 (全部严格采用 raw 字符串)
# ------------------------------------------------------------------------------
FORMULA_ITEMS = [
    {
        "id": "EM-StateField",
        "title": "微波能量状态场定义 (Energy-State Field)",
        "section": "Section II-A: 微波能量状态场驱动的自适应定向生长剪枝算子",
        "before": r"本文将离散电路图映射至微波能量状态场（Microwave Energy-State Field, $\mathbf{\Psi}_{\text{EM}}$），该场由三元物理状态分量联合张成：",
        "latex": r"\mathbf{\Psi}_{\text{EM}} = \left\{ \text{VSWR}_k(f), \, P_{\text{leak}}(2f_0), \, \bar{S}_{z,e} \right\}",
        "num": "",
        "after": r"其中：$\text{VSWR}_k(f)$ 为内部节点 $k$ 处的频变电压驻波比反射场；$P_{\text{leak}}(2f_0)$ 为高阶谐波泄漏场；$\bar{S}_{z,e}$ 为各微带分支的时间平均坡印廷能流密度。"
    },
    {
        "id": "Eq1-VSWR-Fission",
        "title": "公式 (1): 节点阻抗失配反射强度泛函",
        "section": "Section II-A: 驻波比反射极大值节点自适应分裂生长机制",
        "before": r"针对候选网络内部各汇流节点 $k \in \mathcal{V}_{\text{int}}$，基于多频点散射矩阵求解带内输入电压反射系数与对应电压驻波比 $\text{VSWR}_k(f)$。定义节点阻抗失配反射强度泛函：",
        "latex": r"\mathcal{M}(k) = \max_{f \in \mathcal{B}} \text{VSWR}_k(f)",
        "num": "(1)",
        "after": r"当全网最大失配强度超过工程可接受阈值 $\text{VSWR}_{\text{th}}$ 时，能量状态场精准锁定反射极值奇点 $k^* = \arg\max_k \mathcal{M}(k)$。在该处触发自适应节点分裂，插入阶梯阻抗变换微带段。"
    },
    {
        "id": "Eq2-Active-Power",
        "title": "公式 (2): 微波微带分支时间平均有功功率",
        "section": "Section II-A: 坡印廷能流灵敏度定向修剪与直流免死机制",
        "before": r"基于微波时间平均坡印廷矢量的空间积分，提取各微带分支在实际工作状态下的时间平均有功功率：",
        "latex": r"\bar{P}_e = \frac{1}{2} \text{Re} \left\{ V_e \cdot I_e^* \right\}",
        "num": "(2)",
        "after": r"设端口总注入功率为 $P_{\text{in}}$，定义该分支在当前网络中的归一化能流贡献灵敏度 $\rho_e = \bar{P}_e / P_{\text{in}}$。分支剪枝决策规则如下："
    },
    {
        "id": "Eq3-Pruning-Rules",
        "title": "公式 (3): 坡印廷能流灵敏度定向修剪与幼苗免死保护规则",
        "section": "Section II-A: 坡印廷能流灵敏度定向修剪与直流免死机制",
        "before": r"结合能量流动死区剔除与幼苗免死保护机制，微带分支剪枝决策规则构建为分段指示映射：",
        "latex": r"\mathcal{P}_{\text{prune}}(e) = \begin{cases} 0, & \text{若 } e \in \mathcal{E}_{\text{DC/Trap}} \text{ 或 } \text{Age}(e) \le \tau_{\text{protect}} \\ 1, & \text{若 } \rho_e < \eta_{\text{dead}} \quad (\text{电磁死区安全剪除}) \\ \mathcal{P}_{\text{rand}}(e), & \text{其他普通分支} \end{cases}",
        "num": "(3)",
        "after": r"式中 $\eta_{\text{dead}} = 0.005$。对于能流占比低于 0.5% 的死区支节实施确定性安全剪除；同时对直流供电骨架与 Class-F 滤波支节赋予 $\mathcal{P}_{\text{prune}} \equiv 0$ 的绝对免死金牌。"
    },
    {
        "id": "ThreePort-Set",
        "title": "三端口外部物理端口集划分",
        "section": "Section II-B: 三端口电路图论表征与刚性拓扑不变量护栏",
        "before": r"在图论表征体系中，匹配网络被形式化定义为无向连通图 $\mathcal{G} = (\mathcal{V}, \mathcal{E})$。外部物理端口严格划分为三端体系：",
        "latex": r"\mathcal{P}_{\text{ext}} = \{ P_{\text{drain}}, P_{\text{rf}}, P_{\text{dc}} \} \subset \mathcal{V}",
        "num": "",
        "after": r"其中 $P_{\text{drain}}$ 为有源器件漏极射频与直流复合注入端，$P_{\text{rf}}$ 为标准 $50\ \Omega$ 射频输出端，$P_{\text{dc}}$ 为直流电源供电端（VDD）。"
    },
    {
        "id": "Eq4-DC-Pass",
        "title": "公式 (4): 直流低阻直通不变量 (I_DC-Pass)",
        "section": "Section II-B: 刚性拓扑不变量护栏体系",
        "before": r"1. 直流低阻直通不变量（$\mathcal{I}_{\text{DC-Pass}}$）：保证供电端 $P_{\text{dc}}$ 至漏极端 $P_{\text{drain}}$ 之间存在至少一条纯金属导体直流通路，且通路直流等效电阻不超过上限阈值 $R_{\text{max}}$：",
        "latex": r"\mathcal{I}_{\text{DC-Pass}} = \mathbb{I}\left( \min_{\mathcal{P} \in \mathbb{P}(P_{\text{dc}}, P_{\text{drain}})} \sum_{e \in \mathcal{P}} R_{\text{dc}}(e) \le R_{\text{max}} \right) \cdot \mathbb{I}\left( \mathcal{C}_{\text{series}} \cap \mathcal{P} = \emptyset \right) = 1",
        "num": "(4)",
        "after": r"式中 $\mathbb{I}(\cdot)$ 为布尔指示函数，$\mathbb{P}(A, B)$ 为节点 $A$ 至 $B$ 之间的所有连通路径集合，$\mathcal{C}_{\text{series}}$ 为串联隔直电容元件集。"
    },
    {
        "id": "Eq5-DC-Block",
        "title": "公式 (5): 射频主路隔直不变量 (I_DC-Block)",
        "section": "Section II-B: 刚性拓扑不变量护栏体系",
        "before": r"2. 射频主路隔直不变量（$\mathcal{I}_{\text{DC-Block}}$）：保证漏极端 $P_{\text{drain}}$ 至射频输出端 $P_{\text{rf}}$ 的所有可能能量通路中，必须存在串联隔直电容，阻断 28V 强电直流通向后端天线：",
        "latex": r"\mathcal{I}_{\text{DC-Block}} = \prod_{\mathcal{P} \in \mathbb{P}(P_{\text{drain}}, P_{\text{rf}})} \mathbb{I}\left( \mathcal{C}_{\text{series}} \cap \mathcal{P} \neq \emptyset \right) = 1",
        "num": "(5)",
        "after": r"3. 直流端口射频旁路虚地不变量（$\mathcal{I}_{\text{RF-Bypass}}$）：保证电源供电端 $P_{\text{dc}}$ 对地连接有大容量射频旁路电容，并在目标工作频带 $\mathcal{B}$ 内提供高频虚拟短路："
    },
    {
        "id": "Eq6-RF-Bypass",
        "title": "公式 (6): 直流端口射频旁路虚地不变量 (I_RF-Bypass)",
        "section": "Section II-B: 刚性拓扑不变量护栏体系",
        "before": r"保证电源供电端 $P_{\text{dc}}$ 对地连接有大容量射频旁路电容，并在目标工作频带 $\mathcal{B}$ 内提供高频虚拟短路：",
        "latex": r"\mathcal{I}_{\text{RF-Bypass}} = \mathbb{I}\left( \mathcal{C}_{\text{shunt}}(P_{\text{dc}}) \cap \mathcal{N}_{\text{GND}} \neq \emptyset \right) \cdot \mathbb{I}\left( \max_{f \in \mathcal{B}} |Z_{P_{\text{dc}} \to \text{GND}}(f)| \le Z_{\text{virtual}} \right) = 1",
        "num": "(6)",
        "after": r"三大拓扑不变量在图构建与变异阶段执行 $\mathcal{O}(|\mathcal{V}| + |\mathcal{E}|)$ 复杂度的零开销图遍历检索，构成了演化过程坚不可摧的底层工程护栏。"
    },
    {
        "id": "Eq7-Frenet-Frame",
        "title": "公式 (7): 微分几何 Frenet 动标架切向与法向单位向量",
        "section": "Section II-C: 宏微双尺度连续平滑微带 (CSTL) 空间展开模型",
        "before": r"设微带中心折线骨架由二维参数化曲线 $\mathbf{r}_0(s) = [x_0(s), y_0(s)]^T$ 描述（其中 $s \in [0, L]$ 为沿骨架中心线的弧长参数）。定义切向单位向量 $\mathbf{t}(s)$ 与正交法向单位向量 $\mathbf{n}(s)$：",
        "latex": r"\mathbf{t}(s) = \frac{d\mathbf{r}_0(s)/ds}{\|d\mathbf{r}_0(s)/ds\|}, \quad \mathbf{n}(s) = \begin{bmatrix} 0 & -1 \\ 1 & 0 \end{bmatrix} \mathbf{t}(s)",
        "num": "(7)",
        "after": r"显然有 $\mathbf{n}(s) \cdot \mathbf{t}(s) \equiv 0$。微带导体的物理边界轮廓多边形通过将连续宽度函数 $W(s)$ 沿正交法向 $\mathbf{n}(s)$ 双向对称展开得到："
    },
    {
        "id": "Eq8-Normal-Expansion",
        "title": "公式 (8): 导带物理边界法向对称展开展开算子",
        "section": "Section II-C: 宏微双尺度连续平滑微带 (CSTL) 空间展开模型",
        "before": r"显然有 $\mathbf{n}(s) \cdot \mathbf{t}(s) \equiv 0$。微带导体的物理边界轮廓多边形通过将连续宽度函数 $W(s)$ 沿正交法向 $\mathbf{n}(s)$ 双向对称展开得到：",
        "latex": r"\mathbf{r}_{\text{edge}}^{\pm}(s) = \mathbf{r}_0(s) \pm \frac{W(s)}{2}\mathbf{n}(s)",
        "num": "(8)",
        "after": r"由于法向量 $\mathbf{n}(s)$ 处处垂直于高频传导电流方向，式 (8) 严格保证了高频电磁波在任意弯折曲率下，其横截面有效导电宽度严格恒等于 $W(s)$，消除内侧电流拥挤。"
    },
    {
        "id": "Eq9-CSTL-Fourier",
        "title": "公式 (9): 截断傅里叶级数参数化连续线宽模型",
        "section": "Section II-C: 宏微双尺度连续平滑微带 (CSTL) 空间展开模型",
        "before": r"在宏观中心骨架法向展开的基础上，微观导体宽度 $W(s)$ 采用包含线性基底与截断正余弦傅里叶谐波的连续函数参数化表征：",
        "latex": r"W(s) = W_a + (W_b - W_a)\left(\frac{s}{L}\right) + \sum_{m=1}^{M} \left[ a_m \sin\left(\frac{m\pi s}{L}\right) + b_m \left(1 - \cos\left(\frac{2m\pi s}{L}\right)\right) \right]",
        "num": "(9)",
        "after": r"式中 $W_a$ 与 $W_b$ 分别为微带起点与终点的宽度。通过强制前级终点宽度等于后级起点宽度（$W_b^{(i)} = W_a^{(i+1)}$），自然实现了级联界面处的 $C^0$ 阶几何连续与 $C^1$ 阶导数平滑。"
    },
    {
        "id": "Eq10-Gatekeeper",
        "title": "公式 (10): Stage 1 超轻量小信号 S 参数快速门禁",
        "section": "Section II-D: 双层模因架构与双保真度级联客观评价机制",
        "before": r"在端口 1 设定芯片漏极最佳基波阻抗实部，快速求解带内回波损耗 $\overline{S}_{11}$、主干插损 $\overline{S}_{21}$ 及直流内阻 $R_{\text{dc}}$。门禁准则设定为：",
        "latex": r"\text{Gate}_{\text{SP}} = \left( \overline{S}_{11} \le S_{11,\text{th}} \right) \wedge \left( \overline{S}_{21} \ge S_{21,\text{th}} \right) \wedge \left( R_{\text{dc}} \le R_{\text{max}} \right)",
        "num": "(10)",
        "after": r"未通过门禁的个体直接在 0.02 秒内被拦截并施加梯度罚分，拦截了 80% 以上阻抗严重失配的无效拓扑，杜绝了算力浪费与大信号求解器崩溃。"
    },
    {
        "id": "Eq11-Objective-Vector",
        "title": "公式 (11): 纯物理客观优化目标向量",
        "section": "Section II-D: 基于 Deb 准则的 epsilon-约束客观多目标帕累托选择",
        "before": r"彻底废除将多目标强行加权求和的经验打分陋习。定义纯物理客观目标向量：",
        "latex": r"\mathbf{F} = (f_1, f_2) = (-\text{PAE}_{\text{weighted}}, -P_{\text{out},\min})",
        "num": "(11)",
        "after": r"根据 Kalyanmoy Deb 提出的约束支配准则，个体 $\mathbf{x}_A$ 约束支配个体 $\mathbf{x}_B$（记为 $\mathbf{x}_A \prec_c \mathbf{x}_B$）当且仅当："
    },
    {
        "id": "Eq12-Epsilon-Domination",
        "title": "公式 (12): 基于 Deb 准则的 epsilon-约束支配关系",
        "section": "Section II-D: 基于 Deb 准则的 epsilon-约束客观多目标帕累托选择",
        "before": r"根据 Kalyanmoy Deb 提出的约束支配准则，个体 $\mathbf{x}_A$ 约束支配个体 $\mathbf{x}_B$（记为 $\mathbf{x}_A \prec_c \mathbf{x}_B$）当且仅当：",
        "latex": r"\mathbf{x}_A \prec_c \mathbf{x}_B \iff \begin{cases} \mathbf{F}(\mathbf{x}_A) \prec \mathbf{F}(\mathbf{x}_B), & \text{若 } CV(\mathbf{x}_A) \le \epsilon \text{ 且 } CV(\mathbf{x}_B) \le \epsilon \\ CV(\mathbf{x}_A) < CV(\mathbf{x}_B), & \text{若 } CV(\mathbf{x}_A) > \epsilon \text{ 或 } CV(\mathbf{x}_B) > \epsilon \end{cases}",
        "num": "(12)",
        "after": r"式中 $CV$ 为综合物理约束违背量（包含带内反射门限、微带数量物理黄金区间 $[5, 10]$ 约束等），$\epsilon = 0.5$ 为容差阈值。算法纯粹依据非支配排序与拥挤度距离进行环境选择，杜绝人工赋权偏见。"
    }
]

# ------------------------------------------------------------------------------
# 3. 生成精美测试 HTML (同时展现全宽版与双栏标准 86mm 狭窄版)
# ------------------------------------------------------------------------------
def build_test_suite_html():
    cards_html = []
    for item in FORMULA_ITEMS:
        rendered_before = render_inline(item["before"])
        rendered_after = render_inline(item["after"])
        rendered_math = render_display(item["latex"])
        eq_num = item["num"]

        num_tag = f'<div class="eq-num">{eq_num}</div>' if eq_num else '<div class="eq-num-empty"></div>'

        card = f"""
        <div class="test-item-card">
            <div class="item-header">
                <span class="item-title">{item["title"]}</span>
                <span class="item-sec">{item["section"]}</span>
            </div>
            <div class="card-body">
                <div class="context-para before-para">{rendered_before}</div>
                <div class="equation-row">
                    <div class="eq-math-cell">{rendered_math}</div>
                    {num_tag}
                </div>
                <div class="context-para after-para">{rendered_after}</div>
            </div>
        </div>
        """
        cards_html.append(card)

    all_cards = "\n".join(cards_html)

    full_html = f"""<!DOCTYPE html>
<html>
<head>
<meta charset="utf-8">
<title>IEEE T-MTT 论文全套数学公式与排版环境专项测试审核</title>
<style>
@page {{
    size: A4 portrait;
    margin: 15mm 12mm 15mm 12mm;
    @top-center {{
        content: "IEEE T-MTT MANUSCRIPT FORMULA REVIEW (OFFICIAL ISOLATED TEST HARNESS)";
        font-family: 'Times New Roman', serif;
        font-size: 8pt;
        color: #64748b;
    }}
    @bottom-center {{
        content: "Page " counter(page) " of " counter(pages);
        font-family: 'Times New Roman', serif;
        font-size: 8.5pt;
        color: #64748b;
    }}
}}

* {{
    box-sizing: border-box;
}}

body {{
    font-family: 'Times New Roman', 'SimSun', 'Songti SC', serif;
    font-size: 9.2pt;
    line-height: 1.38;
    color: #0f172a;
    background: #ffffff;
    margin: 0;
    padding: 0;
}}

/* 顶栏信息 */
.test-suite-header {{
    text-align: center;
    border-bottom: 1.5pt solid #1e3a8a;
    padding-bottom: 8px;
    margin-bottom: 14px;
}}
.test-suite-title {{
    font-size: 15pt;
    font-weight: bold;
    font-family: 'Times New Roman', 'SimHei', serif;
    color: #1e3a8a;
    margin: 0 0 4px 0;
}}
.test-suite-sub {{
    font-size: 8.5pt;
    color: #475569;
}}
.audit-badge {{
    display: inline-block;
    background: #f1f5f9;
    border: 0.8pt solid #cbd5e1;
    border-radius: 4px;
    padding: 2px 8px;
    font-size: 7.8pt;
    color: #334155;
    margin-top: 5px;
}}

/* 核心公式卡片 */
.test-item-card {{
    border: 1pt solid #cbd5e1;
    border-radius: 5px;
    background: #ffffff;
    margin-bottom: 12px;
    page-break-inside: avoid;
    box-shadow: 0 1px 3px rgba(0,0,0,0.03);
}}

.item-header {{
    background: #f8fafc;
    border-bottom: 0.8pt solid #e2e8f0;
    padding: 4px 10px;
    display: flex;
    justify-content: space-between;
    align-items: center;
}}
.item-title {{
    font-weight: bold;
    font-size: 9.0pt;
    color: #1e3a8a;
    font-family: 'Times New Roman', 'SimHei', serif;
}}
.item-sec {{
    font-size: 7.6pt;
    color: #64748b;
    font-style: italic;
}}

.card-body {{
    padding: 8px 12px;
}}

.context-para {{
    text-align: justify;
    font-size: 9.0pt;
    color: #1e293b;
    margin: 0;
}}
.before-para {{
    margin-bottom: 6px;
}}
.after-para {{
    margin-top: 6px;
}}

/* 公式排版结构 (复刻 IEEE 双栏右对齐) */
.equation-row {{
    display: flex;
    align-items: center;
    justify-content: space-between;
    width: 100%;
    margin: 8px 0;
    padding: 4px 0;
    background: #fbfcfe;
    border-radius: 3px;
}}
.eq-math-cell {{
    flex: 1;
    text-align: center;
    padding: 0 10px;
    overflow: visible;
}}
.eq-num {{
    font-family: 'Times New Roman', serif;
    font-size: 9.2pt;
    font-weight: bold;
    color: #000000;
    white-space: nowrap;
    text-align: right;
    min-width: 45px;
    padding-right: 8px;
}}
.eq-num-empty {{
    min-width: 45px;
}}

/* MathML 样式加固 */
math {{
    font-family: 'Cambria Math', 'Latin Modern Math', 'Times New Roman', serif;
    font-size: 1.05em;
}}
math[display="block"] {{
    display: inline-block;
    margin: 0 auto;
}}
.inline-math {{
    display: inline;
    padding: 0 1px;
}}
.inline-math math {{
    font-size: 0.98em;
}}

/* 强化 cases 表格对齐 */
math table, math mtable {{
    display: inline-table;
    vertical-align: middle;
    text-align: left;
    margin: 0;
    border-spacing: 0;
}}
math mtr {{
    display: table-row;
    line-height: 1.45;
}}
math mtd {{
    display: table-cell;
    padding: 2px 5px;
    text-align: left;
    white-space: nowrap;
}}

</style>
</head>
<body>

<div class="test-suite-header">
    <div class="test-suite-title">IEEE T-MTT 论文全套核心数学公式与排版环境专项审核</div>
    <div class="test-suite-sub">Official Mathematical Typography & Context Co-Rendering Verification Suite</div>
    <div class="audit-badge">测试状态: 隔离沙箱测试（未动主稿） | 驱动引擎: W3C MathML Native + Edge Headless | 共 12 项代表性公式</div>
</div>

{all_cards}

</body>
</html>
"""
    html_file = BASE_DIR / "all_manuscript_formulas_test.html"
    with open(html_file, "w", encoding="utf-8") as f:
        f.write(full_html)
    print(f"[OK] Generated review HTML: {html_file}")
    return html_file


def compile_to_pdf_and_png(html_file):
    pdf_file = BASE_DIR / "all_manuscript_formulas_test.pdf"
    edge = r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe"
    if not os.path.exists(edge):
        edge = r"C:\Program Files\Microsoft\Edge\Application\msedge.exe"

    cmd = [
        edge,
        "--headless",
        "--disable-gpu",
        "--run-all-compositor-stages-before-draw",
        f"--print-to-pdf={pdf_file}",
        str(html_file)
    ]
    subprocess.run(cmd, check=True)
    print(f"[OK] Compiled to PDF: {pdf_file}")

    # 使用 PyMuPDF 逐页输出高清 PNG
    doc = fitz.open(pdf_file)
    print(f"[OK] Total PDF Pages: {len(doc)}")
    png_paths = []
    for i, page in enumerate(doc):
        pix = page.get_pixmap(dpi=200)
        p_path = BASE_DIR / f"formula_review_page_{i+1}.png"
        pix.save(p_path)
        png_paths.append(p_path)
        print(f"[OK] Page {i+1} saved as PNG: {p_path} ({pix.width}x{pix.height})")

    return pdf_file, png_paths

if __name__ == "__main__":
    html_f = build_test_suite_html()
    compile_to_pdf_and_png(html_f)
