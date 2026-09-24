from PIL import Image

im11 = Image.open('scratch/chen_page11.png')
w11, h11 = im11.size
fig19_full = im11.crop((w11//2, int(h11*0.2), w11, int(h11*0.7)))
fig19_full.save('scratch/fig19_full.png')
print("Saved fig19_full.png")
