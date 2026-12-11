import sys,glob
from PIL import Image
fs=sorted(glob.glob(sys.argv[1]+'/post-*.png'));ims=[Image.open(f) for f in fs]
cols=5;rows=(len(ims)+cols-1)//cols;tw,th=360,450
W=Image.new('RGB',(cols*tw,rows*th),'white')
for k,im in enumerate(ims):W.paste(im.resize((tw,th)),((k%cols)*tw,(k//cols)*th))
W.save(sys.argv[2])
