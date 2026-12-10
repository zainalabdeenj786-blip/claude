import cv2,numpy as np,sys
im=cv2.imread(sys.argv[1]);h,w=im.shape[:2]
hsv=cv2.cvtColor(im,cv2.COLOR_BGR2HSV)
white=(((hsv[...,2]>200)&(hsv[...,1]<60))|(hsv[...,2]<95)).astype(np.uint8)*255
boxes=[(195,135,885,220),(455,220,680,290),(160,590,925,675),(400,660,620,730)]
m=np.zeros((h,w),np.uint8)
for x0,y0,x1,y1 in boxes: m[y0:y1,x0:x1]=white[y0:y1,x0:x1]
m=cv2.dilate(m,np.ones((7,7),np.uint8))
cv2.imwrite(sys.argv[3],m)
out=cv2.inpaint(im,m,9,cv2.INPAINT_TELEA)
cv2.imwrite(sys.argv[2],out)
# clone bubble-wrap texture over the side edges of each caption band
def clone(img,x0,y0,x1,y1,dy,feather=10):
    src=img[y0+dy:y1+dy,x0:x1].astype(np.float32)
    a=np.ones((y1-y0,x1-x0),np.float32)
    a=cv2.copyMakeBorder(a[feather:-feather,feather:-feather],feather,feather,feather,feather,cv2.BORDER_CONSTANT,value=0)
    a=cv2.GaussianBlur(a,(0,0),feather/2)[...,None]
    img[y0:y1,x0:x1]=(src*a+img[y0:y1,x0:x1]*(1-a)).astype(np.uint8)
for (x0,y0,x1,y1,dy) in [(140,575,275,745,175),(845,575,945,745,175),(180,125,255,300,180),(850,125,910,300,180)]:
    clone(out,x0,y0,x1,y1,dy)
cv2.imwrite(sys.argv[2],out)
