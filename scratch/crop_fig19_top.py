from PIL import Image

im12 = Image.open('scratch/chen_page12.png')
w12, h12 = im12.size
# Let's crop right half of page 12
fig19_top = im12.crop((w12//2, 0, w12, int(h12*0.6)))
fig19_top.save('scratch/fig19_top.png')
print("Saved fig19_top.png")
