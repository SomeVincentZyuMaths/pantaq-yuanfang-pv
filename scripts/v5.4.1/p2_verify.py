"""Verify P2 packets/chapters, sampled visual layout, bars vs measured audio, full decode. Python numpy Pillow."""
from pathlib import Path
import sys,json,subprocess as sp,numpy as np,hashlib
from PIL import Image,ImageDraw
P,W=map(lambda s:Path(s).resolve(),sys.argv[1:3]);src=next((P/'output/v5.3').glob('P2*.mp4'));dst=next(W.glob('P2*.mp4'));book=json.loads((P/'output/v5.3/审片参考/逐句与分页时间表.json').read_text('utf-8-sig'));N=book[-1]['frame_end'];qa=W/'review';qa.mkdir(exist_ok=True)
def call(*a):return sp.check_output(list(map(str,a)))
def probe(f):return json.loads(call('ffprobe','-v','error','-show_streams','-show_chapters','-show_format','-of','json',f))
a,b=map(probe,(src,dst));assert b['chapters']==a['chapters'] and len(a['chapters'])==12
for k in ('time_base','nb_frames','width','height','r_frame_rate','start_time','duration','color_space','pix_fmt'):
 assert a['streams'][0][k]==b['streams'][0][k],(k,a['streams'][0][k],b['streams'][0][k])
assert b['format']['duration']==a['format']['duration'];assert int(b['streams'][0]['nb_frames'])==N
getpts=lambda f:np.fromstring(call('ffprobe','-v','error','-select_streams','v:0','-show_entries','packet=pts','-of','csv=p=0',f).decode().strip(),sep='\n',dtype=np.int64)
x=np.sort(getpts(dst));assert np.array_equal(x,np.arange(N)*1000),(np.where(x!=np.arange(N)*1000)[0][:10])
def aud(f):return call('ffmpeg','-v','error','-i',f,'-map','0:a:0','-c','copy','-f','hash','-hash','sha256','-').decode().strip()
h=aud(src);assert h==aud(dst);assert a['streams'][1]['duration_ts']==b['streams'][1]['duration_ts'] and a['streams'][1]['nb_frames']==b['streams'][1]['nb_frames']
print('PTS, all 12 chapter boundaries and AAC matched.',flush=True)
def frame(f,k):return np.frombuffer(call('ffmpeg','-v','error','-ss',f'{max(0,(k-.25)/60):.8f}','-i',f,'-map','0:v:0','-frames:v','1','-pix_fmt','rgb24','-f','rawvideo','pipe:1'),dtype=np.uint8).reshape(1920,1080,3)
stats=[]; shots=[]; labels=[]
for q in book:
 i=q['no'];a0,b0=q['frame_start'],q['frame_end'];heights=np.fromfile(W/f'{i:02}.u8',dtype='u1').reshape(b0-a0,100);start=int(round((q['sample_start']/48000+q['pages'][0]['start'])*60))-a0
 # ASS events have centisecond precision, as in P1: at 60 fps, frame 3k+1 displays the preceding measurement (at most one frame).
 # Pick an active frame of the actual track in each layout; also verify a late reading-page sample.
 for mode,lo,hi in [('hero',60,start-25),('dock',start+100,min(start+820,b0-a0-90)),('late',b0-a0-480,b0-a0-100)]:
  j=lo+int(np.argmax(heights[lo:hi].sum(axis=1)));expected=heights[j-int(j%3==1)];s=frame(src,a0+j);d=frame(dst,a0+j);diff=np.abs(d.astype(np.int16)-s);strong=(diff.max(axis=2)>35);xx,yy,scale=(386,1101,1) if mode=='hero' else (454,465,.9);ww,hh=round(600*scale),round(55*scale);mask=strong[yy:yy+hh,xx:xx+ww];xc=(np.arange(100)*6*scale+2.5*scale).astype(int);est=mask[:,xc].sum(axis=0);err=float(np.abs(est-expected*scale).mean());out=diff.copy();out[yy-4:yy+hh+5,xx-4:xx+ww+5]=0;outside=float(out.mean());notes=float(diff[537:1300,82:998].mean()) if mode!='hero' else None
  assert err<2.4,(i,mode,'bar height error',err);assert outside<3.5,(i,mode,'other pixels changed',outside);assert notes is None or notes<3.0,(i,mode,'notes',notes);stats.append(dict(no=i,layout=mode,frame=a0+j,bar_mean_error_px=round(err,3),non_spectrum_mean_rgb_error=round(outside,3)))
  if i in (2,7,12) and mode in ('hero','dock'):shots.append(Image.fromarray(d).resize((270,480),Image.Resampling.LANCZOS));labels.append(f'{i:02}  /  '+('COVER' if mode=='hero' else 'NOTES'))
 print(f'Frame-checked {i:02}/12',flush=True)
# Fades/transitions should never leave a bright stale bar on the departing card.
for k in [0,N-1]+[q['frame_start'] for q in book[1:]]:
 delta=np.abs(frame(src,k).astype(np.int16)-frame(dst,k));assert delta.mean()<3.5,(k,'transition');
sheet=Image.new('RGB',(3*270,2*508),'#191b1c');dr=ImageDraw.Draw(sheet)
for k,(im,label) in enumerate(zip(shots,labels)):
 x=(k//2)*270;y=(k%2)*508;sheet.paste(im,(x,y));dr.text((x+16,y+485),label,fill='#d6c4aa')
sheet.save(qa/'P2-大封面与手记频谱对照.jpg',quality=93,subsampling=0)
sp.run(['ffmpeg','-nostdin','-v','error','-xerror','-hwaccel','cuda','-hwaccel_output_format','cuda','-i',str(dst),'-map','0:v:0','-map','0:a:0','-f','null','-'],check=True)
report=dict(frames=N,duration=b['format']['duration'],chapters=12,width=1080,height=1920,fps=60,bands=100,range_hz=[16,23500],aac=h,full_decode=True,timing_verified=True,pages=sum(len(set((s['key'],s['page']) for s in q['pages'])) for q in book),reveals=sum(len(q['pages']) for q in book),checks=stats);(qa/'P2-验收.json').write_text(json.dumps(report,ensure_ascii=False,indent=2),'utf8');print('FULL DECODE OK',flush=True)
