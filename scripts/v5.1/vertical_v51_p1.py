"""Render P1 V5.1. Usage: python vertical_v51_p1.py --root PROJECT --out EMPTY --work EMPTY."""
from pathlib import Path
import argparse,sys
p=argparse.ArgumentParser();p.add_argument('--root',type=Path,required=True);p.add_argument('--out',type=Path,required=True);p.add_argument('--work',type=Path,required=True);a=p.parse_args();root=a.root.resolve();sys.path.insert(0,str(root/'scripts'));import vertical_v5 as f
v=f.v;gl=f.gl
class Dissolve(f.Fixed):
    def __init__(self,*args):
        super().__init__(*args);c=self.ctx;self.hold=c.texture((1080,1920),4);self.fhold=c.framebuffer([self.hold]);self.out=c.texture((1080,1920),4);self.fout=c.framebuffer([self.out]);self.mix=c.program(vertex_shader=v.VERT,fragment_shader='''#version 330
out vec4 frag; uniform sampler2D a,b;uniform float amt;void main(){ivec2 p=ivec2(gl_FragCoord.xy);frag=mix(texelFetch(a,p,0),texelFetch(b,p,0),amt);}''');self.vm=c.vertex_array(self.mix,[]);self.mix['a']=0;self.mix['b']=1
    def frame(self,t):
        edge=round(t/10)*10;dt=t-edge
        if not (0<edge<120 and abs(dt)<.40):return super().frame(t)
        before=super().frame(min(t,edge-1/60));self.ctx.copy_framebuffer(self.fhold,before[1]);after=super().frame(max(edge,t));self.fout.use();self.hold.use(0);after[0].use(1);self.mix['amt']=v.ease((dt+.4)/.8);self.vm.render(gl.TRIANGLES,vertices=3);return self.out,self.fout
if __name__=='__main__':
    album=v.data(root/'music/album.json');tracks=sorted(album['tracks'],key=lambda t:t['no']);cfg=v.data(root/'scripts/preview_vertical_config.json');pages=v.data(root/'scripts/vertical_v3_pages.json');faces=v.Faces(root);press=Dissolve(tracks,pages,cfg,faces);v.MOVIE='P1-愿终聚向远方-v5.1-十二曲试听-120s.mp4';v.BOARD='P1-愿终聚向远方-v5.1-十二曲一览.jpg';a.work.mkdir(parents=True,exist_ok=True)
    try:v.render(press,root,a.out,a.work,album,cfg,tracks,faces,'auto')
    finally:press.ctx.release()
