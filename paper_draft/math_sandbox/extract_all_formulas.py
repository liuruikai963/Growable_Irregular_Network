# -*- coding: utf-8 -*-
"""
Extract all formulas from the latest manuscript files and display them with context.
"""
import re
from pathlib import Path

base_dir = Path(r"d:\study\research\project\HFSS\Growable_Irregular_Network\paper_draft")
main_file = base_dir / "zh" / "论文初稿_中文版_IEEE_TMTT.md"
staged_file = base_dir / "zh" / "staged_Section_II_A.md"

with open(main_file, "r", encoding="utf-8") as f:
    text_main = f.read()

try:
    with open(staged_file, "r", encoding="utf-8") as f:
        text_staged = f.read()
except Exception:
    text_staged = ""

def extract_math_blocks(text, label):
    print(f"\n==================== {label} ====================")
    # Find all $$ ... $$ blocks
    pattern = r'(\$\$.*?\$\$)'
    matches = list(re.finditer(r'\$\$(.*?)\$\$', text, re.DOTALL))
    print(f"Total display formulas found: {len(matches)}")
    for idx, m in enumerate(matches, 1):
        content = m.group(1).strip()
        # Find context before and after
        start = max(0, m.start() - 150)
        end = min(len(text), m.end() + 150)
        context_before = text[start:m.start()].strip().split('\n')[-1]
        context_after = text[m.end():end].strip().split('\n')[0]
        print(f"\n--- Formula {idx} ---")
        print(f"Before: {context_before}")
        print(f"LaTeX:\n{content}")
        print(f"After: {context_after}")

extract_math_blocks(text_main, "Main Manuscript (zh/论文初稿_中文版_IEEE_TMTT.md)")
if text_staged:
    extract_math_blocks(text_staged, "Staged Section II-A (zh/staged_Section_II_A.md)")
