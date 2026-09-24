from PIL import Image

im11 = Image.open('scratch/chen_page11.png')
w11, h11 = im11.size
# Crop upper half of Fig 19: x from w11/2 to w11, y from h11*0.45 to h11*0.85
fig19_ab = im11.crop((w11//2, int(h11*0.45), w11, int(h11*0.85)))
fig19_ab.save('scratch/fig19_ab.png')
print("Saved fig19_ab.png")
