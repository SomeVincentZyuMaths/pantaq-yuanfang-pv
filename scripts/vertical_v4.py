"""Portrait v4, three offline pigment studies. Uses the v3 renderer and original assets; no network.
python scripts/vertical_v4.py --work D:/temp/codex/YOUR-PROJECT --out NEW_DIRECTORY
"""
import argparse, os, sys, shutil, tempfile, subprocess as sp, json
from pathlib import Path
from PIL import Image, ImageDraw
import moderngl as gl
from vertical_v4_art import plaza, earth

STEM='愿终聚向远方-vertical-v4'; FULL=STEM+'-120s-1080x1920-60fps.mp4'; SHORT=STEM+'-三曲先看-27s.mp4'; PAIRS=STEM+'-三曲原版对照.jpg'; BOARD=STEM+'-十二帧一览.jpg'
SHOTS=(('03','中央广场',25.6,'翼影与广场砖缝'),('05','小地球',44.4,'金色月牙里的蓝色地平线'),('11','重构',105.0,'断开的颜料重新接合'))
STUDY='''
uniform int studyNo;
vec3 pigmentStudy(vec2 uv){
    vec3 src=texture(art,uv).rgb;
    if(studyNo!=11) return src;
    // Cut across the direction of the existing palette knife, never across the profiles.
    float belt=uv.y+.53*uv.x;
    float mask=smoothstep(1.125,1.255,belt)*smoothstep(.660,.740,uv.y)*smoothstep(.34,.45,uv.x);
    float t=clamp(timeIn,0.,10.);
    float open=(.27+.73*smoothstep(.21,3.72,t))*(1.-smoothstep(6.58,9.68,t));
    float key=uv.x+.22*(uv.y-.84)+.011*sin(uv.y*30.)+.0035*sin(uv.y*85.)+.0018*sin(uv.y*198.);
    const float cuts[5]=float[5](.486,.600,.704,.822,.921);
    const vec2 pieces[6]=vec2[6](vec2(0.),vec2(-.012,.048),vec2(.024,-.052),vec2(-.021,.076),vec2(.014,-.043),vec2(0.));
    int k=0; float nearEdge=1.;
    for(int j=0;j<5;j++){k+=int(key>cuts[j]);nearEdge=min(nearEdge,abs(key-cuts[j]));}
    float lead=1.-.08*float(k);vec2 delta=pieces[k]*open*lead; delta*=smoothstep(.0,.095,min(1.-uv.y,1.-uv.x));
    vec3 moved=texture(art,clamp(uv-delta,vec2(.0005),vec2(.9995))).rgb;
    float crack=(1.-smoothstep(.001,.0058,nearEdge))*open;
    moved=mix(moved,src*.24+vec3(.035,.028,.021),crack*.90);
    return mix(src,moved,mask*min(1.,open*9.));
}
'''

def main():
    ap=argparse.ArgumentParser();ap.add_argument('--root',type=Path,default=Path(__file__).resolve().parent.parent);ap.add_argument('--out',required=True,type=Path);ap.add_argument('--work',required=True,type=Path);ap.add_argument('--proof',action='store_true');args=ap.parse_args();root=args.root.resolve();out=args.out.resolve();parent=args.work.resolve();out.mkdir(exist_ok=True,parents=True);parent.mkdir(exist_ok=True,parents=True)
    sys.path.insert(0,str(root/'scripts'));import vertical_v3 as v
    album=v.data(root/'music/album.json');cfg=v.data(root/'scripts/preview_vertical_config.json');pages=v.data(root/'scripts/vertical_v3_pages.json');tracks=sorted(album['tracks'],key=lambda m:m['no']);faces=v.Faces(root)
    v.MOVIE=FULL;v.BOARD=BOARD
    pages[2].update(focus=[.407,.575],span=.84,drift=[.034,-.025],caption='起翼  /  Lift');pages[4].update(focus=[.465,.605],span=.81,caption='地平  /  Horizon');pages[10].update(focus=[.745,.83],span=.64,drift=[.028,-.018],caption='重组  /  Reassembly')
    class Studies(v.Press):
        def __init__(self):
            super().__init__(root,pages,tracks,cfg['cuts'],faces);self.base=self.art
            original=(root/'scripts/vertical_v3.frag').read_text('utf8');needle='texture(art,cent+(pos-.5)*extent)';assert original.count(needle)==1
            shader=original.replace(needle,'pigmentStudy(cent+(pos-.5)*extent)').replace('void main(){',STUDY+'\nvoid main(){')
            self.vao.release();self.prog.release();self.prog=self.ctx.program(vertex_shader=v.VERT,fragment_shader=shader);self.vao=self.ctx.vertex_array(self.prog,[])
            for j,k in enumerate(('art','grain','typePage','lettering')):self.prog[k].value=j
            self.artworks={}
            with Image.open(root/'local-assets/cover-official.jpg') as f:
                ref=f.convert('RGB');assert ref.size==(1440,1440)
            for n,f in ((3,plaza),(5,earth)):
                pic=f(ref);tx=self.ctx.texture(pic.size,3,pic.tobytes(),alignment=1);tx.build_mipmaps();tx.filter=(gl.LINEAR_MIPMAP_LINEAR,gl.LINEAR);tx.repeat_x=tx.repeat_y=False;self.artworks[n]=tx
        def scene(self,i,t,b):
            self.art=self.artworks.get(i+1,self.base);self.prog['studyNo'].value=i+1;return super().scene(i,t,b)
    def shot(path,t):
        buf=sp.check_output(['ffmpeg','-v','error','-ss',f'{t:.3f}','-i',str(path),'-frames:v','1','-f','rawvideo','-pix_fmt','rgb24','-']);return Image.frombytes('RGB',(1080,1920),buf)
    press=Studies();job=Path(tempfile.mkdtemp(prefix='render-v4-',dir=parent)).resolve();prev=root/'output/preview/愿终聚向远方-120s-vertical-v3-1080x1920-60fps.mp4';audio=root/'output/preview'/cfg['outputName']
    try:
        if args.proof:
            press.listen(audio);imgs=[press.rgb(t) for _,_,t,_ in SHOTS];board=Image.new('RGB',(972,576));
            for j,im in enumerate(imgs):board.paste(im.resize((324,576),Image.Resampling.LANCZOS),(j*324,0))
            board.save(out/'proof.jpg',quality=93);return
        if any((out/k).exists() for k in (FULL,BOARD,SHORT,PAIRS)):raise FileExistsError('v4 files already exist')
        v.render(press,root,out,job,album,cfg,tracks,faces,'auto');master=out/FULL
        # Three 9s excerpts; cut inside each page rather than showing an unrelated half-wipe.
        args2=['ffmpeg','-v','error','-nostdin','-n'];filters=[]
        for j,t in enumerate((20.5,40.5,100.5)):
            args2+=['-ss',str(t),'-t','9','-i',str(master)];filters += [f'[{j}:v:0]setpts=PTS-STARTPTS[v{j}]',f'[{j}:a:0]asetpts=PTS-STARTPTS,afade=in:st=0:d=0.06,afade=out:st=8.91:d=0.09[a{j}]']
        filters+=['[v0][a0][v1][a1][v2][a2]concat=n=3:v=1:a=1[v][a]'];short=out/SHORT
        sp.run(args2+['-filter_complex',';'.join(filters),'-map','[v]','-map','[a]','-map_chapters','-1','-map_metadata','-1',*v.choose_encoder('auto'),'-r','60','-colorspace','bt709','-color_primaries','bt709','-color_trc','bt709','-c:a','aac','-b:a','256k','-movflags','+faststart',str(short)],check=True)
        si=v.streams(short);vs=next(s for s in si['streams'] if s['codec_type']=='video');aus=next(s for s in si['streams'] if s['codec_type']=='audio');assert (vs['width'],vs['height'],vs['nb_frames'],vs['r_frame_rate'])==(1080,1920,'1620','60/1') and abs(float(aus['duration'])-27)<.025
        sp.run(['ffmpeg','-v','error','-xerror','-i',str(short),'-map','0:v','-map','0:a','-f','null','-'],check=True)
        board=Image.new('RGB',(1360,1528),'#eee7d7');d=ImageDraw.Draw(board);F=faces.get
        d.text((46,42),'封面里的三首歌',font=F('song',50,600),fill='#292922');d.text((46,123),'月相手记   /   竖屏 V4 · 本地笔触试样',font=F('kai',29),fill='#675640');d.text((48,196),'V3  /  原版取景',font=F('small',25),fill='#514d44');d.text((699,196),'V4  /  原封面局部再创作',font=F('small',25),fill='#884825')
        for j,(no,title,t,note) in enumerate(SHOTS):
            y=250+413*j;d.text((48,y),f'{no}   {title}  ·  {note}',font=F('kai',34),fill='#292922');d.text((1314,y+8),f'{int(t)//60:02d}:{t%60:04.1f}',font=F('mono',23),anchor='ra',fill='#725b43')
            for k,path in enumerate((prev,master)):
                sc=shot(path,t);box={0:(247,215,1079,911),1:(104,200,993,923),2:(84,228,996,882)}[j];part=sc.crop(box);part.thumbnail((615,318),Image.Resampling.LANCZOS);x=48+k*653;d.rectangle((x,y+57,x+615,y+375),fill=('#1c272b','#dce0d4','#e4dcc8')[j]);board.paste(part,(x+(615-part.width)//2,y+57+(318-part.height)//2))
            d.line((48,y+398,1313,y+398),fill='#bbb09b')
        board.save(out/PAIRS,quality=94,subsampling=0);print('Verified full and three-song cut; comparison uses frames extracted from both MP4s.',flush=True)
    finally:
        press.ctx.release();actual=job.resolve(strict=True)
        if actual!=job or actual.parent!=parent or not actual.name.startswith('render-v4-'):raise RuntimeError('unsafe cleanup path')
        shutil.rmtree(actual)
if __name__=='__main__':main()