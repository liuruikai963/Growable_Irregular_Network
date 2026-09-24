import json
import re
import sys
sys.stdout.reconfigure(encoding='utf-8', errors='replace')

with open('scratch/chen_pdf_analysis.json', 'r', encoding='utf-8') as f:
    data = json.load(f)

for p in data.get('pages', []):
    pg = p.get('page')
    txt = p.get('text', '')
    for line in txt.split('\n'):
        if any(k in line.lower() for k in ['input power', 'pin', 'drive', 'cw power', 'p_in', 'saturation', 'gain of']):
            print(f"[P{pg}] {line.strip()}")
