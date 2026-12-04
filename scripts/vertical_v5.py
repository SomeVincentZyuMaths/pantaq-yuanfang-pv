"""V5 fixed-camera portrait sampler. Run with --root PROJECT --out NEW_DIR --work TMP_DIR.
Assets: v5 raw edits, except 05/11 composited from local-assets/v4.1 as in v4.1.
Only the lower lyric ink changes within a track; no cover animation, crop, pulse or wipe.
"""
import argparse,hashlib,sys
from pathlib import Path
from bisect import bisect_right
import moderngl as gl
import numpy as np
from PIL import Image,ImageDraw
parser=argparse.ArgumentParser(description=__doc__);parser.add_argument('--root',type=Path,default=Path(__file__).resolve().parent.parent);parser.add_argument('--out',required=True,type=Path);parser.add_argument('--work',required=True,type=Path);parser.add_argument('--art',type=Path);parser.add_argument('--proof',action='store_true')
args=parser.parse_args(); root=args.root.resolve();sys.path.insert(0,str(root/'scripts'));import vertical_v3 as v
from vertical_v41 import artwork
names=['潜流','余火','广场孤灯','镜中弧光','蓝色地平','将触未触','绿蕨','守望之城','霜枝','折返之路','重组','同赴远方'];intro={1:('序曲','OVERTURE'),7:('间奏','INTERLUDE'),12:('尾声','CODA')}
shader='''#version 330
out vec4 frag;uniform sampler2D page,letters;uniform float glyphs,cursor,voice,alpha;uniform vec3 accent;
void main(){ivec2 px=ivec2(gl_FragCoord.xy);vec3 col=texelFetch(page,px,0).rgb;ivec2 lp=px-ivec2(82,1325);
if(glyphs>0. && all(greaterThanEqual(lp,ivec2(0))) && all(lessThan(lp,ivec2(910,332)))){vec2 letter=texelFetch(letters,lp,0).rg;float delta=cursor-letter.g*glyphs;vec3 ink=mix(vec3(.67,.64,.60),vec3(.96,.925,.86),smoothstep(-.15,.30,delta));ink=mix(ink,accent,(1.-smoothstep(.1,1.05,abs(delta-.05)))*voice);col=mix(col,ink,letter.r*alpha);}frag=vec4(col,1.);}'''
SIDE=916;X=82;Y=166;RECT=(X,Y,X+SIDE,Y+SIDE)
class Fixed:
    nv12=v.Press.nv12;rgb=v.Press.rgb
    def listen(self,audio):pass  # deliberately no audio-reactive effects
    def __init__(self,tracks,pages,cfg,faces):
        self.ctx=ctx=gl.create_standalone_context(require=330);print(ctx.info['GL_RENDERER'],flush=True);self.prog=ctx.program(vertex_shader=v.VERT,fragment_shader=shader);self.vao=ctx.vertex_array(self.prog,[]);self.prog['page']=0;self.prog['letters']=1
        self.pack=ctx.program(vertex_shader=v.VERT,fragment_shader=v.PACK);self.vpack=ctx.vertex_array(self.pack,[]);self.pack['picture']=0
        def target(size):tx=ctx.texture(size,4);return (tx,ctx.framebuffer(color_attachments=[tx]))
        self.packet=target((270,2880));self.target=target((1080,1920));self.empty=ctx.texture((1,1),2,b'\0\0');self.pages=[];self.cues=[];self.acc=[]
        art=args.art or root/'local-assets/v5';prior=root/'local-assets/v4.1';ref=Image.open(root/'local-assets/cover-official.jpg').convert('RGB');F=faces.get
        rng=np.random.default_rng(5);noise=np.clip(rng.normal(0,1.25,(1920,1080)), -4,4).astype('int16');bg=Image.fromarray((np.array([28,29,29])+noise[...,None]).astype('uint8'))
        for p,tr,cut in zip(pages,tracks,cfg['cuts'],strict=True):
            n=tr['no'];assert n==p['id']==cut['no'] and tr['id']==cut['id'];im=bg.copy();ink='#f3e9da';quiet='#c5bcb0';line='#5b5952';tone=tuple(round(.68*c+.32*t) for c,t in zip(cut['color'],(241,222,190))); self.acc.append(tuple(c/255 for c in tone));d=ImageDraw.Draw(im)
            def text(pos,txt,k,size,fill=ink,anchor='ls',weight=550):d.text(pos,txt,font=F(k,size,weight),fill=fill,anchor=anchor)
            text((X,111),'愿终聚向远方','song',42,weight=620);text((998,106),'   ×   '.join(tr['artists']),'small',28,quiet,'rs');d.line((X,139,998,139),fill=line,width=2)
            if n in (5,11):pic=artwork(ref,prior/f'{n:02}.png',n)
            else:pic=Image.open(art/f'{n:02}.png').convert('RGB')
            assert pic.width==pic.height;pic=pic.resize((SIDE,SIDE),Image.Resampling.LANCZOS);im.paste(pic,(X,Y));text((X,1147),f'PLATE   {n:02}   /   12','mono',24,tone);text((998,1147),names[n-1],'kai',31,quiet,'rs')
            name=tr['name'];stem=''.join(c for c in name if ord(c)<0x1f000);size=76;kind='roman' if stem.isascii() else 'song';text((X-3,1263),stem,kind,size,weight=630)
            if len(stem)!=len(name):text((X+int(F(kind,size,630).getlength(stem))+10,1262),name[len(stem):],'emoji',66,tone)
            d.line((X,1304,X+54,1304),fill=tone,width=3)
            if n in intro:
                zh,en=intro[n];text((X,1468),zh,'kai',83);text((X+3,1551),en,'italic',36,tone)
            for j in range(12):
                xx=X+77*j;d.line((xx,1720,xx+65,1720),fill=tone if j==n-1 else line,width=5 if j==n-1 else 2)
            text((X,1791),'月相手记','kai',32,quiet);text((998,1790),'ALBUM  STUDIES     /     VOL. 05','mono',22,quiet,'rs')
            tx=ctx.texture(im.size,3,im.tobytes(),alignment=1);self.pages.append(tx);self.cues.append(v.phrases(ctx,p,tr,cut,root,faces))
        assert len(self.pages)==12;print('lyric phrases:',sum(map(len,self.cues)),flush=True)
    def frame(self,t):
        i=min(11,int(t//10));s=t-10*i;pr=self.prog;self.target[1].use();self.ctx.viewport=(0,0,1080,1920);self.pages[i].use(0);q=self.cues[i];tex=self.empty;cursor=-1.;voice=0.;count=0;alpha=1.
        if q:
            k=max(0,bisect_right([a.start for a in q],s+.075)-1);a=q[k];tex=a.texture;count=len(a.glyphs);j=bisect_right(a.onsets,s)-1
            if j>=0:
                g=a.glyphs[j];cursor=j+v.sat((s-g.start)/(g.end-g.start));voice=1-v.ease((s-g.end)/.18)
                if j==count-1:cursor+=v.sat((s-g.end)/.25)*1.2
            if k:alpha=v.ease((s-a.start+.075)/.14)
            if k+1<len(q):alpha*=v.ease((q[k+1].start-.075-s)/.10)
        tex.use(1);pr['glyphs']=float(count);pr['cursor']=cursor;pr['voice']=voice;pr['alpha']=alpha;pr['accent']=self.acc[i];self.vao.render(gl.TRIANGLES,vertices=3);return self.target

def main():
    cfg=v.data(root/'scripts/preview_vertical_config.json');album=v.data(root/'music/album.json');tracks=sorted(album['tracks'],key=lambda t:t['no']);pages=v.data(root/'scripts/vertical_v3_pages.json');faces=v.Faces(root);pr=Fixed(tracks,pages,cfg,faces);args.out.mkdir(exist_ok=True,parents=True);args.work.mkdir(exist_ok=True,parents=True)
    try:
        shots=[];ids=[]
        for i in range(12):
            lo,mid,hi=(pr.rgb(i*10+x) for x in (.0,5.,599/60));h=[hashlib.sha256(z.crop(RECT).tobytes()).hexdigest() for z in (lo,mid,hi)];assert len(set(h))==1;ids.append(h[0]);shots.append(mid)
        assert len(set(ids))==12;print('12 distinct covers; each identical at first/middle/last frame.',flush=True)
        v.MOVIE='愿终聚向远方-vertical-v5-全曲固定封面-120s.mp4';v.BOARD='愿终聚向远方-vertical-v5-十二曲一览.jpg'
        if args.proof:v.overview(shots,tracks,faces,args.out/'proof.jpg')
        else:v.render(pr,root,args.out,args.work,album,cfg,tracks,faces,'auto')
    finally:pr.ctx.release()
if __name__=='__main__':main()
