# -*- coding: utf-8 -*-
"""
IEEE Transactions on Microwave Theory and Techniques (T-MTT)
Official Publication-Grade Two-Column Manuscript & PDF Compiler
Author: 柳锐凯 (Ruikai Liu)
Affiliation: 杭州电子科技大学电子信息学院 (School of Electronics and Information, Hangzhou Dianzi University)
"""

import os
import sys
import re
import subprocess
import shutil
from latex2mathml.converter import convert

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
FIG_DIR = os.path.join(BASE_DIR, "figures")
ZH_DIR = os.path.join(BASE_DIR, "zh")
EN_DIR = os.path.join(BASE_DIR, "en")
PDF_DIR = os.path.join(BASE_DIR, "pdf")

os.makedirs(PDF_DIR, exist_ok=True)
os.makedirs(ZH_DIR, exist_ok=True)
os.makedirs(EN_DIR, exist_ok=True)

EDGE_EXE = r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe"
if not os.path.exists(EDGE_EXE):
    EDGE_EXE = r"C:\Program Files\Microsoft\Edge\Application\msedge.exe"

# ==============================================================================
# CSS 样式: 严格复刻 IEEE Transactions (T-MTT) 官方双栏排版标准
# ==============================================================================
IEEE_CSS = """
@page {
    size: A4 portrait;
    margin: 18mm 13mm 18mm 13mm;
    @top-center {
        content: "IEEE TRANSACTIONS ON MICROWAVE THEORY AND TECHNIQUES (MANUSCRIPT SUBMISSION)";
        font-family: 'Times New Roman', Times, serif;
        font-size: 8pt;
        color: #475569;
    }
    @bottom-center {
        content: "Page " counter(page) " of " counter(pages);
        font-family: 'Times New Roman', Times, serif;
        font-size: 8.5pt;
        color: #475569;
    }
}

* {
    box-sizing: border-box;
}

body {
    font-family: 'Times New Roman', 'SimSun', 'Songti SC', serif;
    font-size: 9.15pt;
    line-height: 1.28;
    color: #000000;
    margin: 0;
    padding: 0;
    background: #ffffff;
}

.paper-header {
    width: 100%;
    text-align: center;
    margin-bottom: 8px;
    padding-bottom: 4px;
}

.running-banner {
    font-size: 8pt;
    font-weight: normal;
    font-family: 'Times New Roman', serif;
    color: #334155;
    margin-bottom: 8px;
    letter-spacing: 0.5px;
}

.paper-title {
    font-size: 26pt;
    font-weight: 900;
    font-family: 'SimHei', 'Microsoft YaHei', 'PingFang SC', sans-serif;
    line-height: 1.28;
    color: #000000;
    margin: 4pt 0 12pt 0;
    padding: 0 5px;
    text-align: center;
    letter-spacing: 0.5px;
}

.author-line {
    font-size: 10.5pt;
    font-weight: normal;
    color: #111827;
    margin-bottom: 4px;
    font-family: 'Times New Roman', 'SimSun', serif;
}

.author-affiliation {
    font-size: 8.8pt;
    font-style: italic;
    color: #4b5563;
    margin-bottom: 12px;
}

.abstract-container {
    width: 100%;
    padding: 0 10px;
    margin-bottom: 10px;
}

.abstract-body {
    font-size: 8.5pt;
    font-weight: normal;
    line-height: 1.30;
    text-align: justify;
    margin-bottom: 5px;
}

.abstract-title {
    font-weight: bold;
    font-style: italic;
    font-size: 8.5pt;
}

.index-terms {
    font-size: 8.5pt;
    line-height: 1.30;
    text-align: justify;
}

.index-terms-title {
    font-weight: bold;
    font-style: italic;
    font-size: 8.5pt;
}

.header-divider {
    width: 100%;
    height: 0.75pt;
    background-color: #000000;
    margin: 6px 0 10px 0;
}

.two-column-body {
    column-count: 2;
    column-gap: 5.5mm;
    text-align: justify;
    width: 100%;
}

p {
    margin: 0 0 7.5pt 0;
    text-indent: 2em;
    line-height: 1.34;
    orphans: 2;
    widows: 2;
}

p.first-para {
    text-indent: 0;
    margin: 0 0 7.5pt 0;
    line-height: 1.34;
}

.drop-cap {
    float: left;
    font-size: 34pt;
    line-height: 28pt;
    padding-top: 2pt;
    padding-right: 4pt;
    padding-bottom: 0;
    font-family: 'Times New Roman', serif;
    font-weight: bold;
    color: #000000;
}

h2.ieee-h1 {
    font-size: 9.3pt;
    font-weight: bold;
    text-align: center;
    text-transform: uppercase;
    margin-top: 7pt;
    margin-bottom: 3pt;
    letter-spacing: 0.6px;
    break-after: avoid;
    font-family: 'Times New Roman', 'SimHei', serif;
}

h3.ieee-h2 {
    font-size: 9.1pt;
    font-weight: bold;
    font-style: italic;
    text-align: left;
    margin-top: 5.0pt;
    margin-bottom: 2.5pt;
    text-indent: 0;
    break-after: avoid;
    font-family: 'Times New Roman', 'SimHei', serif;
}

h4.ieee-h3 {
    font-size: 8.8pt;
    font-style: italic;
    font-weight: bold;
    text-align: left;
    margin-top: 4.0pt;
    margin-bottom: 2pt;
    text-indent: 0;
    break-after: avoid;
}

.fig-single {
    width: 100%;
    margin: 3pt 0 2pt 0;
    text-align: center;
}

.fig-single img {
    width: 100%;
    height: auto;
    max-height: 115mm;
    object-fit: contain;
    border: 0.5pt solid #cbd5e1;
    display: block;
    margin: 0 auto 2pt auto;
    background: #ffffff;
}

.fig-wide {
    column-span: all;
    width: 100%;
    margin: 7pt 0 4pt 0;
    text-align: center;
    break-inside: avoid;
}

.fig-wide img {
    width: 98%;
    max-height: 75mm;
    object-fit: contain;
    border: 0.5pt solid #cbd5e1;
    display: block;
    margin: 0 auto 3pt auto;
    background: #ffffff;
}

.fig-wide img[src*="Lifecycle_Dual_Domain"] {
    width: 96%;
    height: auto;
    max-height: 48mm;
}

.fig-wide img[src*="Growth_Scope_Lifecycle"] {
    width: 96%;
    height: auto;
    max-height: 110mm;
}

.fig-wide img[src*="Decision_Flowchart"] {
    width: 82%;
    height: auto;
    max-height: 38mm;
}

.fig-wide img[src*="HB_Dynamic_Response"] {
    width: 95%;
    height: auto;
    max-height: 52mm;
}

.fig-wide:has(img[src*="Fig01_Skeleton_Growth_Decision_Flowchart"]) {
    margin: 3pt 0 1pt 0;
}

.fig-caption {
    font-size: 7.8pt;
    line-height: 1.22;
    color: #1e293b;
    margin-top: 2pt;
    margin-bottom: 5pt;
    text-align: justify;
    text-indent: 0;
}

.fig-caption b {
    font-weight: bold;
}

.table-container {
    width: 100%;
    margin: 6pt 0;
    break-inside: avoid;
}

.table-wide {
    column-span: all;
    width: 100%;
    margin: 8pt 0;
    break-inside: avoid;
}

.table-title {
    font-size: 8.0pt;
    font-weight: bold;
    text-align: center;
    text-transform: uppercase;
    margin-bottom: 3pt;
    letter-spacing: 0.4px;
}

table.ieee-table {
    width: 100%;
    border-collapse: collapse;
    font-size: 7.8pt;
    line-height: 1.22;
    text-align: center;
    border-top: 1.2pt solid #000000;
    border-bottom: 1.2pt solid #000000;
}

table.ieee-table th {
    font-weight: bold;
    border-bottom: 0.6pt solid #000000;
    padding: 3pt 2pt;
    background: #f8fafc;
}

table.ieee-table td {
    padding: 2.5pt 2pt;
    border-bottom: 0.3pt solid #e2e8f0;
}

math {
    font-family: 'Cambria Math', 'STIX Two Math', 'Times New Roman', serif;
    color: #000000;
}

math * {
    color: #000000;
}

.inline-math math {
    font-size: 9.15pt;
}

.eq-block {
    width: 100%;
    max-width: 100%;
    margin: 4.0pt 0;
    display: flex;
    justify-content: space-between;
    align-items: center;
    font-family: 'Times New Roman', Times, serif;
    font-size: 8.6pt;
    break-inside: avoid;
    box-sizing: border-box;
}

.eq-content {
    flex-grow: 1;
    min-width: 0;
    text-align: center;
    padding: 0 2px;
}

.eq-content math {
    font-size: 8.6pt;
    max-width: 100%;
}

.eq-content math mtd {
    text-align: left;
}

.eq-num {
    text-align: right;
    font-family: 'Times New Roman', serif;
    font-size: 8.6pt;
    font-style: normal;
    font-weight: normal;
    min-width: 24px;
    flex-shrink: 0;
    color: #000000;
}

.ref-item {
    font-size: 8.0pt;
    line-height: 1.22;
    text-indent: -1.6em;
    padding-left: 1.6em;
    margin-bottom: 3.5pt;
    text-align: justify;
}

ul, ol {
    margin: 2pt 0 4pt 0;
    padding-left: 18px;
    font-size: 9.0pt;
}

li {
    margin-bottom: 2pt;
    text-indent: 0;
    text-align: justify;
}

/* 优雅数学排版辅助样式 */
.frac {
    display: inline-block;
    vertical-align: middle;
    text-align: center;
    padding: 0 2px;
    font-size: 8.5pt;
}
.frac > span {
    display: block;
}
.frac .num {
    border-bottom: 0.8pt solid #000;
    padding-bottom: 1px;
}
.frac .denom {
    padding-top: 1px;
}
.overline {
    text-decoration: overline;
}
.cases-bracket {
    display: inline-flex;
    align-items: center;
    vertical-align: middle;
}
.cases-curly {
    font-size: 24pt;
    font-weight: 100;
    line-height: 1;
    margin-right: 3px;
    font-family: 'Times New Roman', serif;
}
.cases-table {
    display: inline-table;
    vertical-align: middle;
    text-align: left;
    font-size: 8.5pt;
}
.cases-row {
    display: table-row;
    line-height: 1.45;
}
.cases-cell {
    display: table-cell;
    padding: 1px 4px;
    text-align: left;
}
"""

def format_markdown_inline(text: str) -> str:
    """
    全面解析 Markdown 行内标记:
    1. 彻底清除 **加粗** 并替换为 <b>...</b>
    2. 解析 *斜体* 并替换为 <i>...</i>
    """
    # 先处理加粗 **xxx**
    text = re.sub(r'\*\*(.+?)\*\*', r'<b>\1</b>', text)
    # 处理孤立斜体 *xxx* (注意排除带有空格或标签的边缘)
    text = re.sub(r'(?<!\*)\*([^\*\n<>]+?)\*(?!\*)', r'<i>\1</i>', text)
    return text


def format_latex_fallback(eq_text: str) -> str:
    """
    将复杂的 LaTeX 公式（含 cases、frac、overline 等）高质量转换为 HTML 结构化语义标签
    确保即使无网络/MathJax 未加载时也能呈现极致优雅的出版级数学公式，绝对不暴露代码
    """
    text = eq_text.strip()
    if text.startswith('$$') and text.endswith('$$') and len(text) >= 4:
        text = text[2:-2].strip()
    elif text.startswith('$') and text.endswith('$') and len(text) >= 2:
        text = text[1:-1].strip()

    # 处理 cases 环境
    cases_match = re.search(r'\\begin\{cases\}(.*?)\\end\{cases\}', text, re.DOTALL)
    if cases_match:
        inner_cases = cases_match.group(1).strip()
        rows = inner_cases.split(r'\\')
        cases_html = ['<div class="cases-bracket"><span class="cases-curly">{</span><div class="cases-table">']
        for row in rows:
            row_clean = row.strip()
            if not row_clean:
                continue
            cells = row_clean.split('&')
            cases_html.append('<div class="cases-row">')
            for cell in cells:
                c_txt = cell.strip()
                # 递归处理单元格内容
                c_html = format_math_symbols(c_txt)
                cases_html.append(f'<div class="cases-cell">{c_html}</div>')
            cases_html.append('</div>')
        cases_html.append('</div></div>')
        text = text[:cases_match.start()] + "".join(cases_html) + text[cases_match.end():]

    return format_math_symbols(text)


def format_math_symbols(text: str) -> str:
    """
    基础数学符号与分式、上下标替换（支持一层嵌套花括号）
    """
    # 先剥离 \left 和 \right 括号修饰，彻底杜绝 \left 被 \le 误替换为 &le;ft 的缺陷
    text = re.sub(r'\\left\b\s*', '', text)
    text = re.sub(r'\\right\b\s*', '', text)

    # 分式 \frac{A}{B}
    frac_pat = r'\\frac\{((?:[^{}]|\{[^{}]*\})*)\}\{((?:[^{}]|\{[^{}]*\})*)\}'
    while re.search(frac_pat, text):
        text = re.sub(frac_pat, r'<span class="frac"><span class="num">\1</span><span class="denom">\2</span></span>', text)

    # 根号 \sqrt{A}
    sqrt_pat = r'\\sqrt\{((?:[^{}]|\{[^{}]*\})*)\}'
    text = re.sub(sqrt_pat, r'&radic;<span style="text-decoration: overline;">\1</span>', text)

    # 上划线 \overline{A}
    ovr_pat = r'\\overline\{((?:[^{}]|\{[^{}]*\})*)\}'
    text = re.sub(ovr_pat, r'<span class="overline">\1</span>', text)

    # 纯文本 \text{...}
    txt_pat = r'\\text\{((?:[^{}]|\{[^{}]*\})*)\}'
    text = re.sub(txt_pat, r'<span style="font-style: normal;">\1</span>', text)

    text = re.sub(r'\\text\{([^\}]+)\}', r'<span style="font-style: normal;">\1</span>', text)

    replacements = [
        # Literal braces must be replaced FIRST before other patterns consume them
        (r'\\\{', '{'),
        (r'\\\}', '}'),
        # Comparison operators
        (r'\\leq(?![a-zA-Z_])', '&le;'),
        (r'\\geq(?![a-zA-Z_])', '&ge;'),
        (r'\\le(?![a-zA-Z_])', '&le;'),
        (r'\\ge(?![a-zA-Z_])', '&ge;'),
        (r'\\neq(?![a-zA-Z_])', '&ne;'),
        (r'\\times(?![a-zA-Z_])', '&times;'),
        (r'\\approx(?![a-zA-Z_])', '&asymp;'),
        (r'\\sim(?![a-zA-Z_])', '~'),
        (r'\\in(?![a-zA-Z_])', '&isin;'),
        (r'\\subset(?![a-zA-Z_])', '&sub;'),
        (r'\\cap(?![a-zA-Z_])', '&cap;'),
        (r'\\cup(?![a-zA-Z_])', '&cup;'),
        (r'\\emptyset(?![a-zA-Z_])', '&empty;'),
        (r'\\rightarrow(?![a-zA-Z_])', '&rarr;'),
        (r'\\to(?![a-zA-Z_])', '&rarr;'),
        (r'\\prec(?![a-zA-Z_])', '&prec;'),
        (r'\\iff(?![a-zA-Z_])', '&hArr;'),
        (r'\\wedge(?![a-zA-Z_])', '&and;'),
        (r'\\pm(?![a-zA-Z_])', '&plusmn;'),
        (r'\\cdot(?![a-zA-Z_])', '&sdot;'),
        (r'\\prod(?![a-zA-Z_])', '&prod;'),
        (r'\\sum(?![a-zA-Z_])', '&sum;'),
        # Greek letters — use (?![a-zA-Z_]) so they match before underscored subscripts
        (r'\\Omega(?![a-zA-Z_])', '&Omega;'),
        (r'\\Gamma(?![a-zA-Z_])', '&Gamma;'),
        (r'\\Phi(?![a-zA-Z_])', '&Phi;'),
        (r'\\theta(?![a-zA-Z_])', '&theta;'),
        (r'\\pi(?![a-zA-Z_])', '&pi;'),
        (r'\\rho(?![a-zA-Z_])', '&rho;'),
        (r'\\eta(?![a-zA-Z_])', '&eta;'),
        (r'\\epsilon(?![a-zA-Z_])', '&epsilon;'),
        (r'\\quad(?![a-zA-Z_])', '&emsp;'),
        (r'\\qquad(?![a-zA-Z_])', '&emsp;&emsp;'),
        (r'\\arg\\max(?![a-zA-Z_])', 'arg max'),
        (r'\\max(?![a-zA-Z_])', 'max'),
        (r'\\min(?![a-zA-Z_])', 'min'),
        (r'\\Re(?![a-zA-Z_])', 'Re'),
        (r'\\sqrt(?![a-zA-Z_])', '&radic;'),
        # mathcal — must come before generic subscript processing
        (r'\\mathcal\{O\}', '<i>O</i>'),
        (r'\\mathcal\{G\}', '<i>G</i>'),
        (r'\\mathcal\{V\}', '<i>V</i>'),
        (r'\\mathcal\{E\}', '<i>E</i>'),
        (r'\\mathcal\{P\}', '<i>P</i>'),
        (r'\\mathcal\{C\}', '<i>C</i>'),
        (r'\\mathcal\{N\}', '<i>N</i>'),
        (r'\\mathcal\{B\}', '<i>B</i>'),
        (r'\\mathcal\{I\}', '<i>I</i>'),
        (r'\\mathcal\{M\}', '<i>M</i>'),
        (r'\\mathbf\{r\}', '<b>r</b>'),
        (r'\\mathbf\{t\}', '<b>t</b>'),
        (r'\\mathbf\{n\}', '<b>n</b>'),
        (r'\\mathbf\{F\}', '<b>F</b>'),
        (r'\\mathbb\{I\}', '<b>1</b>'),
        (r'\\mathbb\{P\}', '<i>P</i>'),
        (r'\\mathbb\{R\}', '<b>R</b>'),
        # Specific subscripted expressions (pre-expand before generic sub regex)
        (r'P_\{\\text\{drain\}\}', '<i>P</i><sub>drain</sub>'),
        (r'P_\{\\text\{rf\}\}', '<i>P</i><sub>rf</sub>'),
        (r'P_\{\\text\{dc\}\}', '<i>P</i><sub>dc</sub>'),
        (r'P_\{\\text\{out\}\}', '<i>P</i><sub>out</sub>'),
        (r'P_\{\\text\{in\}\}', '<i>P</i><sub>in</sub>'),
        (r'P_\{\\text\{prune\}\}', '<i>P</i><sub>prune</sub>'),
        (r'P_\{\\text\{immune\}\}', '<i>P</i><sub>immune</sub>'),
        (r'P_\{\\text\{rand\}\}', '<i>P</i><sub>rand</sub>'),
        (r'R_\{\\text\{max\}\}', '<i>R</i><sub>max</sub>'),
        (r'R_\{\\text\{dc\}\}', '<i>R</i><sub>dc</sub>'),
        (r'S_\{11\}', '<i>S</i><sub>11</sub>'),
        (r'S_\{21\}', '<i>S</i><sub>21</sub>'),
        (r'S_\{31\}', '<i>S</i><sub>31</sub>'),
        (r'Z_\{0\}', '<i>Z</i><sub>0</sub>'),
        (r'Z_\{\\text\{opt\}\}', '<i>Z</i><sub>opt</sub>'),
        (r'Z_\{\\text\{virtual\}\}', '<i>Z</i><sub>virtual</sub>'),
        (r'\\text\{VSWR\}', 'VSWR'),
        (r'\\text\{PAE\}', 'PAE'),
        (r'\\text\{dBm\}', 'dBm'),
        (r'\\text\{dB\}', 'dB'),
        (r'\\text\{GHz\}', 'GHz'),
        (r'\\text\{max\}', 'max'),
        (r'\\text\{min\}', 'min'),
    ]
    for pattern, repl in replacements:
        text = re.sub(pattern, repl, text)

    # 上下标格式化 — 支持一层嵌套花括号（如 _{\mathbb{P}(...)}）
    nested_sub_pat = r'_\{((?:[^{}]|\{[^{}]*\})*)\}'
    nested_sup_pat = r'\^\{((?:[^{}]|\{[^{}]*\})*)\}'
    text = re.sub(nested_sub_pat, r'<sub>\1</sub>', text)
    text = re.sub(nested_sup_pat, r'<sup>\1</sup>', text)
    text = re.sub(r'_([a-zA-Z0-9])', r'<sub>\1</sub>', text)
    text = re.sub(r'\^([a-zA-Z0-9\*])', r'<sup>\1</sup>', text)

    return text


def format_math_text(text: str) -> str:
    """
    行内公式替换 (优先采用 MathML 原生高保真渲染，若失败回退到格式化文本)
    """
    def inline_math_sub(match):
        inner = match.group(1).strip()
        inner_clean = inner.replace(r'\arg\max', r'\operatorname{arg\,max}')
        try:
            m_html = convert(inner_clean, display="inline")
            return f'<span class="inline-math">{m_html}</span>'
        except Exception:
            res = format_latex_fallback(inner)
            return f'<span class="inline-math"><i>{res}</i></span>'

    text = re.sub(r'\$([^\$]+)\$', inline_math_sub, text)
    return text


def parse_markdown_to_ieee_html(md_path: str, lang: str = 'zh') -> str:
    with open(md_path, 'r', encoding='utf-8') as f:
        content = f.read()

    lines = content.splitlines()

    title = ''
    author = ''
    affiliation = ''
    abstract = ''
    keywords = ''
    body_lines = []

    state = 'HEADER'
    abs_lines = []
    
    i = 0
    while i < len(lines):
        line = lines[i]
        stripped = line.strip()

        if state == 'HEADER':
            if stripped.startswith('# ') and not title:
                title = stripped[2:].strip()
            elif ('**作者**' in stripped or '**Author**' in stripped) and not author:
                author = re.sub(r'\*\*(作者|Author)\*\*[:：]\s*', '', stripped)
            elif ('**单位**' in stripped or '**Affiliation**' in stripped) and not affiliation:
                affiliation = re.sub(r'\*\*(单位|Affiliation)\*\*[:：]\s*', '', stripped)
            elif stripped.startswith('### 摘要') or stripped.startswith('### Abstract'):
                state = 'ABSTRACT'
            i += 1
            continue

        elif state == 'ABSTRACT':
            if stripped.startswith('**关键词**') or stripped.startswith('**Index Terms**'):
                keywords = re.sub(r'\*\*(关键词|Index Terms)\*\*[\—\-:\s]*', '', stripped)
                abstract = ' '.join(abs_lines).strip()
                state = 'BODY'
                i += 1
                continue
            elif stripped.startswith('---') or stripped.startswith('## '):
                abstract = ' '.join(abs_lines).strip()
                state = 'BODY'
                continue
            elif stripped:
                abs_lines.append(stripped)
            i += 1
            continue

        elif state == 'BODY':
            body_lines.append(line)
            i += 1

    two_column_html = []
    in_references = False
    first_p_of_intro = False  # 严格锁定：只有 Section I 的第一段才允许 Drop Cap

    wide_figures = [
        'Fig01_Growth_Scope_Lifecycle.png',
        'Fig01_Lifecycle_Dual_Domain.png',
        'Fig02_Skeleton_Growth_Decision_Flowchart.png',
        'Fig03_Lifecycle_Dual_Domain.png',
        'fig9_benchmark_table.png',
        'Fig10_Radar_Benchmark.png',
    ]

    idx = 0
    while idx < len(body_lines):
        raw_line = body_lines[idx]
        line = raw_line.strip()

        if not line:
            idx += 1
            continue

        if line == '<!-- page-break -->':
            two_column_html.append('<div style="break-before: page; column-span: all;"></div>')
            idx += 1
            continue

        if line == '<!-- column-break -->':
            two_column_html.append('<div style="break-before: column;"></div>')
            idx += 1
            continue

        if line == '---' or line == '***' or line.startswith('---'):
            idx += 1
            continue

        if line.startswith('## 参考文献') or line.startswith('## REFERENCES'):
            in_references = True
            two_column_html.append('<h2 class="ieee-h1">REFERENCES</h2>')
            idx += 1
            continue

        if in_references:
            m_ref = re.match(r'^(?:\[(\d+)\]|(\d+)\.)\s*(.*)$', line)
            if m_ref:
                ref_num = m_ref.group(1) or m_ref.group(2)
                ref_text = format_markdown_inline(format_math_text(m_ref.group(3)))
                two_column_html.append(f'<p class="ref-item">[{ref_num}] {ref_text}</p>')
            elif line.startswith('- '):
                ref_text = format_markdown_inline(format_math_text(line[2:].strip()))
                two_column_html.append(f'<p class="ref-item">{ref_text}</p>')
            idx += 1
            continue

        if line.startswith('## '):
            h1_text = line[3:].strip()
            if 'Section I:' in h1_text or '第一章' in h1_text:
                disp_h1 = 'I. INTRODUCTION' if lang == 'en' else re.sub(r'^第一章[\s:：]*', 'I. ', h1_text)
                first_p_of_intro = True  # 仅第一章开启首字下沉
            elif 'Section II:' in h1_text or '第二章' in h1_text:
                disp_h1 = 'II. FOUR-LAYER CO-DESIGN FRAMEWORK' if lang == 'en' else re.sub(r'^第二章[\s:：]*', 'II. ', h1_text)
                first_p_of_intro = False
            elif 'Section III:' in h1_text or '第三章' in h1_text:
                disp_h1 = 'III. APPLICATION TO 5G NR n77 PA DESIGN' if lang == 'en' else re.sub(r'^第三章[\s:：]*', 'III. ', h1_text)
                first_p_of_intro = False
            elif 'Section IV:' in h1_text or '第四章' in h1_text:
                disp_h1 = 'IV. PHYSICAL AND FULL-WAVE VERIFICATION' if lang == 'en' else re.sub(r'^第四章[\s:：]*', 'IV. ', h1_text)
                first_p_of_intro = False
            elif 'Section V:' in h1_text or '第五章' in h1_text:
                disp_h1 = 'V. CONCLUSION' if lang == 'en' else re.sub(r'^第五章[\s:：]*', 'V. ', h1_text)
                first_p_of_intro = False
            else:
                disp_h1 = h1_text.upper()
                first_p_of_intro = False

            two_column_html.append(f'<h2 class="ieee-h1">{disp_h1}</h2>')
            idx += 1
            continue

        if line.startswith('### '):
            h2_text = line[4:].strip()
            # 自动映射 一、-> A. , 二、-> B. , 三、-> C. , 四、-> D. , 五、-> E. , 六、-> F.
            num_map = {'一': 'A. ', '二': 'B. ', '三': 'C. ', '四': 'D. ', '五': 'E. ', '六': 'F. '}
            prefix = ''
            for ch, pfx in num_map.items():
                if h2_text.startswith(ch + '、') or h2_text.startswith(ch + '.'):
                    prefix = pfx
                    break
            if not prefix:
                m_alpha = re.match(r'^([A-F]\.)\s*', h2_text)
                if m_alpha:
                    prefix = m_alpha.group(1) + ' '

            clean_h2 = re.sub(r'^[一二三四五六]、\s*', '', h2_text)
            clean_h2 = re.sub(r'^[A-F]\.\s*', '', clean_h2)
            clean_h2 = format_markdown_inline(clean_h2)
            clean_h2 = format_math_text(clean_h2)
            two_column_html.append(f'<h3 class="ieee-h2">{prefix}{clean_h2}</h3>')
            idx += 1
            continue

        if line.startswith('#### '):
            h3_text = line[5:].strip()
            clean_h3 = re.sub(r'^(\d+)\.\s*', r'\1) ', h3_text)
            clean_h3 = format_markdown_inline(clean_h3)
            clean_h3 = format_math_text(clean_h3)
            two_column_html.append(f'<h4 class="ieee-h3">{clean_h3}</h4>')
            idx += 1
            continue

        # 块级公式处理：采用 MathML 结构化原生渲染，编号靠右
        if line.startswith('$$'):
            if line.endswith('$$') and len(line) > 4:
                raw_eq = line[2:-2].strip()
            else:
                eq_lines = [line[2:]]
                idx += 1
                while idx < len(body_lines):
                    sub = body_lines[idx].strip()
                    if sub.endswith('$$'):
                        eq_lines.append(sub[:-2])
                        break
                    else:
                        eq_lines.append(sub)
                    idx += 1
                raw_eq = ' '.join(eq_lines).strip()
            tag_match = re.search(r'\\tag\{([^\}]+)\}', raw_eq)
            if tag_match:
                tag_str = f'({tag_match.group(1)})'
                raw_eq = raw_eq[:tag_match.start()] + raw_eq[tag_match.end():]
            else:
                q_match = re.search(r'\\qquad\s*\((\d+)\)', raw_eq)
                if q_match:
                    tag_str = f'({q_match.group(1)})'
                    raw_eq = raw_eq[:q_match.start()] + raw_eq[q_match.end():]
                else:
                    tag_str = ''
            
            raw_clean = raw_eq.strip().replace(r'\arg\max', r'\operatorname{arg\,max}')
            try:
                clean_eq = convert(raw_clean, display="block")
            except Exception:
                clean_eq = format_latex_fallback(raw_clean)
                
            two_column_html.append(f'''
<div class="eq-block">
    <div class="eq-content">{clean_eq}</div>
    <div class="eq-num">{tag_str}</div>
</div>''')
            idx += 1
            continue

        img_match = re.match(r'^!\[(.*?)\]\((.*?)\)', line)
        if img_match:
            img_cap = img_match.group(1)
            img_src = img_match.group(2)
            img_filename = os.path.basename(img_src)
            detailed_caption = ''
            if idx + 1 < len(body_lines) and body_lines[idx+1].strip().startswith('*'):
                detailed_caption = body_lines[idx+1].strip().strip('*')
                idx += 1

            caption_final = detailed_caption if detailed_caption else img_cap
            caption_final = re.sub(r'^(图\s*\d+[a-z]?[\.：:]|Fig\.\s*\d+[a-z]?[\.：:])', r'<b>\1</b>', caption_final)
            caption_final = format_markdown_inline(caption_final)
            caption_final = format_math_text(caption_final)

            is_wide = any(w in img_filename for w in wide_figures)
            cls_name = 'fig-wide' if is_wide else 'fig-single'

            rel_img_path = f"figures/{img_filename}"

            two_column_html.append(f'''
<div class="{cls_name}">
    <img src="{rel_img_path}" alt="{img_cap}" />
    <div class="fig-caption">{caption_final}</div>
</div>''')
            idx += 1
            continue

        if line.startswith('|') and line.endswith('|'):
            table_lines = [line]
            idx += 1
            while idx < len(body_lines) and body_lines[idx].strip().startswith('|'):
                table_lines.append(body_lines[idx].strip())
                idx += 1

            if len(table_lines) >= 2:
                headers = [h.strip() for h in table_lines[0].strip('|').split('|')]
                rows = []
                for t_l in table_lines[2:]:
                    cells = [c.strip() for c in t_l.strip('|').split('|')]
                    rows.append(cells)

                tbl_cls = 'table-wide' if len(headers) > 5 else 'table-container'
                tbl_html = [f'<div class="{tbl_cls}"><table class="ieee-table"><thead><tr>']
                for h in headers:
                    th_txt = format_markdown_inline(format_math_text(h))
                    tbl_html.append(f'<th>{th_txt}</th>')
                tbl_html.append('</tr></thead><tbody>')
                for r in rows:
                    tbl_html.append('<tr>')
                    for cell in r:
                        td_txt = format_markdown_inline(format_math_text(cell))
                        tbl_html.append(f'<td>{td_txt}</td>')
                    tbl_html.append('</tr>')
                tbl_html.append('</tbody></table></div>')
                two_column_html.append('\n'.join(tbl_html))
            continue

        # 列表解析：清除列表中的 **
        if re.match(r'^\d+\.\s+', line):
            m_num = re.match(r'^(\d+\.)\s+(.*)$', line)
            num_prefix = m_num.group(1)
            content_part = format_markdown_inline(format_math_text(m_num.group(2)))
            two_column_html.append(f'<p style="text-indent: 0; padding-left: 1.2em; margin-bottom: 3pt;"><b>{num_prefix}</b> {content_part}</p>')
            idx += 1
            continue
        elif line.startswith('- ') or line.startswith('• '):
            content_part = line[2:].strip()
            content_clean = format_markdown_inline(format_math_text(content_part))
            two_column_html.append(f'<p style="text-indent: 0; padding-left: 1.2em; margin-bottom: 3pt;">&bull; {content_clean}</p>')
            idx += 1
            continue

        # 普通段落：全面清除 ** 加粗并渲染
        fmt_p = format_markdown_inline(format_math_text(line))
        if first_p_of_intro:
            first_char = fmt_p[0]
            rest = fmt_p[1:]
            two_column_html.append(f'<p class="first-para"><span class="drop-cap">{first_char}</span>{rest}</p>')
            first_p_of_intro = False  # 仅第一章首段下沉，之后永久关闭
        else:
            two_column_html.append(f'<p>{fmt_p}</p>')

        idx += 1

    body_content = '\n'.join(two_column_html)

    abs_title_text = 'Abstract' if lang == 'en' else '摘要'
    kw_title_text = 'Index Terms' if lang == 'en' else '关键词'

    clean_abstract = format_markdown_inline(format_math_text(abstract))
    clean_keywords = format_markdown_inline(format_math_text(keywords))

    full_html = f"""<!DOCTYPE html>
<html lang="{lang}">
<head>
<meta charset="UTF-8">
<title>{title}</title>
<style>
{IEEE_CSS}
</style>
</head>
<body>

<div class="paper-header">
    <div class="running-banner">IEEE TRANSACTIONS ON MICROWAVE THEORY AND TECHNIQUES, VOL. XX, NO. XX, 2026</div>
    <div class="paper-title">{title}</div>
    <div class="author-line">{author}</div>
    <div class="author-affiliation">{affiliation}</div>
</div>

<div class="abstract-container">
    <div class="abstract-body">
        <span class="abstract-title">{abs_title_text}—</span>{clean_abstract}
    </div>
    <div class="index-terms">
        <span class="index-terms-title">{kw_title_text}—</span>{clean_keywords}
    </div>
</div>

<div class="header-divider"></div>

<div class="two-column-body">
{body_content}
</div>

</body>
</html>
"""
    return full_html


def html_to_pdf(html_path: str, pdf_path: str):
    if not os.path.exists(EDGE_EXE):
        raise FileNotFoundError(f"未找到 Microsoft Edge 执行文件: {EDGE_EXE}")

    target_pdf = pdf_path
    if os.path.exists(pdf_path):
        try:
            os.remove(pdf_path)
        except (PermissionError, IOError) as e:
            print(f"[错误] 目标 PDF 文件被本地阅读器占用锁定: {pdf_path}")
            print(f"请您先关闭正在打开该 PDF 的阅读器窗口后，再重新执行编译！")
            raise PermissionError(f"目标 PDF 文件被阅读器占用锁定: {pdf_path}。已暂停修改，请关闭阅读器。") from e

    cmd = [
        EDGE_EXE,
        "--headless",
        "--disable-gpu",
        "--run-all-compositor-stages-before-draw",
        "--no-pdf-header-footer",
        f"--print-to-pdf={target_pdf}",
        html_path
    ]

    try:
        proc = subprocess.run(cmd, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, timeout=45)
        if proc.returncode == 0 and os.path.exists(target_pdf):
            size_kb = os.path.getsize(target_pdf) / 1024.0
            print(f"[成功] 顶刊双栏 PDF 已生成: {target_pdf} ({size_kb:.1f} KB)")
            return target_pdf
        else:
            print(f"[警告] Edge 进程退出码: {proc.returncode}")
            return None
    except Exception as e:
        print(f"[错误] 转换为 PDF 失败: {e}")
        return None


def main():
    print("=" * 80)
    print("  [IEEE T-MTT 官方双栏标准] 中文顶刊论文 PDF 自动化排版与编译系统")
    print("  项目负责人: 柳锐凯 (杭州电子科技大学电子信息学院)")
    print("=" * 80)

    zh_md = os.path.join(ZH_DIR, "paper_mwtl_zh.md")
    if not os.path.exists(zh_md):
        zh_md = os.path.join(ZH_DIR, "paper_zh.md")
    if not os.path.exists(zh_md):
        zh_md = os.path.join(ZH_DIR, "论文初稿_中文版_IEEE_TMTT.md")
    html_zh = os.path.join(ZH_DIR, "IEEE_TMTT_Manuscript_TwoColumn_ZH.html")
    pdf_zh = os.path.join(PDF_DIR, "IEEE_TMTT_Paper_Chinese_TwoColumn.pdf")

    # 生成中文版 HTML 并编译为标准 PDF
    print("\n>>> 正在解析中文 Markdown 并生成 IEEE 双栏 HTML (已彻底修复公式排版、消除**星号、严格控制首字下沉)...")
    html_content_zh = parse_markdown_to_ieee_html(zh_md, lang="zh")
    with open(html_zh, "w", encoding="utf-8") as f:
        f.write(html_content_zh)
    print(f"[成功] 中文版 HTML 就绪: {html_zh}")

    print("\n>>> 正在无头编译中文版 IEEE 双栏 PDF (包含 5 张方法论概念图族与 6 行顶刊对标大表)...")
    res_zh = html_to_pdf(html_zh, pdf_zh)

    print("\n" + "=" * 80)
    print("  [完成] IEEE T-MTT 官方双栏中文论文 PDF 编译完毕！")
    print(f"  交付路径: {pdf_zh}")
    print("=" * 80)


if __name__ == "__main__":
    main()

