import fitz
import sys
sys.stdout.reconfigure(encoding='utf-8', errors='replace')

doc = fitz.open(r'D:\study\research\text\不规则微带线\new\Automated_Broadband_Power_Amplifier_Design_via_Circuit-Graph_Evolution_and_Layout-Aware_Synthesis.pdf')

for i in [9, 10, 11, 12]:
    page = doc[i]
    print(f"=== PAGE {i+1} ===")
    for b in page.get_text('words'):
        # b: (x0, y0, x1, y1, word, block_no, line_no, word_no)
        w = b[4]
        if any(c in w.lower() for c in ['pin', 'pout', 'dbm', 'gain', 'am/am', 'p_in', 'drive']):
            print(f"  {w} at ({b[0]:.1f}, {b[1]:.1f})")
