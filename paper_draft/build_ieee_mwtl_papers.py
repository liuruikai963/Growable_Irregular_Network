# -*- coding: utf-8 -*-
"""
IEEE Microwave and Wireless Technology Letters (MWTL)
Official Publication-Grade 4-Page Two-Column Manuscript & PDF Compiler
Author: 柳锐凯 (Ruikai Liu)
Affiliation: 杭州电子科技大学电子信息学院 (School of Electronics and Information, Hangzhou Dianzi University)
"""

import os
import sys
import re
import subprocess
import shutil
from pathlib import Path
import tempfile
import time
from latex2mathml.converter import convert

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
FIG_DIR = os.path.join(BASE_DIR, "figures")
ZH_DIR = os.path.join(BASE_DIR, "zh")
PDF_DIR = os.path.join(BASE_DIR, "pdf")

os.makedirs(PDF_DIR, exist_ok=True)
os.makedirs(ZH_DIR, exist_ok=True)

EDGE_EXE = r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe"
if not os.path.exists(EDGE_EXE):
    EDGE_EXE = r"C:\Program Files\Microsoft\Edge\Application\msedge.exe"

# ==============================================================================
# CSS 样式: 严格复刻 IEEE MWTL 官方 4 页双栏排版标准 (极致紧凑高信息密度)
# ==============================================================================
IEEE_MWTL_CSS = """
@page {
    size: A4 portrait;
    margin: 13mm 12mm 13mm 12mm;
    @top-center {
        content: "IEEE MICROWAVE AND WIRELESS TECHNOLOGY LETTERS (MANUSCRIPT SUBMISSION)";
        font-family: 'Times New Roman', Times, serif;
        font-size: 7.5pt;
        color: #475569;
    }
    @bottom-center {
        content: "Page " counter(page) " of " counter(pages);
        font-family: 'Times New Roman', Times, serif;
        font-size: 8.0pt;
        color: #475569;
    }
}

* {
    box-sizing: border-box;
}

body {
    font-family: 'Times New Roman', 'SimSun', 'Songti SC', serif;
    font-size: 8.45pt;
    line-height: 1.19;
    color: #000000;
    margin: 0;
    padding: 0;
    background: #ffffff;
}

.title-area {
    text-align: center;
    margin-bottom: 8pt;
    padding-bottom: 2pt;
}

h1.paper-title {
    font-family: 'SimHei', 'Microsoft YaHei', 'PingFang SC', sans-serif;
    font-size: 26pt;
    font-weight: 900;
    line-height: 1.28;
    margin: 4pt 0 10pt 0;
    color: #000000;
    letter-spacing: 0.5px;
}

.author-line {
    font-size: 9.6pt;
    margin: 2.5pt 0 2pt 0;
    font-weight: bold;
}

.affiliation-line {
    font-size: 8.4pt;
    font-style: italic;
    color: #334155;
    margin: 0 0 6pt 0;
}

.abstract-box {
    margin: 0 0 8pt 0;
    padding: 0;
    background: none;
    border: none;
    font-size: 8.8pt;
    font-weight: bold;
    line-height: 1.30;
    text-align: justify;
}

.abstract-text {
    margin: 0 0 4pt 0;
    text-indent: 2em;
    font-family: 'Times New Roman', 'SimSun', serif;
    font-weight: bold;
}

.abstract-title {
    font-weight: bold;
    font-family: 'Times New Roman', 'SimHei', serif;
}

.keywords-line {
    font-size: 8.5pt;
    margin: 4pt 0 8pt 0;
    text-indent: 2em;
    text-align: justify;
    font-weight: bold;
}

.title-separator {
    display: none;
}

.two-column-body {
    column-count: 2;
    column-fill: auto;
    column-gap: 4.8mm;
    text-align: justify;
    width: 100%;
}

p {
    margin: 0 0 3.8pt 0;
    text-indent: 2em;
    line-height: 1.19;
    orphans: 2;
    widows: 2;
}

p.first-para {
    text-indent: 0;
    margin: 0 0 4.5pt 0;
    line-height: 1.22;
}

.drop-cap {
    float: left;
    font-size: 28pt;
    line-height: 24pt;
    padding-top: 1pt;
    padding-right: 3pt;
    padding-bottom: 0;
    font-family: 'Times New Roman', serif;
    font-weight: bold;
    color: #000000;
}

h2.ieee-h1 {
    font-size: 8.5pt;
    font-weight: bold;
    text-align: center;
    text-transform: uppercase;
    margin-top: 5.5pt;
    margin-bottom: 2.2pt;
    letter-spacing: 0.25px;
    break-after: avoid;
    font-family: 'Times New Roman', 'SimHei', serif;
}

h3.ieee-h2 {
    font-size: 8.7pt;
    font-weight: bold;
    font-style: italic;
    text-align: left;
    margin-top: 4.0pt;
    margin-bottom: 1.8pt;
    text-indent: 0;
    break-after: avoid;
    font-family: 'Times New Roman', 'SimHei', serif;
}

h4.ieee-h3 {
    font-size: 8.4pt;
    font-style: italic;
    font-weight: bold;
    text-align: left;
    margin-top: 3.0pt;
    margin-bottom: 1.5pt;
    text-indent: 0;
    break-after: avoid;
}

.fig-single {
    width: 100%;
    float: right;
    margin: 3.5pt 0 2.0pt 0;
    text-align: center;
    break-inside: avoid;
}

.fig-single img {
    width: 94%;
    height: auto;
    max-height: none;
    object-fit: contain;
    border: none;
    display: block;
    margin: 0 auto 2.0pt auto;
    background: #ffffff;
}

.fig-single img[src*="Fig01_Growth_Scope_Lifecycle"],
.fig-single img[src*="Fig03_Growth_Operators"] {
    width: 100%;
    max-height: none;
}

.fig-single img[src*="Fig02_Target_Regions_Smith"] {
    width: 80%;
}

.fig-single img[src*="Fig_V41_Framework_Pipeline"] {
    width: 96%;
}

.fig-single img[src*="Fig_V41_IO_Smith_Combined"] {
    width: 78%;
}

.fig-single img[src*="Fig_V41_Guided_Candidates"] {
    width: 72%;
}

.fig-single img[src*="Fig_V41_Target_MD"],
.fig-single img[src*="Fig_V41_HB"] {
    width: 84%;
}

.fig-single img[src*="Fig_V41_Graph_Layout"] {
    width: 100%;
}

.fig-single img[src*="Fig_V41_Probe_Candidates"] {
    width: 98%;
}

.fig-single img[src*="Fig_V41_CMA_PowerSweep"] {
    width: 86%;
}


.fig-wide {
    width: 100%;
    margin: 3.5pt 0 2.0pt 0;
    text-align: center;
    break-inside: avoid;
}

.fig-wide img {
    width: 100%;
    max-height: 85mm;
    object-fit: contain;
    border: 0.5pt solid #cbd5e1;
    display: block;
    margin: 0 auto 2.0pt auto;
    background: #ffffff;
}

.fig-caption {
    font-size: 7.8pt;
    line-height: 1.22;
    color: #1e293b;
    margin-top: 2.0pt;
    margin-bottom: 4.0pt;
    text-align: justify;
    font-family: 'Times New Roman', 'SimSun', serif;
}

.table-box {
    margin: 4pt 0 3pt 0;
    break-inside: avoid;
    width: 100%;
}

.table-wide {
    column-span: all;
    margin: 5pt 0 3.5pt 0;
}

.table-caption {
    font-size: 7.8pt;
    font-weight: bold;
    text-align: center;
    margin-bottom: 2pt;
    font-family: 'Times New Roman', 'SimSun', serif;
    text-transform: uppercase;
}

table.ieee-table {
    width: 100%;
    border-collapse: collapse;
    font-size: 7.2pt;
    line-height: 1.15;
    margin: 0 auto;
    border-top: 1.2pt solid #000000;
    border-bottom: 1.2pt solid #000000;
}

table.ieee-table th {
    border-bottom: 0.75pt solid #000000;
    padding: 2.2pt 2.5pt;
    font-weight: bold;
    text-align: center;
    background-color: #f8fafc;
}

table.ieee-table td {
    padding: 2.0pt 2.5pt;
    text-align: center;
    border: none;
}

table.ieee-table tr:hover {
    background-color: #f1f5f9;
}

.ref-list {
    font-size: 7.2pt;
    line-height: 1.18;
    margin-top: 3pt;
    padding-left: 0;
    list-style-type: none;
}

.ref-list li {
    margin-bottom: 2.2pt;
    text-indent: -1.3em;
    padding-left: 1.3em;
    text-align: left;
    overflow-wrap: anywhere;
    break-inside: avoid;
}

.table-note {
    font-size: 6.9pt;
    line-height: 1.18;
    color: #334155;
    margin-top: 2.0pt;
    text-align: justify;
    font-family: 'Times New Roman', 'SimSun', serif;
}

.math-display {
    text-align: center;
    margin: 2.5pt 0;
    font-size: 8.4pt;
    break-inside: avoid;
    overflow-x: auto;
}

.math-row {
    display: flex;
    align-items: center;
    justify-content: space-between;
    width: 100%;
    margin: 2.5pt 0;
    break-inside: avoid;
}

.math-eq {
    flex: 1 1 auto;
    text-align: center;
    font-size: 8.4pt;
    overflow: visible;
}

.math-tag {
    flex: 0 0 auto;
    font-size: 8.4pt;
    padding-left: 6pt;
    font-family: 'Times New Roman', serif;
}

.inline-math {
    font-size: 8.6pt;
    font-family: 'Times New Roman', serif;
}
"""


def format_latex_fallback(latex_str: str) -> str:
    s = latex_str.strip()
    s = re.sub(r'\\mathbf\{([^}]+)\}', r'<b>\1</b>', s)
    s = re.sub(r'\\boldsymbol\{([^}]+)\}', r'<b>\1</b>', s)
    s = re.sub(r'\\mathcal\{([^}]+)\}', r'<i>\1</i>', s)
    s = re.sub(r'\\mathbb\{([^}]+)\}', r'<b>\1</b>', s)
    s = re.sub(r'\\mathrm\{([^}]+)\}', r'\1', s)
    s = re.sub(r'\\text\{([^}]+)\}', r'\1', s)
    s = re.sub(r'_\{([^}]+)\}', r'<sub>\1</sub>', s)
    s = re.sub(r'\^\{([^}]+)\}', r'<sup>\1</sup>', s)
    s = re.sub(r'_([a-zA-Z0-9])', r'<sub>\1</sub>', s)
    s = re.sub(r'\^([a-zA-Z0-9])', r'<sup>\1</sup>', s)
    greek = {
        r'\alpha': '&alpha;', r'\beta': '&beta;', r'\gamma': '&gamma;', r'\Gamma': '&Gamma;',
        r'\delta': '&delta;', r'\Delta': '&Delta;', r'\epsilon': '&epsilon;', r'\varepsilon': '&epsilon;',
        r'\theta': '&theta;', r'\lambda': '&lambda;', r'\mu': '&mu;', r'\pi': '&pi;',
        r'\sigma': '&sigma;', r'\tau': '&tau;', r'\omega': '&omega;', r'\Omega': '&Omega;',
        r'\Phi': '&Phi;', r'\phi': '&phi;', r'\in': '&isin;', r'\approx': '&asymp;',
        r'\le': '&le;', r'\ge': '&ge;', r'\le': '&le;', r'\times': '&times;',
        r'\cdot': '&middot;', r'\to': '&rarr;', r'\pm': '&plusmn;', r'\int': '&int;',
    }
    for k, v in greek.items():
        s = s.replace(k, v)
    return s


def replace_math_expressions(text: str) -> str:
    def display_math_sub(match):
        latex_code = match.group(1).strip()
        tag_num = None
        m_tag = re.search(r'\\tag\{([^}]+)\}\s*$', latex_code)
        if m_tag:
            tag_num = m_tag.group(1).strip()
            latex_code = latex_code[:m_tag.start()].strip()
        try:
            m_html = convert(latex_code, display="block")
        except Exception:
            m_html = f'<i>{format_latex_fallback(latex_code)}</i>'
        if tag_num is not None:
            return f'<div class="math-row"><div class="math-eq">{m_html}</div><div class="math-tag">({tag_num})</div></div>'
        return f'<div class="math-display">{m_html}</div>'

    text = re.sub(r'\$\$(.*?)\$\$', display_math_sub, text, flags=re.DOTALL)

    def inline_math_sub(match):
        inner = match.group(1).strip()
        try:
            m_html = convert(inner, display="inline")
            return f'<span class="inline-math">{m_html}</span>'
        except Exception:
            res = format_latex_fallback(inner)
            return f'<span class="inline-math"><i>{res}</i></span>'

    text = re.sub(r'\$([^\$]+)\$', inline_math_sub, text)
    return text


def parse_markdown_to_ieee_html(md_path: str, lang: str = 'zh') -> str:
    with open(md_path, 'r', encoding='utf-8') as f:
        content = f.read()

    # Keep display formulas together for the existing line-based Markdown reader.
    content = re.sub(r'\$\$(.*?)\$\$', lambda m: '$$' + ' '.join(m.group(1).splitlines()) + '$$', content, flags=re.DOTALL)
    # Use the existing detailed caption once, inside its original figure block.
    content = re.sub(r'!\[[^\]]*\]\(([^)]+)\)[ \t]*\n+\*([^*\n]+)\*', lambda m: '![' + m.group(2) + '](' + m.group(1) + ')', content)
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

    # 处理正文 HTML
    body_html = []
    in_table = False
    table_rows = []
    table_caption = ""
    is_wide_table = False

    is_first_para = False
    force_col_break = False

    idx_b = 0
    while idx_b < len(body_lines):
        line = body_lines[idx_b]
        s = line.strip()

        if not s:
            if in_table:
                # Look ahead for table note after optional blank lines
                look = idx_b + 1
                while look < len(body_lines) and not body_lines[look].strip():
                    look += 1
                note_txt = ""
                if look < len(body_lines) and (body_lines[look].strip().startswith('注：') or body_lines[look].strip().startswith('Note:')):
                    note_txt = body_lines[look].strip()
                    idx_b = look
                table_html = render_table(table_rows, table_caption, is_wide_table, note_txt)
                body_html.append(table_html)
                in_table = False
                table_rows = []
                table_caption = ""
            idx_b += 1
            continue

        # 检测表格标题
        if re.match(r'^\*\*表\s*[IVX0-9]', s) or s.startswith('**TABLE '):
            table_caption = re.sub(r'^\*\*(表\s*[I|V|X|0-9]+[.:\s]|TABLE\s*[I|V|X|0-9]+[.:\s])\*\*\s*', r'\1 ', s)
            table_caption = table_caption.replace('**', '')
            is_wide_table = ('横向' in s or '对标' in s or 'COMPILATION' in s.upper() or 'TABLE I' in s.upper() or '表I' in s)
            idx_b += 1
            continue

        # 检测 Markdown 表格行
        if s.startswith('|') and s.endswith('|'):
            if not in_table:
                in_table = True
                table_rows = []
            table_rows.append(s)
            idx_b += 1
            continue
        else:
            if in_table:
                note_txt = ""
                if s.startswith('注：') or s.startswith('Note:'):
                    note_txt = s
                    idx_b += 1
                    table_html = render_table(table_rows, table_caption, is_wide_table, note_txt)
                    body_html.append(table_html)
                    in_table = False
                    table_rows = []
                    table_caption = ""
                    continue
                table_html = render_table(table_rows, table_caption, is_wide_table)
                body_html.append(table_html)
                in_table = False
                table_rows = []
                table_caption = ""

        idx_b += 1

        # 原生 HTML 块直接透传
        if s.startswith('<div') or s.startswith('</div') or s.startswith('<p') or s.startswith('</p') or s.startswith('<!--'):
            if s == '<!-- page-break -->':
                body_html.append('<div style="break-before: page; column-span: all;"></div>')
                continue
            elif s == '<!-- column-break -->':
                force_col_break = True
                continue
            body_html.append(s)
            continue

        # 忽略水平线
        if s.startswith('---'):
            continue

        # 标题处理
        if s.startswith('## '):
            if force_col_break:
                body_html.append('<div style="break-before: column;"></div>')
                force_col_break = False
            raw_h1 = s[3:].strip()
            h1_text = re.sub(r'(\([A-Za-z0-9\s\-]+\))\s*$', r'<span style="white-space: nowrap;">\1</span>', raw_h1)
            extra_style = ' style="font-size: 7.45pt; letter-spacing: -0.15px; white-space: nowrap;"' if len(raw_h1) > 32 else ''
            body_html.append(f'<h2 class="ieee-h1"{extra_style}>{h1_text}</h2>')
            # 严格遵循 IEEE MWTL / Transactions 规范：仅第一章引言首段启用首字下沉，其余章节严禁首字下沉
            if '第一章' in h1_text or 'Section I:' in h1_text or 'INTRODUCTION' in h1_text.upper():
                is_first_para = True
            else:
                is_first_para = False
            continue
        elif s.startswith('### '):
            if force_col_break:
                body_html.append('<div style="break-before: column;"></div>')
                force_col_break = False
            h2_text = s[4:].strip()
            body_html.append(f'<h3 class="ieee-h2">{h2_text}</h3>')
            continue
        elif s.startswith('#### '):
            if force_col_break:
                body_html.append('<div style="break-before: column;"></div>')
                force_col_break = False
            h3_text = s[5:].strip()
            body_html.append(f'<h4 class="ieee-h3">{h3_text}</h4>')
            continue

        # 插图检测
        img_match = re.match(r'!\[(.*?)\]\((.*?)\)', s)
        if img_match:
            cap = img_match.group(1)
            src = img_match.group(2)
            # 转换为相对 HTML 路径
            if not src.startswith('http') and not os.path.isabs(src):
                src = os.path.relpath(os.path.join(os.path.dirname(md_path), src), ZH_DIR).replace('\\', '/')
            # 版本二十五：全部插图严格锁定为单栏排版 (fig-single，宽度 3.5 英寸 / 88.9 mm)，绝不横跨两栏
            fig_cls = "fig-single"
            col_break_style = ' style="break-before: column;"' if force_col_break else ''
            force_col_break = False
            cap_html = replace_math_expressions(cap)
            cap_alt = cap.replace('"', '&quot;')
            body_html.append(f'<div class="{fig_cls}"{col_break_style}><img src="{src}" alt="{cap_alt}"><div class="fig-caption">{cap_html}</div></div>')
            continue

        # 图题单独成行检测 (如果上面已经附带 caption，则跳过纯图题行防止重复)
        if s.startswith('*图 ') or s.startswith('*Fig. ') or s.startswith('*Figure '):
            continue

        # 参考文献列表项检测
        ref_match = re.match(r'^\[(\d+)\]\s+(.*)', s)
        if ref_match:
            if force_col_break:
                body_html.append('<div style="break-before: column;"></div>')
                force_col_break = False
            ref_idx = ref_match.group(1)
            ref_content = ref_match.group(2)
            body_html.append(f'<div class="ref-list"><li>[{ref_idx}] {replace_math_expressions(ref_content)}</li></div>')
            continue

        if s.startswith('$$') and s.endswith('$$'):
            body_html.append(replace_math_expressions(s).replace('class="math-display"', 'class="math-display" style="overflow: visible;"'))
            continue

        # 段落处理
        if force_col_break:
            body_html.append('<div style="break-before: column;"></div>')
            force_col_break = False

        p_text = replace_math_expressions(s)
        p_text = re.sub(r'\*\*(.*?)\*\*', r'<b>\1</b>', p_text)
        p_text = re.sub(r'\*(.*?)\*', r'<i>\1</i>', p_text)

        # 过滤无效符号或纯标点
        clean_check = re.sub(r'<[^>]+>', '', p_text).strip()
        if not clean_check:
            continue

        if is_first_para and len(clean_check) > 0 and clean_check[0] not in ('-', '*', '#', '|', '['):
            first_char = clean_check[0]
            # 找到对应字符在 p_text 中的位置
            idx = p_text.find(first_char)
            if idx != -1:
                prefix = p_text[:idx]
                rest_text = p_text[idx+1:]
                body_html.append(f'<p class="first-para">{prefix}<span class="drop-cap">{first_char}</span>{rest_text}</p>')
                is_first_para = False
            else:
                body_html.append(f'<p>{p_text}</p>')
        else:
            body_html.append(f'<p>{p_text}</p>')

    if in_table:
        body_html.append(render_table(table_rows, table_caption, is_wide_table))

    # 构建左栏顶部的摘要与索引词块 (严格单栏流式排版，位于左栏顶端，复刻参考样张标准)
    if abstract:
        abstract_block = f"""<div class="abstract-box">
    <p class="abstract-text"><span class="abstract-title">摘要——</span>{replace_math_expressions(abstract)}</p>
    <div class="keywords-line"><span class="keywords-title">索引词——</span>{keywords}</div>
</div>"""
        body_html.insert(0, abstract_block)

    full_body = "\n".join(body_html)

    # 组装完整 HTML
    html = f"""<!DOCTYPE html>
<html lang="zh-CN">
<head>
<meta charset="UTF-8">
<title>{re.sub(r'<[^>]+>', '', title)}</title>
<style>
{IEEE_MWTL_CSS}
</style>
</head>
<body>

<div class="title-area">
    <h1 class="paper-title">{title}</h1>
    <div class="author-line">{author}</div>
    <div class="affiliation-line">{affiliation}</div>
</div>

<div class="two-column-body">
{full_body}
</div>

</body>
</html>
"""
    return html


def render_table(rows: list, caption: str, is_wide: bool = False, note: str = "") -> str:
    if not rows:
        return ""
    box_cls = "table-box table-wide" if is_wide else "table-box"
    res = [f'<div class="{box_cls}">']
    if caption:
        res.append(f'<div class="table-caption">{caption}</div>')
    res.append('<table class="ieee-table">')

    header_done = False
    for r in rows:
        cells = [c.strip() for c in r.split('|')[1:-1]]
        if not cells or all(c.startswith('---') or c.startswith(':---') or c.startswith('---:') for c in cells):
            header_done = True
            continue

        res.append('<tr>')
        for c in cells:
            tag = 'th' if not header_done else 'td'
            c_clean = replace_math_expressions(c)
            c_clean = re.sub(r'\*\*(.*?)\*\*', r'<b>\1</b>', c_clean)
            res.append(f'<{tag}>{c_clean}</{tag}>')
        res.append('</tr>')

    res.append('</table>')
    if note:
        res.append(f'<div class="table-note">{replace_math_expressions(note)}</div>')
    res.append('</div>')
    return "\n".join(res)


def html_to_pdf(html_path: str, target_pdf: str) -> str:
    if not os.path.exists(EDGE_EXE):
        print(f"[错误] 未找到 Edge 浏览器: {EDGE_EXE}")
        return None

    final_pdf = target_pdf
    target_pdf = final_pdf + '.pending.pdf'
    if os.path.exists(target_pdf):
        os.remove(target_pdf)
    cmd = [
        EDGE_EXE,
        "--headless",
        "--disable-gpu",
        f"--user-data-dir={tempfile.mkdtemp(prefix='mwtl_edge_')}",
        "--no-pdf-header-footer",
        f"--print-to-pdf={target_pdf}",
        Path(html_path).resolve().as_uri()
    ]

    try:
        proc = subprocess.run(cmd, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, timeout=45)
        deadline = time.monotonic() + 30
        while proc.returncode == 0 and not os.path.exists(target_pdf) and time.monotonic() < deadline:
            time.sleep(0.2)
        if proc.returncode == 0 and os.path.exists(target_pdf):
            os.replace(target_pdf, final_pdf)
            target_pdf = final_pdf
            size_kb = os.path.getsize(target_pdf) / 1024.0
            print(f"[成功] MWTL 双栏 PDF 已生成: {target_pdf} ({size_kb:.1f} KB)")
            return target_pdf
        else:
            print(f"[警告] Edge 进程退出码: {proc.returncode}")
            return None
    except Exception as e:
        print(f"[错误] 转换为 PDF 失败: {e}")
        return None


def main():
    """支持可选参数：
       python build_ieee_mwtl_papers.py                          # 默认：编译 zh/paper_mwtl_zh.md
       python build_ieee_mwtl_papers.py --md <输入.md> --pdf <输出.pdf>
    """
    import argparse
    ap = argparse.ArgumentParser(add_help=True,
                                 description="IEEE MWTL 双栏中文论文编译（支持自定义输入输出）")
    ap.add_argument("--md", default=None, help="输入 Markdown 路径（默认 zh/paper_mwtl_zh.md）")
    ap.add_argument("--pdf", default=None, help="输出 PDF 路径（默认 pdf/IEEE_MWTL_Paper_Chinese_TwoColumn.pdf）")
    args, _unknown = ap.parse_known_args()

    print("=" * 80)
    print("  [IEEE MWTL 官方4页双栏标准] 中文顶刊快报 PDF 自动化排版与编译系统")
    print("  项目负责人: 柳锐凯 (杭州电子科技大学电子信息学院)")
    print("=" * 80)

    zh_md = args.md if args.md else os.path.join(ZH_DIR, "paper_mwtl_zh.md")
    zh_md = os.path.abspath(zh_md)
    if not os.path.isfile(zh_md):
        print(f"[错误] 输入 Markdown 不存在: {zh_md}")
        return None

    # HTML 与 PDF 与输入 md 同名同目录（放在 md 所在目录下），避免多个副本互相覆盖
    md_dir = os.path.dirname(zh_md)
    stem = os.path.splitext(os.path.basename(zh_md))[0]
    html_zh = os.path.join(md_dir, stem + "_TwoColumn.html")
    if args.pdf:
        pdf_zh = os.path.abspath(args.pdf)
        os.makedirs(os.path.dirname(pdf_zh), exist_ok=True)
    else:
        pdf_zh = os.path.join(PDF_DIR, "IEEE_MWTL_Paper_Chinese_TwoColumn.pdf")

    print(f"\n>>> 输入: {zh_md}")
    print(f">>> 输出: {pdf_zh}")

    print("\n>>> 正在解析中文 MWTL Markdown 并生成 IEEE 双栏 HTML (正文字号 8.85pt, 严格控制 4 页紧凑版面)...")
    html_content_zh = parse_markdown_to_ieee_html(zh_md, lang="zh")
    with open(html_zh, "w", encoding="utf-8") as f:
        f.write(html_content_zh)
    print(f"[成功] 中文版 HTML 就绪: {html_zh}")

    print("\n>>> 正在无头编译中文版 IEEE MWTL 双栏 PDF...")
    res_zh = html_to_pdf(html_zh, pdf_zh)

    print("\n" + "=" * 80)
    print("  [完成] IEEE MWTL 官方双栏中文论文 PDF 编译完毕！")
    print(f"  交付路径: {pdf_zh}")
    print("=" * 80)
    return res_zh


if __name__ == "__main__":
    main()
