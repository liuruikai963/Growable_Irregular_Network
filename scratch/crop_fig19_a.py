from PIL import Image

im11 = Image.open('scratch/chen_page11.png')
w11, h11 = im11.size
fig19_a = im11.crop((w11//2, int(h11*0.05), w11, int(h11*0.35)))
fig19_a.save('scratch/fig19_a.png')
print("Saved fig19_a.png")
