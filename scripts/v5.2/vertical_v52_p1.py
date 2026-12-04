"""Two-minute V5.2 sampler. Render the actual P2 states at the twelve original audio offsets, with 0.8s visual dissolves."""
from PIL import Image
import numpy as np,subprocess as sp
import vertical_v52_p2 as b
v=b.v;root=b.root;work=b.work

def render():
    album=v.data(root/'music/album.json');b.tracks=sorted(album['tracks'],key=lambda x:x['no']);b.cfg=v.data(root/'scripts/preview_vertical_config.json');b.faces=v.Faces(root);b.timeline=v.data(work/'timeline.json');b.parts=b.notes(root,b.faces);rng=np.random.default_rng(5);noise=np.clip(rng.normal(0,1.25,(1920,1080)),-4,4).astype('int16');b.bg=Image.fromarray((np.array([28,29,29])+noise[...,None]).astype('uint8'));ref=Image.open(root/'local-assets/cover-official.jpg').convert('RGB');b.raws=[];p=b.Press();p.stills=[]
    for i,tr in enumerate(b.tracks):
        n=i+1;pic=b.artwork(ref,root/f'local-assets/v4.1/{n:02}.png',n) if n in (5,11) else Image.open(root/f'local-assets/v5/{n:02}.png').convert('RGB');b.raws.append(pic);_,_,still,_=b.layouts(b.bg,n,tr,b.cfg['cuts'][i],b.faces,pic);p.stills.append(p.newtex(still,keep=True))
    out=work/'exports';out.mkdir(exist_ok=True);movie=out/'P1-愿终聚向远方-v5.2-深色手记试听-120s.mp4';source=next((root/'output/v5.1').glob('P1*.mp4'));cmd=['ffmpeg','-v','error','-nostdin','-n','-f','rawvideo','-pix_fmt','nv12','-s','1080x1920','-r','60','-i','pipe:0','-i',str(source),'-map','0:v','-map','1:a:0','-map_chapters','1','-map_metadata','1',*v.choose_encoder('auto'),'-g','120','-force_key_frames','expr:gte(t,n_forced*10)','-color_range','tv','-colorspace','bt709','-color_primaries','bt709','-color_trc','bt709','-c:a','copy','-movie_timescale','48000','-movflags','+faststart',str(movie)];proc=sp.Popen(cmd,stdin=sp.PIPE);tail=[];count=0
    try:
        for i,cut in enumerate(b.cfg['cuts']):
            p.load(i);base=round(cut['start']*60-p.offset*60);cache=None
            def draw(j):
                nonlocal cache
                pixels=p.draw(base+j,force=cache is None)
                if pixels is not None:cache=pixels
                return cache
            if i:
                for k,old in enumerate(tail):
                    # Same NV12 byte alignment on both pages; blending includes chroma.
                    a=Image.frombuffer('L',(1080,2880),old);c=Image.frombuffer('L',(1080,2880),draw(k-24));proc.stdin.write(Image.blend(a,c,v.ease(k/48)).tobytes());count+=1
            for j in range(24 if i else 0,576 if i<11 else 600):proc.stdin.write(draw(j));count+=1
            tail=[draw(j) for j in range(576,624)] if i<11 else [];print('P1',i+1,count,flush=True)
        proc.stdin.close();assert proc.wait()==0 and count==7200
    finally:
        if proc.poll() is None:proc.kill();proc.wait()
        p.ctx.release()
    v.check_movie(movie,b.tracks);assert v.aac_hash(movie)==v.aac_hash(source);print('P1 validated',flush=True)
if __name__=='__main__':render()
