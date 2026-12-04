"""V5.4.1 P2: render spectrum on the approved P2 master. Python + numpy + FFmpeg/NVENC.
Usage: python p2_full.py PROJECT WORK. Holds framing and timing; never replaces P1 or the master.
"""
from pathlib import Path
import numpy as np, subprocess as sp,sys,json,os,time,concurrent.futures as cf
P,W=map(lambda a:Path(a).resolve(),sys.argv[1:3]);W.mkdir(exist_ok=True,parents=True)
def one(d,pat):
 a=list(d.glob(pat)); assert len(a)==1,a;return a[0]
src=one(P/'output/v5.3','P2-*.mp4');ref=one(P/'output/v5.3','P1-*.mp4');name='P2-愿终聚向远方-v5.4.1-全专辑渐显手记与百柱频谱.mp4'
def read(q):return json.loads(q.read_text('utf-8-sig'))
book=read(P/'output/v5.3/审片参考/逐句与分页时间表.json');cuts=read(P/'scripts/preview_vertical_config.json')['cuts'];N=book[-1]['frame_end'];assert N==170098
ff=['ffmpeg','-v','error','-nostdin','-xerror','-n'];run=lambda a:sp.run(a,cwd=W,check=True)
def pcmfile(f,n):
 d=W/(n+'.pcm');
 if not d.is_file():run(ff+['-i',str(f),'-map','0:a:0','-ac','2','-ar','48000','-f','f32le',str(d)])
 return np.memmap(d,mode='r',dtype='<f4').reshape(-1,2)
audio=pcmfile(src,'p2');sample=pcmfile(ref,'p1');assert len(audio)>=N*800-800
edges=np.geomspace(16,23500,101);cent=np.sqrt(edges[:-1]*edges[1:]);banks=[]
for n,low,high in [(32768,0,96),(8192,96,420),(4096,420,1800),(1024,1800,30000)]:
 ids=np.where((cent>=low)&(cent<high))[0]; group=[]
 for j in ids:
  l,r=edges[j:j+2]*n/48000;k=np.arange(max(1,int(l)),int(np.ceil(r))+1);w=np.minimum(r,k+.5)-np.maximum(l,k-.5);group.append((j,k[w>0],w[w>0].astype('f')))
 banks.append((n,(.5-.5*np.cos(2*np.pi*np.arange(n)/n)).astype('f'),group))
def measure(pcm,fs):
 db=np.empty((len(fs),100),np.float32)
 for off in range(0,len(fs),64):
  f=fs[off:off+64];center=f*800+400
  for n,win,groups in banks:
   idx=center[:,None]+np.arange(-n//2,n//2);chunk=pcm[np.clip(idx,0,len(pcm)-1)];chunk[(idx<0)|(idx>=len(pcm))]=0;chunk*=win[None,:,None];fft=np.fft.rfft(chunk,axis=1);eng=(fft.real**2+fft.imag**2).sum(axis=2)*(2/(.75*n*n));
   for j,k,w in groups:db[off:off+len(f),j]=10*np.log10(1e-14+(eng[:,k]*w).sum(axis=1))
 return db
# The preview calibrated every sixth frame. Do not re-normalize quieter songs in the full movie.
cal=measure(sample,np.arange(0,7200,6));ceil=np.clip(np.sort(cal,axis=0)[int(.94*len(cal))],-33,-9);del cal
asshead="""[Script Info]
ScriptType: v4.00+
PlayResX: 1080
PlayResY: 1920
ScaledBorderAndShadow: yes
YCbCr Matrix: TV.709
[V4+ Styles]
Format: Name,Fontname,Fontsize,PrimaryColour,SecondaryColour,OutlineColour,BackColour,Bold,Italic,Underline,StrikeOut,ScaleX,ScaleY,Spacing,Angle,BorderStyle,Outline,Shadow,Alignment,MarginL,MarginR,MarginV,Encoding
Style: Bars,Arial,20,&H00FFFFFF,&H00FFFFFF,&H00000000,&H00000000,0,0,0,0,100,100,0,0,1,0,0,7,0,0,0,1
[Events]
Format: Layer,Start,End,Style,Name,MarginL,MarginR,MarginV,Effect,Text
"""
# Integer pixels in hero; 90% size in dock to clear both the 330px art and the right margin.
paths=[['' if h==0 else f'm {6*j} {55-h} l {6*j+5} {55-h} {6*j+5} 55 {6*j} 55 ' for h in range(56)] for j in range(100)]
def ts(j):
 u=(j*100+30)//60;return f'0:{u//6000:02}:{u//100%60:02}.{u%100:02}'
def ease(x):x=min(1,max(0,x));return x*x*(3-2*x)
def make_ass(i):
 q=book[i];a,b=q['frame_start'],q['frame_end'];tag=f'{i+1:02}'; file=W/(tag+'.ass');hbin=W/(tag+'.u8');
 if file.exists() and hbin.exists():return tag
 # Real neighbouring samples are used across tracks. Pre-roll also preserves the release envelope.
 first=max(0,a-90);db=measure(audio,np.arange(first,b));tar=np.clip((db-ceil+41)/44,0,1)**1.48;sm=np.zeros(100);rows=np.empty((b-a,100),'u1');
 for k,v in enumerate(tar):
  sm+=(v-sm)*np.where(v>sm,.76,.24)
  if k>=a-first:rows[k-a+first]=np.floor(55*sm+.5).astype('u1')
 rows.tofile(hbin);base=q['sample_start']/48000;opening=q['pages'][0]['start'];color=''.join(f'{round(.53*v+.47*w):02X}' for v,w in zip(cuts[i]['color'],[239,224,202])) ;color=color[4:]+color[2:4]+color[:2];
 with file.with_suffix('.building').open('w',encoding='ascii',newline='\n') as out:
  out.write(asshead)
  for j,r in enumerate(rows):
   t=(a+j)/60-base;left=j/60;rem=(b-a-j)/60;hero=t<opening;vis=ease((opening-t)/.30) if hero else ease((t-opening-1.02)/.30);vis*=ease(left/(.55 if i else .50))*ease(rem/(.55 if i<11 else 1.1));alpha=round(255-vis*(255-24));
   if alpha==255 or not r.any():continue
   pos='\\pos(386,1101)' if hero else '\\pos(454,465)\\fscx90\\fscy90';draw=''.join(path[h] for path,h in zip(paths,r));out.write(f'Dialogue: 0,{ts(j)},{ts(j+1)},Bars,,0,0,0,,{{\\an7{pos}\\bord0\\shad0\\1c&H{color}&\\alpha&H{alpha:02X}&\\p1}}{draw}\n')
 file.with_suffix('.building').rename(file);return tag

def render(i):
 q=book[i];a,b=q['frame_start'],q['frame_end'];tag=f'{i+1:02}';out=W/(tag+'.mp4');
 if out.exists():return
 # Seek immediately before the exact first frame; no duplicate/gap at concatenation.
 seek=f'{max(0,(a-.25)/60):.8f}';tmp=W/(tag+'.partial.mp4');run(ff+['-ss',seek,'-i',str(src),'-map','0:v:0','-an','-sn','-dn','-map_metadata','-1','-map_chapters','-1','-vf',f'setpts=N/(60*TB),ass={tag}.ass','-frames:v',str(b-a),'-fps_mode','passthrough','-c:v','h264_nvenc','-preset','p5','-tune','hq','-rc','vbr','-cq','17','-b:v','0','-g','120','-pix_fmt','yuv420p','-color_range','tv','-colorspace','bt709','-color_primaries','bt709','-color_trc','bt709','-video_track_timescale','60000',str(tmp)]);info=sp.check_output(['ffprobe','-v','error','-select_streams','v:0','-show_entries','stream=nb_frames','-of','csv=p=0',str(tmp)]);assert int(info.strip())==b-a;tmp.rename(out);print(f'Encoded {tag}/12',flush=True)
if __name__=='__main__':
 t=time.monotonic()
 with cf.ThreadPoolExecutor(2) as pool:
  jobs=[pool.submit(make_ass,i) for i in range(12)]
  for i,j in enumerate(jobs):j.result();print(f'Spectrum {i+1:02}/12 ready ({time.monotonic()-t:.0f}s)',flush=True);render(i)
 cat=W/'video.ffconcat';cat.write_text('ffconcat version 1.0\n'+''.join(f"file '{i+1:02}.mp4'\nduration {(q['frame_end']-q['frame_start'])/60:.9f}\n" for i,q in enumerate(book)),'ascii');run(ff+['-f','concat','-safe','1','-i',str(cat),'-i',str(src),'-map','0:v:0','-map','1:a:0','-map_metadata','1','-map_chapters','1','-c','copy','-movie_timescale','48000','-video_track_timescale','60000','-metadata','title=愿终聚向远方 · 全专辑渐显手记与百柱频谱 V5.4.1','-movflags','+faststart',str(W/name)]);print('MUXED',W/name,flush=True)
