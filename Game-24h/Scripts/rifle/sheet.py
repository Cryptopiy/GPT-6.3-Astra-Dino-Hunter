"""contact sheet: sheet.py out.png cols width a.png b.png ..."""
import sys
from PIL import Image
o,c,w,*f=sys.argv[1:];c=int(c);w=int(w);I=[Image.open(x).convert("RGB") for x in f];I=[i.resize((w,round(i.height*w/i.width)),Image.LANCZOS) for i in I];h=max(i.height for i in I);r=-(-len(I)//c);S=Image.new("RGB",(c*w,r*h))
for k,i in enumerate(I): S.paste(i,(k%c*w,k//c*h))
S.save(o)
