import fitz

doc = fitz.open(r'D:\study\research\text\不规则微带线\new\Automated_Broadband_Power_Amplifier_Design_via_Circuit-Graph_Evolution_and_Layout-Aware_Synthesis.pdf')

# Render page 10 (Page 11) and page 11 (Page 12)
pix11 = doc[10].get_pixmap(dpi=150)
pix11.save('scratch/chen_page11.png')

pix12 = doc[11].get_pixmap(dpi=150)
pix12.save('scratch/chen_page12.png')

print("Saved pages 11 and 12")
