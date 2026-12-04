"""月相手记 — portrait-only 120-second album sampler.

Dependencies: Pillow, NumPy, ModernGL/glcontext, FFmpeg + ffprobe.
Run: python scripts/vertical_v3.py [--proofs DIR] [--out DIR] [--work DIR]
The v2 AAC master is stream-copied when present. No older render is overwritten.
PV_SERIF can point to a local Noto Serif SC font; the Song face is never faked.
"""
import argparse
from bisect import bisect_right
from collections import namedtuple
from functools import lru_cache
import json
import math
import os
from pathlib import Path
import re
import shutil
import subprocess as sp
import tempfile
import time

import moderngl as gl
import numpy as np
from PIL import Image, ImageDraw, ImageFont

HERE = Path(__file__).resolve().parent
W, H, FPS, SEG = 1080, 1920, 60, 10
LYW, LYH = 910, 332
EDGE = 0.27  # Half width of the page-turn, centred on the audio crossfade.
MOVIE = '愿终聚向远方-120s-vertical-v3-1080x1920-60fps.mp4'
BOARD = '愿终聚向远方-120s-vertical-v3-十二帧一览.jpg'
MODES = ('overture', 'plate', 'gate', 'disc', 'interlude', 'coda')
# paper / main ink / still-readable unsung ink / copperplate accent
PALETTES = {
    'night': ('171a1d','f7ecd6','c4b7a4','e5b56e'), 'ivory': ('f1e9d8','272622','625b4e','944625'),
    'blue': ('1a2935','f6efdc','c0c7c3','f2c680'), 'wine': ('392625','f8ecd9','cebab0','f2bb85'),
    'mist': ('e0e5d9','242e2a','56625c','794a28'), 'blush': ('e9d8c9','322925','62524c','883d36'),
    'moss': ('203b34','f3edd5','c3cbb6','e3c67d'), 'slate': ('222c37','f3efe4','c0c8d0','a7d8e5'),
    'plum': ('332b39','f5ebde','c9bac7','efc494'), 'linen': ('eae2cc','2c2a23','605b4c','884423'),
}
PROOF_TIMES = (5.3, 2.1, 8.2, 1.6, 3.2, 3.4, 5.2, 5.1, 2.5, 4.0, 4.95, 5.4)

def rgb(v): return tuple(bytes.fromhex(v))
def col(v, a=255): return rgb(v) + (a,)
def sat(v): return min(1., max(0., v))
def ease(v): v=sat(v); return v*v*(3.-2.*v)
def data(path): return json.loads(path.read_text('utf-8-sig'))

def findfont(*candidates):
    for cand in candidates:
        if cand and Path(cand).is_file(): return str(cand)
    raise FileNotFoundError(f'Font not found; tried: {candidates}')

class Faces:
    def __init__(self, root):
        local=root/'local-assets'/'fonts'; win=Path(os.environ.get('WINDIR','C:/Windows'))/'Fonts'
        noto=Path('/usr/share/fonts/opentype/noto'); dej=Path('/usr/share/fonts/truetype/dejavu')
        self.paths={
            'song':findfont(os.getenv('PV_SERIF'),local/'NotoSerifSC-VF.ttf',win/'NotoSerifSC-VF.ttf',noto/'NotoSerifCJK-Regular.ttc'),
            'kai':findfont(local/'LXGWWenKai-Medium.ttf',win/'LXGWWenKaiMono-Medium.ttf',win/'simkai.ttf',noto/'NotoSerifCJK-Regular.ttc'),
            'small':findfont(local/'MiSans-Medium.ttf',win/'msyh.ttc',noto/'NotoSansCJK-Regular.ttc'),
            'italic':findfont(win/'georgiai.ttf',dej/'DejaVuSerif-Italic.ttf'),
            'roman':findfont(win/'georgia.ttf',dej/'DejaVuSerif.ttf'),
            'mono':findfont(local/'RobotoMono-Regular.ttf',win/'consola.ttf',dej/'DejaVuSansMono.ttf'),
            'emoji':findfont(win/'seguiemj.ttf',Path('/usr/share/fonts/truetype/ancient-scripts/Symbola_hint.ttf'),dej/'DejaVuSans.ttf'),
        }

    @lru_cache(maxsize=75)
    def get(self,key,px,weight=550):
        path=self.paths[key]; index=2 if 'CJK-' in path and path.endswith('.ttc') else 0
        f=ImageFont.truetype(path,px,index=index)
        if key=='song':
            try: axes=f.get_variation_axes()
            except OSError: axes=[]
            if axes: f.set_variation_by_axes([max(ax['minimum'], min(ax['maximum'],weight)) if b'weight' in ax['name'].lower() else ax['default'] for ax in axes])
        return f

def label(d,x,y,s,f,ink,spacing=2.5,anchor='l'):
    widths=[f.getlength(c) for c in s]; width=sum(widths)+max(len(s)-1,0)*spacing
    if anchor=='r': x-=width
    elif anchor=='m': x-=width*.5
    for c,g in zip(s,widths):
        d.text((round(x),y),c,font=f,fill=ink,anchor='ls');x+=g+spacing
    return x

def crescent(canvas,x,y,diam,color,flip=False):
    # Antialiased printer's mark made from two offset circles, with a registration star.
    k=4; s=diam*k; m=Image.new('L',(s,s)); b=ImageDraw.Draw(m)
    b.ellipse((.06*s,.04*s,.88*s,.87*s),fill=255)
    b.ellipse((.30*s,-.05*s,1.01*s,.70*s),fill=0)
    pts=[(.82,.62),(.85,.69),(.92,.72),(.85,.75),(.82,.82),(.79,.75),(.72,.72),(.79,.69)]
    b.polygon([(a*s,z*s) for a,z in pts],fill=255)
    if flip: m=m.transpose(Image.Transpose.FLIP_LEFT_RIGHT)
    m=m.resize((diam,diam),Image.Resampling.LANCZOS)
    tile=Image.new('RGBA',(diam,diam),color);tile.putalpha(m);canvas.alpha_composite(tile,(x,y))

def page_type(p,track,faces):
    bg,fg,mut,ac=PALETTES[p['paper']]; ink,quiet,copper=col(fg),col(mut),col(ac)
    im=Image.new('RGBA',(W,H)); d=ImageDraw.Draw(im); F=faces.get; mode=p['mode']; n=p['id']
    def txt(x,y,s,k,px,fill=ink,anchor='ls',weight=550):
        d.text((x,y),s,font=F(k,px,weight),fill=fill,anchor=anchor)
    def hair(coords, color=mut, alpha=120): d.line(coords,fill=col(color,alpha),width=1)
    def eyebrow(x,y,zh,en):
        txt(x,y,zh,'kai',38,copper); start=x+len(zh)*38+21
        d.line((start,y-12,start+44,y-12),fill=copper,width=2)
        label(d,start+62,y-4,en,F('mono',21),quiet,3.0)
    def song_name(x,y):
        name=track['name']; ordinary=''.join(c for c in name if ord(c)<0x1f000)
        txt(x,y,ordinary,'kai',52)
        xx=x+F('kai',52).getlength(ordinary)
        for c in name[len(ordinary):]:
            txt(round(xx+9),y+1,c,'emoji',41,copper);xx+=F('emoji',41).getlength(c)
    def figure(x,y): txt(x,y,'Fig.','italic',28,quiet)
    # Running head. The secondary names come from the album manifest, including the duet.
    crescent(im,82,90,40,copper)
    txt(138,124,'愿终聚向远方','kai',35)
    artist='   ×   '.join(track['artists'])
    txt(995,121,artist,'small',29,ink,'rs')
    hair((84,166,996,166),fg,93)
    # Running foot; small type is deliberately non-essential to the song or lyrics.
    hair((84,1669,996,1669),fg,97)
    txt(84,1728,'月相手记','kai',28,quiet)
    hair((220,1718,258,1718),mut,185)
    label(d,280,1724,'LUNAR NOTES',F('mono',19),quiet,2.8)
    txt(996,1729,f'{n:02d}  /  12','mono',25,quiet,'rs')
    if mode=='overture':
        eyebrow(86,1055,'序章','OVERTURE')
        txt(77,1248,'愿终聚','song',147,ink,weight=620)
        txt(205,1425,'向远方','song',147,copper,weight=620)
        hair((87,1532,133,1532),ac,245)
        txt(156,1544,'01','mono',25,quiet);txt(215,1546,track['name'],'italic',42)
    elif mode=='coda':
        label(d,540,1072,'尾 声   /   C O D A',F('small',27),copper,1.2,'m')
        txt(540,1281,'愿终聚向远方','song',126,ink,'ms',610)
        hair((413,1356,667,1356),ac,167)
        txt(540,1468,track['name'],'kai',45,ink,'ms')
    elif mode=='interlude':
        figure(84,325);txt(83,427,'07','italic',95,copper)
        eyebrow(86,1055,'间奏','INTERLUDE')
        txt(84,1254,'Green','italic',143)
        txt(166,1400,'Symphony','italic',143,copper)
        txt(88,1535,'钢琴  孟令达     ·     指挥  范弘民','kai',34,quiet)
    else:
        cap_zh,cap_en=p['caption'].split('  /  ')
        if mode=='plate':
            for x,y,dx,dy in [(84,228,-1,-1),(996,882,1,1)]:
                hair((x+5*dx,y,x+19*dx,y),ac,195);hair((x,y+5*dy,x,y+19*dy),ac,195)
        if mode in ('plate','disc'):
            txt(996,938,cap_en,'italic',28,quiet,'rs');tw=F('italic',28).getlength(cap_en)
            txt(round(996-tw-23),937,cap_zh,'kai',26,quiet,'rs')
            txt(85,1051,f'Nº {n:02d}','italic',36,copper)
            hair((202,1014,202,1058),mut,160);song_name(228,1056)
        else:
            figure(84,339);txt(77,455,f'{n:02d}','italic',108,copper)
            hair((86,488,164,488),ac,220)
            txt(87,555,cap_zh,'kai',34,ink);txt(89,600,cap_en,'italic',27,quiet)
            crescent(im,90,825,46,copper,flip=(n==9))
            d.line((85,1037,132,1037),fill=copper,width=2);song_name(153,1056)
    return im

Glyph=namedtuple('Glyph','char start end')
Phrase=namedtuple('Phrase','start glyphs onsets texture')

def yrc_glyphs(path,offset):
    result=[]
    for raw in path.read_text('utf-8-sig').splitlines():
        if not re.match(r'^\[\d+,\d+\]',raw):continue
        for ms,dur,token in re.findall(r'\((\d+),(\d+),\d+\)([^()]*)',raw):
            chars=[c for c in token if not c.isspace()]
            for i,c in enumerate(chars):
                s=(int(ms)+int(dur)*i/len(chars))/1000-offset
                e=(int(ms)+int(dur)*(i+1)/len(chars))/1000-offset
                result.append(Glyph(c,s,max(s+.001,e)))
    return result

def char_advance(f,c): return f.size*.38 if c.isspace() else f.getlength(c)+1.2

def lyric_texture(ctx,rows,faces,size):
    # R: glyph coverage; G: monotonic reading coordinate through both typeset lines.
    mask=Image.new('L',(LYW,LYH));d=ImageDraw.Draw(mask);g=np.zeros((LYH,LYW),dtype='u1')
    font=faces.get('song',size,590); total=sum(not c.isspace() for row in rows for c in row);i=0
    for r,row in enumerate(rows):
        x=2 if r==0 else 38; baseline=(131,266)[r]
        for c in row:
            w=char_advance(font,c)
            if not c.isspace():
                xx=round(x);d.text((xx,baseline),c,font=font,anchor='ls',fill=255)
                lo=max(0,xx-2);hi=min(LYW,round(x+w)+2)
                val=(i+np.clip((np.arange(lo,hi)-x)/max(1,w),0,1))/total
                g[r*161:min(LYH,r*161+161),lo:hi]=np.rint(255*val).astype('u1')[None,:];i+=1
            x+=w
        assert x<=866, (rows,x,'lyric exceeded right-side safe area')
    pair=np.dstack((np.asarray(mask),g));tex=ctx.texture((LYW,LYH),2,pair.tobytes());tex.repeat_x=tex.repeat_y=False
    return tex

def phrases(ctx,p,track,cut,root,faces):
    if not p.get('phrases'):return []
    gs=yrc_glyphs(root/'lyric'/(track['stem']+'.yrc'),cut['start']); src=''.join(g.char for g in gs)
    size=98
    for size in range(98,77,-1):
        font=faces.get('song',size,590)
        if all((2 if j==0 else 38)+sum(char_advance(font,c) for c in row)<=864 for rows in p['phrases'] for j,row in enumerate(rows)): break
    out=[];last=-1
    for rows in p['phrases']:
        text=''.join(c for row in rows for c in row if not c.isspace());idx=src.find(text,max(0,last))
        while idx>=0 and not -.50<=gs[idx].start<SEG:idx=src.find(text,idx+1)
        if idx<0:raise ValueError((track['name'],text,'no matching YRC phrase in cut'))
        if last>=0 and idx!=last:raise ValueError((track['name'],text,'YRC gap between phrases'))
        matched=gs[idx:idx+len(text)];last=idx+len(text)
        out.append(Phrase(matched[0].start,matched,tuple(g.start for g in matched),lyric_texture(ctx,rows,faces,size)))
    shown={g for phrase in out for g in phrase.glyphs}
    assert not [g for g in gs if 0<=g.start<SEG and g not in shown], (track['name'],'missing sung text')
    return out
VERT='''#version 330
void main(){vec2 p=vec2((gl_VertexID<<1)&2,gl_VertexID&2);gl_Position=vec4(p*2.-1.,0,1);}'''
WIPE='''#version 330
out vec4 frag; uniform sampler2D beforePage,afterPage;uniform float turn;
void main(){vec2 uv=gl_FragCoord.xy/vec2(1080,1920);
    vec3 a=texture(beforePage,uv).rgb,b=texture(afterPage,uv).rgb;
    float travel=mix(-.16,1.16,turn),d=1.-uv.x+.17*(uv.y-.5)-travel;
    float next=1.-smoothstep(-.004,.004,d);
    float shadow=.22*exp(-pow((d-.008)/.028,2.));
    float edge=.27*exp(-pow((d+.003)/.0038,2.));
    frag=vec4(mix(mix(a*(1.-shadow),b,next),vec3(.86,.73,.55),edge),1.);}
'''
PACK='''#version 330
// Four bytes per pixel, laid out as a top-down NV12 frame. Sample in gamma-coded BT.709.
out vec4 frag; uniform sampler2D picture;
const vec3 Y=vec3(.2126,.7152,.0722);const vec2 WH=vec2(1080,1920);
float luma(ivec2 p){return (16.+219.*dot(texelFetch(picture,p,0).rgb,Y))/255.;}
vec2 chroma(ivec2 p){vec3 c=texture(picture,(vec2(p)+vec2(1.))/WH).rgb;float y=dot(c,Y);
return (vec2(128.)+224.*vec2((c.b-y)/1.8556,(c.r-y)/1.5748))/255.;}
void main(){ivec2 p=ivec2(gl_FragCoord.xy);p.x*=4;
if(p.y<1920)frag=vec4(luma(p),luma(p+ivec2(1,0)),luma(p+ivec2(2,0)),luma(p+ivec2(3,0)));
else{p.y=(p.y-1920)*2;frag=vec4(chroma(p),chroma(p+ivec2(2,0)));}}
'''

class Press:
    def __init__(self,root,pages,tracks,cuts,faces):
        self.ctx=ctx=gl.create_standalone_context(require=330);print('GPU:',ctx.info['GL_RENDERER'],flush=True)
        self.pages=pages;self.types=[];self.lyrics=[];self.dynamics=np.zeros(len(tracks)*SEG*FPS)
        self.prog=ctx.program(vertex_shader=VERT,fragment_shader=(HERE/'vertical_v3.frag').read_text('utf8'))
        self.wipe=ctx.program(vertex_shader=VERT,fragment_shader=WIPE);self.pack=ctx.program(vertex_shader=VERT,fragment_shader=PACK)
        self.vao,self.vwipe,self.vpack=[ctx.vertex_array(k,[]) for k in (self.prog,self.wipe,self.pack)]
        for name,i in [('art',0),('grain',1),('typePage',2),('lettering',3)]:self.prog[name].value=i
        self.wipe['beforePage'].value=0;self.wipe['afterPage'].value=1;self.pack['picture'].value=0
        with Image.open(root/'local-assets'/'cover-official.jpg') as image:
            image=image.convert('RGB'); self.art=ctx.texture(image.size,3,image.tobytes(),alignment=1)
        self.art.build_mipmaps();self.art.filter=(gl.LINEAR_MIPMAP_LINEAR,gl.LINEAR);self.art.repeat_x=self.art.repeat_y=False
        rng=np.random.default_rng(12025);noise=rng.normal(0,30,(512,512)); fibres=rng.normal(0,18,(512,512))
        for dx in range(1,6):noise+=np.roll(fibres,dx,axis=1)*.16
        tex=np.clip(128+noise,0,255).astype('u1');self.paper=ctx.texture((512,512),1,tex.tobytes())
        self.empty=ctx.texture((1,1),2,b'\0\0')
        for page,track,cut in zip(pages,tracks,cuts,strict=True):
            assert page['id']==track['no']==cut['no'] and track['id']==cut['id']
            image=page_type(page,track,faces); tex=ctx.texture(image.size,4,image.tobytes());tex.repeat_x=tex.repeat_y=False
            self.types.append(tex);self.lyrics.append(phrases(ctx,page,track,cut,root,faces))
        def target(sz):
            tx=ctx.texture(sz,4);tx.repeat_x=tx.repeat_y=False
            return (tx,ctx.framebuffer(color_attachments=[tx]))
        self.targets=[target((W,H)) for _ in range(3)];self.packet=target((W//4,H*3//2))
        print('Verified',sum(len(z) for z in self.lyrics),'lyric spreads against the source YRC.',flush=True)

    def listen(self,audio):
        rate=12000;step=rate//FPS;length=len(self.dynamics)*step
        raw=sp.check_output(['ffmpeg','-nostdin','-v','error','-i',str(audio),'-map','0:a:0','-vn','-ar',str(rate),'-ac','1','-f','f32le','pipe:1'])
        data=np.frombuffer(raw,dtype='<f4')[:length];data=np.pad(data,(0,length-len(data)))
        rms=np.sqrt(np.mean(data.reshape(-1,step)**2,axis=1));last=0.
        for base in range(0,len(rms),SEG*FPS):
            chunk=rms[base:base+SEG*FPS];low,high=np.percentile(chunk,[12,92])
            for j,v in enumerate(np.clip((chunk-low)/max(.004,high-low),0.,1.)):
                last+=(v-last)*(.23 if v>last else .061);self.dynamics[base+j]=last

    def scene(self,i,t,b):
        p=self.pages[i];pr=self.prog; target=self.targets[b];target[1].use();self.ctx.viewport=(0,0,W,H)
        self.art.use(0);self.paper.use(1);self.types[i].use(2)
        for key,c in zip(('paper','ink','quiet','accent'),PALETTES[p['paper']]):pr[key].value=tuple(x/255 for x in rgb(c))
        for key in ('focus','span','drift'):pr[key].value=p[key]
        pr['layoutKind'].value=MODES.index(p['mode']);pr['phase'].value=-1.42+i*.72
        pr['timeIn'].value=t;pr['printAlpha'].value=.64+.36*ease(t/.6) if i==0 else 1.
        pr['pulse'].value=float(self.dynamics[min(len(self.dynamics)-1,max(0,round((i*SEG+t)*FPS)))])
        cues=self.lyrics[i]; cursor=0.;alpha=1.;voice=0.;lift=0.;n=0;glyphtex=self.empty
        if cues:
            idx=max(0,bisect_right([q.start for q in cues],t+.075)-1);q=cues[idx];n=len(q.glyphs);glyphtex=q.texture
            j=bisect_right(q.onsets,t)-1
            if j<0:cursor=-.85
            else:
                g=q.glyphs[j];frac=sat((t-g.start)/(g.end-g.start));cursor=j+frac
                voice=1.-ease((t-g.end)/.18)
                if j==n-1:cursor+=sat((t-g.end)/.25)*1.2
            if idx:
                age=t-(q.start-.075);alpha=ease(age/.145);lift=9.*(1.-ease(age/.23))
            if idx+1<len(cues):
                left=cues[idx+1].start-.075-t;alpha*=ease(left/.10)
        glyphtex.use(3);pr['countGlyph'].value=float(n);pr['cursor'].value=cursor;pr['lyricAlpha'].value=alpha;pr['lift'].value=lift;pr['voicing'].value=voice
        self.vao.render(gl.TRIANGLES,vertices=3)
        return target

    def frame(self,t):
        mid=int(math.floor(t/SEG+.5));delta=t-mid*SEG
        if 0<mid<len(self.pages) and abs(delta)<EDGE:
            a=self.scene(mid-1,SEG+delta,0);b=self.scene(mid,delta,1);dest=self.targets[2];dest[1].use()
            self.ctx.viewport=(0,0,W,H);a[0].use(0);b[0].use(1);self.wipe['turn'].value=ease((delta+EDGE)/(2*EDGE))
            self.vwipe.render(gl.TRIANGLES,vertices=3);return dest
        i=min(len(self.pages)-1,max(0,int(t//SEG)));return self.scene(i,t-i*SEG,0)

    def rgb(self,t):
        target=self.frame(t);return Image.frombytes('RGB',(W,H),target[1].read(components=3,alignment=1))

    def nv12(self,t):
        src=self.frame(t);self.packet[1].use();self.ctx.viewport=(0,0,W//4,H*3//2)
        src[0].use(0);self.vpack.render(gl.TRIANGLES,vertices=3)
        return self.packet[1].read(components=4,alignment=1)


def overview(shots,tracks,faces,path):
    thumb=(288,512); gap=24; pitch=thumb[0]+gap; top=143; rowH=577
    board=Image.new('RGB',(4*pitch+gap,top+3*rowH+9),'#222423');d=ImageDraw.Draw(board);f=faces.get
    d.text((gap,75),'月相手记',font=f('song',51,600),anchor='ls',fill='#f6eedb')
    d.text((254,72),'愿终聚向远方  /  竖屏分镜',font=f('kai',30),anchor='ls',fill='#ddd2bc')
    d.text((board.width-gap,70),'12 TRACKS   /   120 SEC',font=f('mono',22),anchor='rs',fill='#d5b68b')
    d.line((gap,107,board.width-gap,107),fill='#68665d')
    for i,(im,track) in enumerate(zip(shots,tracks,strict=True)):
        x=gap+i%4*pitch;y=top+i//4*rowH;board.paste(im.resize(thumb,Image.Resampling.LANCZOS),(x,y));by=y+548
        d.text((x,by),f'{i//6}:{(i*10)%60:02d}',font=f('mono',19),anchor='ls',fill='#c3a474')
        text=''.join(c for c in track['name'] if ord(c)<0x1f000)
        d.text((x+64,by),text,font=f('kai',24),anchor='ls',fill='#eee7d7')
        if text!=track['name']:
            d.text((x+67+round(f('kai',24).getlength(text)),by),track['name'][len(text):],font=f('emoji',21),anchor='ls',fill='#eee7d7')
    board.save(path,quality=94,subsampling=0,optimize=True)

def prove(press,pages,tracks,faces,out):
    out.mkdir(parents=True,exist_ok=True);shots=[]
    for i,t in enumerate(PROOF_TIMES):
        im=press.rgb(i*SEG+t);im.save(out/f'spread-{i+1:02d}.jpg',quality=94,subsampling=0);shots.append(im)
    overview(shots,tracks,faces,out/BOARD)
    for i,t in enumerate((9.88,10.,10.11,13.7,17.1,55.95,62.5,86.65,101.55,106.85,119.93)):
        press.rgb(t).resize((432,768),Image.Resampling.LANCZOS).save(out/f'check-{i:02d}.jpg',quality=90)

def choose_encoder(prefer):
    if prefer!='cpu':
        test=sp.run(['ffmpeg','-nostdin','-hide_banner','-loglevel','error','-f','lavfi','-i','color=s=256x256:r=1','-frames:v','1','-c:v','h264_nvenc','-f','null','-'],capture_output=True)
        if test.returncode==0:
            return ['-c:v','h264_nvenc','-preset','p6','-tune','hq','-rc','vbr','-cq','21','-b:v','5600k','-maxrate','8200k','-bufsize','12M','-rc-lookahead','18','-spatial-aq','1','-aq-strength','7','-bf','3','-forced-idr','1']
        if prefer=='nvenc':raise RuntimeError(test.stderr.decode(errors='replace'))
    return ['-c:v','libx264','-preset','fast','-crf','19','-maxrate','8200k','-bufsize','12M','-pix_fmt','yuv420p']

def chapter_tags(work,album,tracks):
    meta=work/'chapters.ffmeta';lst=[';FFMETADATA1',f'artist={album["artist"]}',f'album={album["album"]}']
    for i,m in enumerate(tracks):lst+=['[CHAPTER]','TIMEBASE=1/1000',f'START={i*10000}',f'END={(i+1)*10000}',f'title={i+1:02d} · {m["name"]}']
    meta.write_text('\n'.join(lst)+'\n',encoding='utf8');return meta

def source_mix(root,work,tracks,cuts):
    # Same sample-aligned 750 ms equal-power edits as v2; used only if its AAC is unavailable.
    sr=48000;half=18000;fade=2*half;length=len(tracks)*SEG*sr;mix=np.zeros((length,2),dtype='f8')
    env=np.linspace(0,math.pi/2,fade)[:,None]
    for i,(track,cut) in enumerate(zip(tracks,cuts,strict=True)):
        pre=half if i else 0;post=half if i<len(tracks)-1 else 0;n=SEG*sr+pre+post
        raw=sp.check_output(['ffmpeg','-nostdin','-v','error','-ss',f'{cut["start"]-pre/sr:.4f}','-t',f'{n/sr:.4f}','-i',str(root/'music'/(track['stem']+'.mp3')),'-ar',str(sr),'-ac','2','-f','f32le','pipe:1'])
        part=np.frombuffer(raw,dtype='<f4').reshape(-1,2).astype('f8')[:n]
        if pre:part[:fade]*=np.sin(env)
        if post:part[-fade:]*=np.cos(env)
        begin=i*SEG*sr-pre;mix[begin:begin+len(part)]+=part
    mix*=min(1.,.96/max(.000001,float(abs(mix).max())))
    pcm=np.clip(mix*8388607,-8388608,8388607).astype('<i4').view('u1').reshape(-1,2,4)[:,:,:3].tobytes()
    out=work/'mix.m4a';sp.run(['ffmpeg','-y','-v','error','-f','s24le','-ar','48000','-ac','2','-i','pipe:0','-c:a','aac','-b:a','256k','-movie_timescale','48000',str(out)],input=pcm,check=True);return out

def streams(path):return json.loads(sp.check_output(['ffprobe','-v','error','-show_streams','-show_format','-show_chapters','-of','json',str(path)]))

def check_movie(path,tracks):
    m=streams(path);v=next(s for s in m['streams'] if s['codec_type']=='video');a=next(s for s in m['streams'] if s['codec_type']=='audio')
    assert (v['width'],v['height'],v['codec_name'],v['pix_fmt'],v['r_frame_rate'],v['nb_frames'],v['color_space'])==(W,H,'h264','yuv420p','60/1','7200','bt709'),v
    assert (a['codec_name'],a['channels'],a['sample_rate'])==('aac',2,'48000') and abs(float(a['duration'])-120)<.025,a
    assert abs(float(m['format']['duration'])-120)<.002
    assert [(float(q['start_time']),float(q['end_time']),q['tags']['title']) for q in m['chapters']]==[(i*10,(i+1)*10,f'{i+1:02d} · {tr["name"]}') for i,tr in enumerate(tracks)]
    sp.run(['ffmpeg','-nostdin','-hide_banner','-v','error','-xerror','-i',str(path),'-map','0:v:0','-map','0:a:0','-f','null','-'],check=True)

def aac_hash(path):
    return sp.check_output(['ffmpeg','-nostdin','-v','error','-i',str(path),'-map','0:a:0','-c','copy','-f','hash','-hash','sha256','-']).strip()

def render(press,root,out,work,album,cfg,tracks,faces,prefer):
    out.mkdir(parents=True,exist_ok=True);movie=out/MOVIE;board=out/BOARD
    if movie.exists() or board.exists():raise FileExistsError('Existing v3 deliverable; choose an empty --out directory.')
    source=root/'output'/'preview'/cfg['outputName']
    if source.is_file():
        audio=source;print('AAC: stream copy from',source.name,flush=True)
    else:audio=source_mix(root,work,tracks,cfg['cuts'])
    press.listen(audio)
    meta=chapter_tags(work,album,tracks);enc=choose_encoder(prefer)
    built=work/'book.mp4';sheet=work/'board.jpg'
    args=['ffmpeg','-hide_banner','-loglevel','error','-y','-f','rawvideo','-pixel_format','nv12','-video_size',f'{W}x{H}','-framerate',str(FPS),'-i','pipe:0','-i',str(audio),'-f','ffmetadata','-i',str(meta),'-map','0:v:0','-map','1:a:0','-map_metadata','2','-map_chapters','2',*enc,'-g','120','-force_key_frames','expr:gte(t,n_forced*10)','-colorspace','bt709','-color_trc','bt709','-color_primaries','bt709','-color_range','tv','-c:a','copy','-metadata','title=愿终聚向远方 · 月相手记（竖屏试听）','-movie_timescale','48000','-movflags','+faststart',str(built)]
    print('Encoding:',enc[1],flush=True);start=time.monotonic()
    proc=sp.Popen(args,stdin=sp.PIPE)
    try:
        for n in range(len(tracks)*SEG*FPS):
            proc.stdin.write(press.nv12(n/FPS))
            if (n+1)%(SEG*FPS)==0:print(f'  {(n+1)//600:02}/12   {(n+1)/(time.monotonic()-start):.1f} fps',flush=True)
        proc.stdin.close()
        if proc.wait()!=0:raise RuntimeError('FFmpeg encoder did not finish.')
    finally:
        if proc.poll() is None:proc.kill();proc.wait()
    print('Checking all frames, 12 chapters and AAC packet hash…',flush=True);check_movie(built,tracks)
    digest=aac_hash(audio);assert digest==aac_hash(built),'AAC payload differs';print(digest.decode(),flush=True)
    shots=[]
    for i,t in enumerate(PROOF_TIMES):
        raw=sp.check_output(['ffmpeg','-nostdin','-v','error','-ss',f'{i*SEG+t:.3f}','-i',str(built),'-frames:v','1','-vf','scale=288:512:flags=lanczos','-pix_fmt','rgb24','-f','rawvideo','pipe:1'])
        shots.append(Image.frombytes('RGB',(288,512),raw))
    overview(shots,tracks,faces,sheet)
    # Only copy verified files; never replace a previous export.
    for a,b in ((sheet,board),(built,movie)):
        with a.open('rb') as src,b.open('xb') as dest:shutil.copyfileobj(src,dest,1024*1024)
    print('Finished:',movie,flush=True)

def main():
    ap=argparse.ArgumentParser(description=__doc__);ap.add_argument('--root',type=Path,default=HERE.parent);ap.add_argument('--out',type=Path)
    ap.add_argument('--work',type=Path,help='parent directory for a single isolated render job');ap.add_argument('--proofs',type=Path,help='only render proof stills here')
    ap.add_argument('--encoder',choices=('auto','cpu','nvenc'),default='auto');args=ap.parse_args();root=args.root.resolve(strict=True)
    album=data(root/'music'/'album.json');cfg=data(root/'scripts'/'preview_vertical_config.json');pages=data(HERE/'vertical_v3_pages.json');tracks=sorted(album['tracks'],key=lambda tr:tr['no'])
    assert len(pages)==len(cfg['cuts'])==len(tracks)==12 and (cfg['width'],cfg['height'],cfg['fps'],cfg['segmentSec'])==(W,H,FPS,SEG)
    faces=Faces(root);print('Lyric face:',faces.paths['song'],flush=True);press=Press(root,pages,tracks,cfg['cuts'],faces)
    try:
        if args.proofs:
            master=root/'output'/'preview'/cfg['outputName']
            if master.is_file():press.listen(master)
            prove(press,pages,tracks,faces,args.proofs);return
        out=args.out or root/'output'/'preview'
        parent=(args.work or (Path('D:/temp/codex')/root.name if os.name=='nt' else Path(tempfile.gettempdir())/root.name)).resolve();parent.mkdir(parents=True,exist_ok=True)
        job=Path(tempfile.mkdtemp(prefix='moonleaf-',dir=parent)).resolve(strict=True)
        try:render(press,root,out,job,album,cfg,tracks,faces,args.encoder)
        finally:
            actual=job.resolve(strict=True)
            if actual!=job or actual.parent!=parent or not actual.name.startswith('moonleaf-'):raise RuntimeError(f'Unsafe temporary path: {actual}')
            shutil.rmtree(actual)
    finally:press.ctx.release()

if __name__=='__main__':main()
