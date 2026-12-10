import cv2,numpy as np
from PIL import Image,ImageDraw,ImageFont,ImageFilter
im=cv2.imread('clean.png');hsv=cv2.cvtColor(im,cv2.COLOR_BGR2HSV)
m=np.zeros(im.shape[:2],np.uint8)
x0,y0,x1,y1=330,676,815,734
sub=((hsv[y0:y1,x0:x1,2]>150)&(hsv[y0:y1,x0:x1,1]<90)).astype(np.uint8)*255
m[y0:y1,x0:x1]=cv2.dilate(sub,np.ones((7,7),np.uint8))
im=cv2.inpaint(im,m,7,cv2.INPAINT_TELEA)
cv2.imwrite('clean2.png',im)
pil=Image.open('clean2.png').convert('RGB')
font='/usr/share/fonts/truetype/liberation/LiberationSerif-Bold.ttf'
import os
if not os.path.exists(font):
    import subprocess;font=subprocess.check_output(['fc-match','-f','%{file}','Liberation Serif:bold']).decode()
# size so that PROTEIN ~ 237px wide
for s in range(30,70):
    f=ImageFont.truetype(font,s)
    if f.getbbox('HALAL COLLAGEN')[2]>=465: break
f=ImageFont.truetype(font,s);txt='HALAL COLLAGEN'
bb=f.getbbox(txt);tw=bb[2]-bb[0];th=bb[3]-bb[1]
cx=581;ty=689
layer=Image.new('RGBA',pil.size,(0,0,0,0));d=ImageDraw.Draw(layer)
d.text((cx-tw/2-bb[0]+2,ty-bb[1]+3),txt,font=f,fill=(10,20,60,140))
layer=layer.filter(ImageFilter.GaussianBlur(2))
d=ImageDraw.Draw(layer);d.text((cx-tw/2-bb[0],ty-bb[1]),txt,font=f,fill=(236,238,245,235))
pil=Image.alpha_composite(pil.convert('RGBA'),layer).convert('RGB')
pil.save('clean_final.png');print(s,tw,th)
