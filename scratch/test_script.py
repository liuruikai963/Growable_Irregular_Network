from latex2mathml.converter import convert
import subprocess, os, pymupdf

eq1_latex = r'''\begin{matrix} \mathcal{I}_{\text{DC-Pass}} = \mathbb{I}\left( \min_{\mathcal{P} \in \mathbb{P}(P_{\text{dc}}, P_{\text{drain}})} \sum_{e \in \mathcal{P}} R_{\text{dc}}(e) \le R_{\text{max}} \right) \\ \cdot \ \mathbb{I}\left( \mathcal{C}_{\text{series}} \cap \mathcal{P} = \emptyset \right) = 1 \end{matrix}'''
eq3_latex = r'''\begin{matrix} \mathcal{I}_{\text{RF-Bypass}} = \mathbb{I}\left( \mathcal{C}_{\text{shunt}}(P_{\text{dc}}) \cap \mathcal{N}_{\text{GND}} \neq \emptyset \right) \\ \cdot \ \mathbb{I}\left( \max_{f \in \mathcal{B}} |Z_{P_{\text{dc}} \to \text{GND}}(f)| \le Z_{\text{virtual}} \right) = 1 \end{matrix}'''

m1 = convert(eq1_latex, display='block')
m3 = convert(eq3_latex, display='block')

html = f"""<!DOCTYPE html>
<html>
<head>
<style>
@page {{ size: A4 portrait; margin: 18mm 13mm; }}
body {{ font-family: 'Times New Roman', 'SimSun', serif; font-size: 9.15pt; line-height: 1.28; margin: 0; }}
.two-column {{ column-count: 2; column-gap: 5.5mm; width: 100%; }}
.eq-block {{ width: 100%; margin: 4pt 0; display: flex; justify-content: space-between; align-items: center; font-size: 8.6pt; }}
.eq-content {{ flex-grow: 1; text-align: left; }}
.eq-content math mtd {{ text-align: left; }}
.eq-num {{ text-align: right; font-size: 8.5pt; min-width: 24px; }}
p {{ margin: 0 0 5pt 0; text-indent: 1.25em; }}
</style>
</head>
<body>
<div class="two-column">
<p>为保证由算法生成的任意拓扑在微波物理与直流供电层面绝对具备物理可行性：</p>
<p><b>1. 直流低阻直通不变量：</b></p>
<div class="eq-block"><div class="eq-content">{m1}</div><div class="eq-num">(1)</div></div>
<p><b>3. 直流端口射频旁路虚地不变量：</b></p>
<div class="eq-block"><div class="eq-content">{m3}</div><div class="eq-num">(3)</div></div>
<p>三大拓扑不变量在图变异阶段执行复杂度为超轻量图遍历检索。</p>
<p>右栏对照文字测试：算子通过在反射最严重的物理位置有针对性地引入阻抗变换阶梯，单调衰减内部反射驻波，实现宽带匹配的快速定向收敛。</p>
</div>
</body>
</html>"""

html_abs = os.path.abspath('scratch/test_eq.html')
pdf_abs = os.path.abspath('scratch/test_eq.pdf')

with open(html_abs, 'w', encoding='utf-8') as f:
    f.write(html)

edge = r'C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe'
subprocess.run([edge, '--headless', '--disable-gpu', '--no-pdf-header-footer', f'--print-to-pdf={pdf_abs}', html_abs])

doc = pymupdf.open(pdf_abs)
doc[0].get_pixmap(dpi=150).save('scratch/test_eq.png')
print('Rendered scratch/test_eq.png successfully')
