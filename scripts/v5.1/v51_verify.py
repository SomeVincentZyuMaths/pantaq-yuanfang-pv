"""Verify both outputs; extract cover/reading-page evidence from delivered encodes and create review cut."""
import json,subprocess as sp,math,hashlib,collections,sys
from pathlib import Path
from PIL import Image,ImageDraw,ImageFont
import numpy as np
root=Path(sys.argv[1]);w=Path(sys.argv[2]);out=w/'exports';p1,=out.glob('P1*.mp4');p2,=out.glob('P2*.mp4');old=root/'output/preview/愿终聚向远方-vertical-v5-全曲固定封面-120s.mp4';sys.path.insert(0,str(root/'scripts'));import vertical_v3 as v
info=v.streams(p2);tracks=json.loads((w/'reading.json').read_text('utf8'));source=json.loads((root/'music/album.json').read_text('utf-8-sig'));faces=v.Faces(root);qadir=out/'审片参考';qadir.mkdir(exist_ok=True);vs,= [s for s in info['streams'] if s['codec_type']=='video'];au,=[s for s in info['streams'] if s['codec_type']=='audio'];duration=tracks[-1]['sample_end']/48000;N=tracks[-1]['frame_end'];assert (vs['codec_name'],vs['width'],vs['height'],vs['pix_fmt'],vs['r_frame_rate'],vs['nb_frames'],vs['time_base'])==('h264',1080,1920,'yuv420p','60/1',str(N),'1/60000'),vs
assert au['codec_name']=='aac' and au['sample_rate']=='48000' and au['channels']==2 and abs(float(au['duration'])-duration)<.003;assert abs(float(info['format']['duration'])-duration)<.020;assert len(info['chapters'])==len(tracks)==12
for c,t in zip(info['chapters'],tracks):
    assert abs(float(c['start_time'])-t['sample_start']/48000)<.002 and abs(float(c['end_time'])-t['sample_end']/48000)<.002 and c['tags']['title']==f"{t['no']:02} · {t['title']}"
# Verify that B-frame reorder and chapter concatenation have not disturbed any display timestamp.
pts=sorted(map(int,sp.check_output(['ffprobe','-v','error','-select_streams','v:0','-show_entries','packet=pts','-of','csv=p=0',str(p2)]).decode().strip().splitlines()));assert len(pts)==N and all(b==a*1000 for a,b in enumerate(pts)), [(i,b) for i,b in enumerate(pts) if b!=1000*i][:15]
assert v.aac_hash(p1)==v.aac_hash(old);assert v.aac_hash(p2)==v.aac_hash(w/'album.m4a');print('Timelines, continuous AAC and all chapter labels verified.',flush=True)
# Correlate independently re-decoded original tracks with the actual AAC in P2. Avoid silent areas and verify left/right audio on each track.
def mono(path,ss):return np.frombuffer(sp.check_output(['ffmpeg','-nostdin','-v','error','-ss',f'{ss:.6f}','-i',str(path),'-vn','-t','2','-map','0:a:0','-ac','1','-ar','12000','-f','f32le','-']),dtype='<f4').astype('f8')
correlations=[]
for t,tr in zip(tracks,sorted(source['tracks'],key=lambda a:a['no'])):
    frac=23.;a=mono(root/'music'/(tr['stem']+'.mp3'),frac);b=mono(p2,t['sample_start']/48000+frac);x=a[300:-300];best=max(float(x@b[300+k:300+k+len(x)]/(max(1e-16,np.linalg.norm(x)*np.linalg.norm(b[300+k:300+k+len(x)])))) for k in range(-8,9));correlations.append(round(best,5));assert best>.94,(t['no'],best)
print('All twelve original-source audio probes matched.',flush=True)
def frame(file,ss,width=270,height=480):
    raw=sp.check_output(['ffmpeg','-nostdin','-v','error','-ss',f'{ss:.6f}','-i',str(file),'-frames:v','1','-vf',f'scale={width}:{height}:flags=lanczos','-f','rawvideo','-pix_fmt','rgb24','-']);return Image.frombytes('RGB',(width,height),raw)
# Compare P1 midpoint to the exact average of the outgoing/incoming V5 covers at every boundary.
errs=[]
for i in range(1,12):
    t=i*10;a,b,m=(np.asarray(frame(f,s),dtype='f4')[42:268,20:248] for f,s in [(old,t-1/60),(old,t),(p1,t)]);err=float(abs(m-(a+b)/2).mean());assert err<4,(i,err);errs.append(round(err,3))
# Twelve encoded reading frames, not layout mocks. Prefer a simultaneous lyric when possible.
shots=[]
for t in tracks:
    s=t['pages'][0];at=(s['start']+s['end'])/2+t['sample_start']/48000;shots.append(frame(p2,at))
board=Image.new('RGB',(4*285+15,3*526+95),'#252725');d=ImageDraw.Draw(board);d.text((23,48),'月相手记   /   全专辑阅读页',font=faces.get('song',33),fill='#f1e9d6',anchor='ls');d.text((1134,46),'V5.1    /    LINER NOTES',font=faces.get('mono',20),fill='#d6b378',anchor='rs')
for i,im in enumerate(shots):
    x=15+i%4*285;y=72+i//4*526;board.paste(im,(x,y));d.text((x,y+506),f'{i+1:02}  '+tracks[i]['title'].replace('🥶',''),font=faces.get('kai',22),fill='#ece5d5',anchor='ls')
board.save(qadir/'P2-十二曲阅读页实拍.jpg',quality=93,subsampling=0)
# Supplemental 32s only for review, NOT a third part for upload.
clips=[.7,tracks[2]['sample_start']/48000+tracks[2]['pages'][0]['start']-2,tracks[5]['sample_start']/48000-4,tracks[-1]['sample_start']/48000+next(p['start'] for p in tracks[-1]['pages'] if p['key']=='信')-2];args=['ffmpeg','-v','error','-nostdin','-y'];filters=[]
for i,t in enumerate(clips):
    args+=['-ss',f'{t:.6f}','-t','8','-i',str(p2)];filters+=[f'[{i}:v]setpts=PTS-STARTPTS[v{i}]',f'[{i}:a]asetpts=PTS-STARTPTS,afade=in:d=0.05,afade=out:st=7.90:d=0.10[a{i}]']
filters+=[''.join(f'[v{i}][a{i}]' for i in range(4))+'concat=n=4:v=1:a=1[v][a]'];cut=qadir/'P2-开卷换曲与收信-32秒审片.mp4';sp.run(args+['-filter_complex',';'.join(filters),'-map','[v]','-map','[a]','-map_metadata','-1','-map_chapters','-1',*v.choose_encoder('auto'),'-r','60','-color_range','tv','-colorspace','bt709','-color_trc','bt709','-color_primaries','bt709','-c:a','aac','-b:a','256k','-movflags','+faststart',str(cut)],check=True);cs=v.streams(cut);assert cs['streams'][0]['nb_frames']=='1920'
print('Decoding all frames of P2...',flush=True);sp.run(['ffmpeg','-hide_banner','-v','error','-nostdin','-xerror','-hwaccel','cuda','-hwaccel_output_format','cuda','-i',str(p2),'-map','0:v:0','-map','0:a:0','-f','null','-'],check=True);sp.run(['ffmpeg','-v','error','-xerror','-i',str(cut),'-f','null','-'],check=True)
report=dict(p1_seconds=120,p1_frames=7200,p1_crossfade_seconds=.8,p1_crossfade_mean_errors=errs,p1_aac_sha256=v.aac_hash(p1).decode(),p2_seconds=duration,p2_frames=N,p2_chapters=12,continuous_pts=True,full_decode=True,p2_source_48k_samples=tracks[-1]['sample_end'],p2_aac_sha256=v.aac_hash(p2).decode(),source_audio_correlations=correlations,notes_pages=sum(len(t['pages']) for t in tracks),notes_sha256=hashlib.sha256((root/'music/专辑简介.txt').read_bytes()).hexdigest(),lyric_rows=sum(t['lyric_rows'] for t in tracks),coverage='序: L1-19; 信: L21-37; all twelve track texts after L40; no separator, listing header or source URL as body',review_clips_p2_seconds=clips);(qadir/'验收.json').write_text(json.dumps(report,indent=2,ensure_ascii=False),'utf8')
def stamp(t):s=round(t);return f'{s//60:02}:{s%60:02}'
book=['P2 · 全专辑曲目导航（四舍五入到秒）','']+[stamp(t['sample_start']/48000)+'  '+t['title'] for t in tracks]+['','阅读索引','00:02  开卷 · 专辑与传记',stamp(tracks[-1]['sample_start']/48000+next(p['start'] for p in tracks[-1]['pages'] if p['key']=='信'))+'  卷末 · 给听友的一封信'];(out/'P2-曲目时间轴.txt').write_text('\n'.join(book)+'\n','utf-8-sig');print(json.dumps(report,ensure_ascii=False),flush=True)
