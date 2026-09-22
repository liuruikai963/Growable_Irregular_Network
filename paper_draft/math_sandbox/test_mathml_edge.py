# -*- coding: utf-8 -*-
import os
import subprocess
from pathlib import Path
import fitz
from latex2mathml.converter import convert

f1 = r'\mathbf{x}_A \prec_c \mathbf{x}_B'
f2 = r'\overline{P}_e = \frac{1}{2}\text{Re}\{V_e I_e^*\}, \quad \rho_e = \overline{P}_e / P_{\text{in}}'
f3 = r'P_{\text{prune}}(e) = \begin{cases} 0, & \text{若 } e \in \mathcal{P}_{\text{immune}} \quad (\text{直流通路与谐波陷阱绝对免死}) \\ 1, & \text{若 } \rho_e < \eta_{\text{dead}} \quad (\text{电磁死区安全剪除}) \\ P_{\text{rand}}(e), & \text{其他情况} \end{cases}'
f4 = r'\mathbf{x}_A \prec_c \mathbf{x}_B \iff \begin{cases} \mathbf{F}(\mathbf{x}_A) \prec \mathbf{F}(\mathbf{x}_B), & \text{若 } CV(\mathbf{x}_A) \le \epsilon \text{ 且 } CV(\mathbf{x}_B) \le \epsilon \\ CV(\mathbf{x}_A) < CV(\mathbf{x}_B), & \text{若 } CV(\mathbf{x}_A) > \epsilon \text{ 或 } CV(\mathbf{x}_B) > \epsilon \end{cases}'

html_content = f"""<!DOCTYPE html>
<html>
<head>
<meta charset="utf-8">
<style>
body {{
    font-family: 'Times New Roman', 'SimSun', serif;
    font-size: 10pt;
    line-height: 1.5;
    padding: 30px;
    max-width: 800px;
    margin: auto;
}}
math {{
    font-family: 'Cambria Math', 'Latin Modern Math', 'Times New Roman', serif;
    font-size: 1.05em;
}}
.formula-block {{
    margin: 18px 0;
    text-align: center;
}}
</style>
</head>
<body>
<h2>IEEE T-MTT 公式渲染测试 (MathML 原生驱动)</h2>
<hr>

<h3>测试 1: 行内公式与文字混排 (对标截图 1 & 2)</h3>
<p>根据 Kalyanmoy Deb 提出的约束支配准则，个体 {convert(f1)} 约束支配个体（记为 {convert(f1)}）当且仅当：</p>
<p>设微带分支承载的时间平均有功功率为 {convert(f2)}。分支剪枝决策规则如下：</p>

<h3>测试 2: 分段函数 cases (对标截图 2 公式 (2))</h3>
<div class="formula-block">{convert(f3)}</div>

<h3>测试 3: 约束支配 cases (对标截图 1 公式 (11))</h3>
<div class="formula-block">{convert(f4)}</div>
</body>
</html>
"""

sandbox_dir = Path(r"d:\study\research\project\HFSS\Growable_Irregular_Network\paper_draft\math_sandbox")
html_path = sandbox_dir / "test.html"
pdf_path = sandbox_dir / "test.pdf"
png_path = sandbox_dir / "test_preview.png"

with open(html_path, "w", encoding="utf-8") as f:
    f.write(html_content)

edge = r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe"
if not os.path.exists(edge):
    edge = r"C:\Program Files\Microsoft\Edge\Application\msedge.exe"

cmd = [
    edge,
    "--headless",
    "--disable-gpu",
    "--run-all-compositor-stages-before-draw",
    f"--print-to-pdf={pdf_path}",
    str(html_path)
]
subprocess.run(cmd, check=True)
print("[OK] PDF generated successfully!")

doc = fitz.open(pdf_path)
page = doc[0]
pix = page.get_pixmap(dpi=200)
pix.save(png_path)
print(f"[OK] Rendered preview saved: {png_path} ({pix.width}x{pix.height})")
