import re
with open('paper_draft/zh/论文初稿_中文版_IEEE_TMTT.md', 'r', encoding='utf-8') as f:
    text = f.read()

for i, m in enumerate(re.finditer(r'\$\$([\s\S]*?)\$\$', text)):
    content = m.group(1).strip()
    tag_m = re.search(r'\\tag\{(\d+)\}', content)
    tag = tag_m.group(1) if tag_m else 'No tag'
    first_line = content.split('\n')[0]
    print(f"Eq {tag} (len={len(content)}): {first_line[:60]}")
