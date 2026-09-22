import fitz
import sys
sys.stdout.reconfigure(encoding='utf-8')


doc = fitz.open('paper_draft/pdf/IEEE_TMTT_Paper_Chinese_TwoColumn_Latest.pdf')
for pno in range(len(doc)):
    page = doc[pno]
    text = page.get_text()
    lines = [l.strip() for l in text.split('\n') if l.strip()]
    first_few = " | ".join(lines[:3]) if lines else "EMPTY"
    last_few = " | ".join(lines[-3:]) if lines else "EMPTY"
    print(f"=== Page {pno+1} (total lines {len(lines)}) ===")
    print(f"  Start: {first_few[:80]}")
    print(f"  End:   {last_few[:80]}")
