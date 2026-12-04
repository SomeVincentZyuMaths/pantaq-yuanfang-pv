"""Three cover studies. Offline paint made from the original canvas, not model outputs."""
import math, random
import numpy as np
from PIL import Image, ImageDraw, ImageFilter

S=1440

def u8(a):return np.clip(a,0,255).astype('uint8')
def clamp(a):return np.clip(a,0,1)
def smooth(a):
    a=clamp(a);return a*a*(3-2*a)
def pil(a):return Image.fromarray(u8(a))
def blend(a,b,w):return a+(b-a)*clamp(w)[...,None]

def floor_plate(im):
    a=np.asarray(im,dtype='float32');y,x=np.mgrid[:S,:S].astype('float32');rng=random.Random(315)
    gray=np.asarray(im.convert('L'),dtype='float32');fine=gray-np.asarray(im.convert('L').filter(ImageFilter.GaussianBlur(5)),dtype='float32')
    # A fan of stone pavers under the moon. The golden silhouette masks the paving, not the reverse.
    vx,hy=267.,819.;depth=np.maximum(0,y-hy);u=(x-vx)/np.maximum(48,depth)
    edges=np.array([-.98,-.57,-.26,.065,.35,.70,1.04,1.56]);ds=np.min(np.stack([np.abs(x-vx-k*depth) for k in edges]),axis=0)
    rows=[838,871,918,983,1075,1203,1374];dy=np.min(np.stack([np.abs(y-z-.031*(x-vx)-1.6*np.sin(x*.035)) for z in rows]),axis=0)
    uneven=1.25*np.sin(.07*x+.021*y)+.055*fine
    seams=smooth((4.3+depth*.004-np.minimum(ds,dy)+uneven)/4.5)
    slab=(np.sin(np.floor((u+1.5)*3.2)*16.+np.searchsorted(rows,y)*3.2)*.5+.5)
    field=smooth((y-hy)/105)*smooth((1338-y)/184)*smooth((709-x)/179)*smooth((x+45)/80)
    gold=smooth((a[:,:,0]-a[:,:,2]-22)/40)*smooth((a[:,:,0]-61)/60)
    field*=1-.93*gold
    tones=np.stack([48+11*slab+fine*.65,65+12*slab+fine*.76,70+16*slab+fine*.9],axis=-1)
    # Cool and ochre dry-brush reflections, discontinuous along the joints.
    streak=.5+.5*np.sin(x*.017+np.sin(y*.016)*2.2)
    tones=blend(tones,np.array([159,147,116],dtype='float32')+fine[...,None]*.55,seams*(.41+.42*streak))
    out=pil(blend(a,tones,field*.87));return out

def swift():
    # A forked tail and narrow sickle wings. Edges and individual flight feathers are dry-brushed.
    size=(350,188);mask=Image.new('L',size);d=ImageDraw.Draw(mask)
    def curve(points):
        out=[points[0]];a=np.array(points[0]);
        for j in range(1,len(points),3):
            b,c,e=(np.array(z) for z in points[j:j+3]);
            for t in np.linspace(0,1,17)[1:]:out.append(tuple((1-t)**3*a+3*(1-t)**2*t*b+3*(1-t)*t*t*c+t**3*e))
            a=e
        return out
    outlines=[[(171,103),(133,66),(84,46),(12,14),(42,46),(67,69),(111,89),(87,79),(71,77),(53,66),(89,99),(121,112),(157,119)],[(154,111),(197,82),(234,64),(337,42),(300,64),(265,87),(235,100),(256,93),(269,91),(282,87),(246,112),(202,126),(167,123)],[(151,109),(164,102),(172,97),(180,98),(190,93),(193,95),(198,98),(206,99),(207,102),(214,103),(202,106),(197,107),(194,112),(187,121),(173,126),(157,129),(144,142),(127,159),(101,169),(116,147),(128,134),(135,124),(123,125),(105,129),(95,131),(115,116),(134,111),(151,109)]]
    for path in outlines:d.polygon(curve(path),fill=255)
    m=np.array(mask,dtype='float32')/255;Y,X=np.mgrid[:size[1],:size[0]];noise=np.random.default_rng(308).normal(0,1,m.shape)
    br=.5+.5*np.sin(X*.14-Y*.57+.65*np.sin(X*.079));body=np.stack([29+15*br,40+19*br,43+24*br],axis=-1)+noise[:,:,None]*5
    line=Image.new('L',size);ld=ImageDraw.Draw(line)
    for endpoints in [[(23,22),(78,52),(134,83)],[(55,49),(97,72),(144,98)],[(198,99),(248,75),(312,51)],[(195,110),(242,93),(268,81)],[(133,134),(158,117),(182,110)]]:ld.line(endpoints,fill=175,width=2)
    body=blend(body,np.array([193,171,109]),np.asarray(line)/255*.80);alpha=clamp(m*(.95+.10*noise));return Image.fromarray(np.dstack([u8(body),u8(alpha*255)]))

def plaza(im):
    base=floor_plate(im);bird=swift();out=base.convert('RGBA');out.alpha_composite(bird,(104,531));
    for x,y,k in [(108,495,.21),(162,468,.12)]:
        small=bird.resize((round(bird.width*k),round(bird.height*k)),Image.Resampling.LANCZOS);a=small.getchannel('A').point(lambda x:int(x*.78));small.putalpha(a);out.alpha_composite(small,(x,y))
    return out.convert('RGB')

def earth(im):
    a=np.asarray(im,dtype='float32'); y,x=np.mgrid[:S,:S].astype('float32');r,g,b=a.transpose(2,0,1)
    gray=np.asarray(im.convert('L'),dtype='float32');grain=gray-np.asarray(im.convert('L').filter(ImageFilter.GaussianBlur(6)),dtype='float32')
    # Part of a planet rises *inside* the lower crescent. The source gold gates every pixel.
    cx,cy,R=555.,1110.,272.;nx=(x-cx)/R;ny=(y-cy)/R;radius=np.hypot(nx,ny);h=R*(1-radius);z=np.sqrt(clamp(1-np.minimum(1,radius)**2));
    gold=smooth((r-b-24)/48)*smooth((r-67)/49)*smooth((g-b-7)/38)
    region=gold*smooth((1192-y)/105)*smooth((815-x)/86)*smooth((x-188)/113)
    posY=(y-832)/292;lon=np.arctan2(nx,.1+z);lat=np.arcsin(np.clip(ny,-1,1));
    # Use actual streaks from the lower right-hand corner of the canvas for the blue surface.
    X=np.clip((1073+145*np.sin(lon*1.38)+89*z+32*np.sin(lat*4.8)).astype(int),0,S-1)
    Y=np.clip((1331+60*np.cos(lon*2.4)+62*np.sin(lat*3.9)+29*np.sin(lon*3.2+lat*4)).astype(int),0,S-1)
    raw=a[Y,X];val=raw.mean(axis=2);vein=np.sin(lon*6+lat*4+.6*np.sin(lat*8))+np.sin(lon*3-lat*8+.7*np.sin(lon*7))*.72+(val-118)/119
    land=smooth((vein-.25)/.80);light=clamp(.22+.55*z-.24*nx-.15*ny)
    sea=np.stack([18+.16*val,51+.27*val,72+.32*val],axis=-1)
    soil=np.stack([50+.48*val,61+.42*val,46+.26*val],axis=-1)
    surf=blend(sea,soil,land)*(.68+.45*light[...,None])+grain[...,None]*.82
    cloud=smooth((np.sin(lat*15+np.sin(lon*4)*1.3+lon*4.8)+(val-120)/90-.66)/.85)*smooth((h-10)/80)
    surf=blend(surf,np.array([186,192,166])+grain[...,None],cloud*.52)
    coast=np.exp(-((h-1.5-grain*.06)/4.6)**2);halo=np.exp(-((h+7)/13.)**2)
    out=blend(a,surf,region*smooth((h+1.5+grain*.14)/6)*smooth((1235-y)/117)*.98)
    out=blend(out,np.array([244,218,139])+grain[...,None]*.62,region*(coast*.85+halo*.20));return pil(out)