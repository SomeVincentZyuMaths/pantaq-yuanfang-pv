"""P2 album book. See V5.1 delivery report and v51_audio.py for preparation; invoke with --root, --work, [--proof]."""
import sys,argparse,json,math,subprocess as sp,hashlib,time
from pathlib import Path
from bisect import bisect_right
from PIL import Image,ImageDraw
import numpy as np,moderngl as gl
sys.path.insert(0,str(Path(sys.argv[sys.argv.index('--root')+1]).resolve()/'scripts/v5.1'))
from v51_pages import layouts
from v53_pages import schedule,notes,card
from v51_lyrics import texture as lyrictex,read_rows
from v51_carrier import Writer
ap=argparse.ArgumentParser();ap.add_argument('--root',type=Path,required=True);ap.add_argument('--work',type=Path,required=True);ap.add_argument('--proof',action='store_true');ap.add_argument('--pilot',action='store_true');args=ap.parse_args();root=args.root.resolve();work=args.work.resolve();sys.path.insert(0,str(root/'scripts'));import vertical_v3 as v
from vertical_v41 import artwork
FS='''#version 330
out vec4 f;uniform sampler2D hero,dock,art,c1,c2,ly,adj;uniform float opening,change,swap,fadeout,alpha,cursor,glyphs,voice;uniform vec3 accent;
void main(){vec2 p=gl_FragCoord.xy;ivec2 ip=ivec2(p);vec3 col=mix(texelFetch(hero,ip,0).rgb,texelFetch(dock,ip,0).rgb,opening);vec2 top=mix(vec2(82,166),vec2(82,190),opening);float side=mix(916.,330.,opening);vec2 uv=(p-top)/side;
if(all(greaterThanEqual(uv,vec2(0)))&&all(lessThan(uv,vec2(1))))col=texture(art,uv).rgb;
vec2 cp=p-vec2(82,535);if(opening>0. && all(greaterThanEqual(cp,vec2(0))) && all(lessThan(cp,vec2(916,765)))){vec3 a=texelFetch(c1,ivec2(cp),0).rgb,b=texelFetch(c2,ivec2(cp),0).rgb;col=mix(col,mix(a,b,change),opening);}
vec2 lp=p-vec2(82,1368);if(glyphs>0. && all(greaterThanEqual(lp,vec2(0)))&&all(lessThan(lp,vec2(916,263)))){vec2 l=texelFetch(ly,ivec2(lp),0).rg;float delta=cursor-l.g*glyphs;vec3 ink=mix(vec3(.68,.655,.60),vec3(.955,.92,.85),smoothstep(-.12,.36,delta));ink=mix(ink,accent,voice*(1.-smoothstep(.10,1.10,abs(delta-.05))));col=mix(col,ink,l.r*alpha);}
if(swap>0.)col=mix(col,texelFetch(adj,ip,0).rgb,swap);f=vec4(col*(1.-fadeout),1.);}'''
class Press:
    def __init__(self):
        self.ctx=c=gl.create_standalone_context(require=330);self.pr=c.program(vertex_shader=v.VERT,fragment_shader=FS);self.va=c.vertex_array(self.pr,[]);self.pack=c.program(vertex_shader=v.VERT,fragment_shader=v.PACK);self.vp=c.vertex_array(self.pack,[]);self.pack['picture']=0
        for i,name in enumerate('hero dock art c1 c2 ly adj'.split()):self.pr[name]=i
        def targ(size):tx=c.texture(size,4);return tx,c.framebuffer([tx])
        self.screen=targ((1080,1920));self.nv=targ((270,2880));self.empty=c.texture((1,1),2,b'\0\0');self.res=[]
    def newtex(self,im,mip=False,keep=False):
        tx=self.ctx.texture(im.size,3,im.tobytes(),alignment=1);tx.repeat_x=tx.repeat_y=False
        if mip:tx.build_mipmaps();tx.filter=(gl.LINEAR_MIPMAP_LINEAR,gl.LINEAR)
        if not keep:self.res.append(tx)
        return tx
    def load(self,i):
        for q in self.res:q.release()
        self.res=[];self.i=i;n=i+1;self.tl=timeline[i];self.dur=(self.tl['sample_end']-self.tl['sample_start'])/48000;self.N=self.tl['frame_end']-self.tl['frame_start']; self.offset=self.tl['frame_start']/60-self.tl['sample_start']/48000
        self.hh,self.dd,_,tone=layouts(bg,n,tracks[i],cfg['cuts'][i],faces,raws[i]);self.hero=self.newtex(self.hh);self.dock=self.newtex(self.dd);self.art=self.newtex(raws[i],True);self.pr['accent']=tuple(z/255 for z in tone)
        self.spans=schedule(n,self.dur,parts[n],root,tracks[i]);self.starts=[s['start'] for s in self.spans];self.cards=[self.newtex(card(s,n,tracks[i],faces,tone)) for s in self.spans];self.cues=read_rows(root/'lyric'/(tracks[i]['stem']+'.yrc'));self.times=[q['start']-.055 for q in self.cues]; self.ly=[]
        for q in self.cues:
            tx=lyrictex(self.ctx,q,faces);self.ly.append(tx);self.res.append(tx)
        # Adjacent scenes cross from the actual complete outgoing notes to the incoming hero.
        last=self.dd.copy();last.paste(raws[i].resize((330,330),Image.Resampling.LANCZOS),(82,190));last.paste(card(self.spans[-1],n,tracks[i],faces,tone),(82,535));self.stills[i].release();self.stills[i]=self.newtex(last,keep=True)
        self.last=None
    def state(self,j):
        t=max(0,j/60+self.offset);i=self.i
        k=max(0,bisect_right(self.starts,t)-1);s=self.spans[k];first=s['start'];end=s['end'];cont=k>0 and abs(self.spans[k-1]['end']-first)<.001;nxt=k+1<len(self.spans) and abs(self.spans[k+1]['start']-end)<.001
        opening=v.ease((t-self.starts[0])/1.12);idx1=idx2=k;sw=0.
        if k and t<first+.55:idx1=k-1;sw=v.ease((t-first)/.55)
        # When fully closed the dock textures are irrelevant, but bind valid ones.
        qidx=bisect_right(self.times,t)-1;num=0;cursor=0.;voice=0.;alpha=0.;glyph=self.empty
        if qidx>=0:
            q=self.cues[qidx];nextstart=self.times[qidx+1] if qidx+1<len(self.cues) else self.dur;end=min(nextstart,q['end']+.32);alpha=v.ease((t-(q['start']-.055))/.10)*v.ease((end-t)/.16)
            if alpha>0:
                num=len(q['chars']);glyph=self.ly[qidx];g=bisect_right(q['onsets'],t)-1
                if q['flat']:cursor=num+2.
                elif g>=0:
                    _,a,b=q['chars'][g];cursor=g+v.sat((t-a)/max(.001,b-a));voice=1-v.ease((t-b)/.18)
                    if g==num-1:cursor+=1.3*v.sat((t-b)/.25)
                else:cursor=-1.
        swap=0.;adj=i;fade=0.;dist=(self.N-j)/60
        if i and j<33:adj=i-1;swap=1-v.ease(.5+j/66)
        elif i<11 and dist<.55:adj=i+1;swap=v.ease((.55-dist)/1.10)
        if i==11 and dist<1.1:fade=v.ease(1-dist/1.1)
        if i==0 and j<30:fade=1-v.ease(j/30)
        # Sub-pixel cursor quantization collapses identical held frames but never changes their PTS.
        key=(idx1,idx2,round(opening,5),round(sw,5),qidx if num else -1,int(num),round(cursor*80)/80,round(voice,3),round(alpha,4),adj,round(swap,6),round(fade,5));return key,glyph
    def draw(self,j,force=False,rgb=False):
        key,glyph=self.state(j)
        if not force and key==self.last:return None
        self.last=key;i1,i2,op,pg,_,num,cur,voice,alpha,adj,swap,fade=key
        for name,val in [('opening',op),('change',pg),('glyphs',float(num)),('cursor',cur),('voice',voice),('alpha',alpha),('swap',swap),('fadeout',fade)]:self.pr[name]=val
        for unit,tx in enumerate([self.hero,self.dock,self.art,self.cards[i1],self.cards[i2],glyph,self.stills[adj]]):tx.use(unit)
        self.screen[1].use();self.ctx.viewport=(0,0,1080,1920);self.va.render(gl.TRIANGLES,vertices=3)
        if rgb:return Image.frombytes('RGB',(1080,1920),self.screen[1].read(components=3,alignment=1))
        self.nv[1].use();self.ctx.viewport=(0,0,270,2880);self.screen[0].use(0);self.vp.render(gl.TRIANGLES,vertices=3);return self.nv[1].read(components=4,alignment=1)

def main():
    global timeline,tracks,cfg,faces,parts,bg,raws
    album=v.data(root/'music/album.json');tracks=sorted(album['tracks'],key=lambda tr:tr['no']);cfg=v.data(root/'scripts/preview_vertical_config.json');faces=v.Faces(root);timeline=v.data(work/'timeline.json');parts=notes(root,faces);assert len(tracks)==len(timeline)==12
    rng=np.random.default_rng(5);noise=np.clip(rng.normal(0,1.25,(1920,1080)),-4,4).astype('int16');bg=Image.fromarray((np.array([28,29,29])+noise[...,None]).astype('uint8'));ref=Image.open(root/'local-assets/cover-official.jpg').convert('RGB');raws=[];p=Press();p.stills=[]
    for i,tr in enumerate(tracks):
        n=i+1;pic=artwork(ref,root/f'local-assets/v4.1/{n:02}.png',n) if n in (5,11) else Image.open(root/f'local-assets/v5/{n:02}.png').convert('RGB');raws.append(pic);_,_,still,_=layouts(bg,n,tr,cfg['cuts'][i],faces,pic);p.stills.append(p.newtex(still,keep=True))
    folder=work/'parts';folder.mkdir(exist_ok=True);audit=[];thumbs=[];enc=['-c:v','h264_nvenc','-preset','p4','-tune','hq','-rc','vbr','-cq','20','-b:v','5500k','-maxrate','9500k','-bufsize','16M','-spatial-aq','1','-aq-strength','7','-bf','2','-g','120','-forced-idr','1'];start=time.monotonic()
    for i,tr in enumerate(tracks):
        n=i+1;p.load(i);dest=folder/f'{n:02}.mp4';assert all(s['end']-s['start']>1 for s in p.spans),p.spans; audit.append(dict(no=n,title=tr['name'],lyric_rows=len(p.cues),line_only=sum(q['flat'] for q in p.cues),pages=p.spans,**{k:v for k,v in p.tl.items() if k not in ('no','name')}));print(n,tr['name'],p.N,'frames,',len(p.spans),'pages,',len(p.cues),'lyric lines',flush=True)
        if args.pilot:
            from v53_pilot import clip
            clip(p,root,work,n);continue
        if args.proof:
            selected=p.spans[-1];t=p.dur-6;im=p.draw(round(t*60),True,True);im.thumbnail((270,480));thumbs.append(im)
            if n in (1,2,3,5,9,12):
                for name,t in [('first',p.starts[0]+1.3),('last',p.dur-4)]:p.draw(round(t*60),True,True).resize((540,960),Image.Resampling.LANCZOS).save(work/f'proof-{n:02}-{name}.jpg',quality=94)
            continue
        if dest.exists():
            info=v.streams(dest);assert int(info['streams'][0]['nb_frames'])==p.N;continue
        tmp=folder/f'{n:02}.working.mp4';cmd=['ffmpeg','-hide_banner','-loglevel','error','-nostdin','-y','-analyzeduration','0','-probesize','4000000','-f','matroska','-i','pipe:0','-vf','fps=60:round=near,tpad=stop_mode=clone:stop_duration=0.1','-frames:v',str(p.N),*enc,'-color_range','tv','-colorspace','bt709','-color_primaries','bt709','-color_trc','bt709','-video_track_timescale','60000',str(tmp)];proc=sp.Popen(cmd,stdin=sp.PIPE);changes=0
        try:
            stream=Writer(proc.stdin,1080,1920)
            for j in range(p.N):
                pixels=p.draw(j,j in (0,p.N-1));
                if pixels is not None:stream.frame(j,pixels);changes+=1
            proc.stdin.close();assert proc.wait()==0
        finally:
            if proc.poll() is None:proc.kill();proc.wait()
        info=v.streams(tmp);assert int(info['streams'][0]['nb_frames'])==p.N;tmp.rename(dest);print(' encoded',changes,'distinct instants; elapsed',round(time.monotonic()-start,1),flush=True)
    if args.pilot:p.ctx.release();return
    auditfile=work/'reading.json';auditfile.write_text(json.dumps(audit,ensure_ascii=False,indent=2),'utf8');p.ctx.release()
    if args.proof:
        board=Image.new('RGB',(4*270,3*480));
        for i,im in enumerate(thumbs):board.paste(im,(i%4*270,i//4*480))
        board.save(work/'reader-proof.jpg',quality=93);return
    # Explicit segment durations avoid accumulated millisecond rounding in concat demuxer.
    cat=work/'video.ffconcat';cat.write_text('ffconcat version 1.0\n'+''.join(f"file 'parts/{i+1:02}.mp4'\nduration {(a['frame_end']-a['frame_start'])/60:.9f}\n" for i,a in enumerate(timeline)),'ascii');out=work/'exports';out.mkdir(exist_ok=True);movie=out/'P2-愿终聚向远方-v5.3-全专辑与渐显手记.mp4';sp.run(['ffmpeg','-v','error','-nostdin','-n','-f','concat','-safe','1','-i',str(cat),'-i',str(next((root/'output/v5.1').glob('P2*.mp4'))),'-f','ffmetadata','-i',str(work/'chapters.ffmeta'),'-map','0:v','-map','1:a','-map_metadata','2','-map_chapters','2','-c','copy','-movie_timescale','48000','-video_track_timescale','60000','-movflags','+faststart',str(movie)],check=True);print('muxed',movie,flush=True)
if __name__=='__main__':main()
