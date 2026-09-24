import json
import sys
sys.stdout.reconfigure(encoding='utf-8', errors='replace')

with open('scratch/chen_pdf_analysis.json', 'r', encoding='utf-8') as f:
    data = json.load(f)

for p in data.get('pages', []):
    if p.get('page') in [10, 11, 12, 13]:
        print(f"=== PAGE {p.get('page')} ===")
        print(p.get('text', ''))
