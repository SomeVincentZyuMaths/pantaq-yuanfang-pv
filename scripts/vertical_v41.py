"""Portrait v4, three masked model-returned artwork studies. Uses the v3 renderer and original assets; no network.
python scripts/vertical_v41.py --work D:/temp/codex/YOUR-PROJECT --out NEW_DIRECTORY
"""
import argparse, os, sys, shutil, tempfile, subprocess as sp, json
from pathlib import Path
from PIL import Image, ImageDraw
import moderngl as gl
from PIL import ImageFilter, ImageChops
import numpy as np

STEM='愿终聚向远方-vertical-v4.1'; FULL=STEM+'-120s-1080x1920-60fps.mp4'; SHORT=STEM+'-三曲先看-27s.mp4'; PAIRS=STEM+'-三曲与V4对照.jpg'; BOARD=STEM+'-十二帧一览.jpg'
SHOTS=(('03','中央广场',25.6,'暮光石板与振翼'),('05','小地球',44.4,'金色月牙里的蓝色地平线'),('11','重构',105.0,'咬合的红白蓝刀痕'))
# Coordinates normalized to the official cover. Composite *only* the localized edits.
POLYS={3:[(0,.62),(.13,.67),(.23,.77),(.44,.815),(.55,.80),(.57,.83),(.36,.97),(.34,1),(0,1)],
       5:[(.26,.31),(.363,.305),(.36,.37),(.314,.405),(.348,.456),(.334,.50),(.354,.546),(.424,.563),(.44,.602),(.485,.619),(.525,.68),(.526,.748),(.395,.738),(.22,.568)],
       11:[(.336,1),(.452,.921),(.58,.845),(.70,.775),(.795,.724),(1,.635),(1,1)]}
def artwork(ref,path,n):
    raw=Image.open(path).convert('RGB').resize(ref.size,Image.Resampling.LANCZOS)
    scale=ref.width;mask=Image.new('L',ref.size);d=ImageDraw.Draw(mask)
    d.polygon([(round(x*scale),round(y*scale)) for x,y in POLYS[n]],fill=255)
    mask=mask.filter(ImageFilter.GaussianBlur(scale*(.018 if n==3 else .009)))
    if n==5:
        # Preserve both original profiles: replacement is confined to the original gold pigment.
        c=np.asarray(ref,dtype='f4');gold=np.clip((c[:,:,0]-c[:,:,2]-20)/42,0,1)*np.clip((c[:,:,1]-c[:,:,2]-8)/26,0,1)
        mask=ImageChops.multiply(mask,Image.fromarray((255*gold).astype('uint8')).filter(ImageFilter.GaussianBlur(1.5)))
    if n==3:
        # Retain the tiny existing hand-inscription at the foot of the painting.
        sig=Image.new('L',ref.size,255);ImageDraw.Draw(sig).rectangle((.191*scale,.963*scale,.362*scale,scale),fill=0)
        mask=ImageChops.multiply(mask,sig.filter(ImageFilter.GaussianBlur(scale*.006)))
    return Image.composite(raw,ref,mask)
def main():
    ap=argparse.ArgumentParser();ap.add_argument('--root',type=Path,default=Path(__file__).resolve().parent.parent);ap.add_argument('--out',required=True,type=Path);ap.add_argument('--work',required=True,type=Path);ap.add_argument('--art-dir',type=Path);ap.add_argument('--proof',action='store_true');args=ap.parse_args();root=args.root.resolve();out=args.out.resolve();parent=args.work.resolve();out.mkdir(exist_ok=True,parents=True);parent.mkdir(exist_ok=True,parents=True)
    sys.path.insert(0,str(root/'scripts'));import vertical_v3 as v
    album=v.data(root/'music/album.json');cfg=v.data(root/'scripts/preview_vertical_config.json');pages=v.data(root/'scripts/vertical_v3_pages.json');tracks=sorted(album['tracks'],key=lambda m:m['no']);faces=v.Faces(root)
    v.MOVIE=FULL;v.BOARD=BOARD;artdir=args.art_dir or root/'local-assets/v4.1'
    pages[2].update(focus=[.347,.716],span=.72,drift=[-.028,.041],caption='起翼  /  Lift');pages[4].update(focus=[.459,.569],span=.80,caption='地平  /  Horizon');pages[10].update(focus=[.723,.796],span=.65,drift=[.028,-.018],caption='重组  /  Reassembly')
    class Studies(v.Press):
        def __init__(self):
            super().__init__(root,pages,tracks,cfg['cuts'],faces);self.base=self.art
            self.artworks={}
            with Image.open(root/'local-assets/cover-official.jpg') as f:
                ref=f.convert('RGB');assert ref.size==(1440,1440)
            for n in (3,5,11):
                pic=artwork(ref,artdir/f'{n:02}.png',n);tx=self.ctx.texture(pic.size,3,pic.tobytes(),alignment=1);tx.build_mipmaps();tx.filter=(gl.LINEAR_MIPMAP_LINEAR,gl.LINEAR);tx.repeat_x=tx.repeat_y=False;self.artworks[n]=tx
        def scene(self,i,t,b):
            self.art=self.artworks.get(i+1,self.base);return super().scene(i,t,b)
    def shot(path,t):
        buf=sp.check_output(['ffmpeg','-v','error','-ss',f'{t:.3f}','-i',str(path),'-frames:v','1','-f','rawvideo','-pix_fmt','rgb24','-']);return Image.frombytes('RGB',(1080,1920),buf)
    press=Studies();job=Path(tempfile.mkdtemp(prefix='render-v4-',dir=parent)).resolve();prev=root/'output/preview/愿终聚向远方-vertical-v4-120s-1080x1920-60fps.mp4';audio=root/'output/preview'/cfg['outputName']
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
        d.text((46,42),'封面里的三首歌',font=F('song',50,600),fill='#292922');d.text((46,123),'月相手记   /   竖屏 V4.1 · 封面局部生图',font=F('kai',29),fill='#675640');d.text((48,196),'V4  /  本地笔触',font=F('small',25),fill='#514d44');d.text((699,196),'V4.1  /  模型编辑',font=F('small',25),fill='#884825')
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