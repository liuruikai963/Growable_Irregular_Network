from PIL import Image

im10 = Image.open('scratch/chen_page11.png')
# Fig 15 is on page 10 (Page 11) or page 9 (Page 10)?
# Wait, doc[9] is Page 10. Let's check page 10 as well.
import fitz
doc = fitz.open(r'D:\study\research\text\不规则微带线\new\Automated_Broadband_Power_Amplifier_Design_via_Circuit-Graph_Evolution_and_Layout-Aware_Synthesis.pdf')
doc[9].get_pixmap(dpi=150).save('scratch/chen_page10.png')
im9 = Image.open('scratch/chen_page10.png')

# In page 10, Fig 15 is at top right.
w, h = im9.size
fig15 = im9.crop((w//2, 0, w, h//2))
fig15.save('scratch/fig15.png')

# In page 11 (Page 12), Fig 19 is at bottom right or top right?
# In page 11 (doc[10], Page 11), Fig 19 is at bottom right.
im11 = Image.open('scratch/chen_page11.png')
w11, h11 = im11.size
fig19 = im11.crop((w11//2, h11//2, w11, h11))
fig19.save('scratch/fig19.png')

print("Cropped Fig 15 and Fig 19 successfully")
