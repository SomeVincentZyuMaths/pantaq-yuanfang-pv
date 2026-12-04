from pathlib import Path
import json,sys,subprocess as sp,hashlib,shutil
import numpy as np
from PIL import Image,ImageDraw
r,w=map(lambda x:Path(x).resolve(),sys.argv[1:]);sys.path[:0]=[str(r/'scripts'),str(r/'scripts/v5.1')];import vertical_v3 as v
from v53_pages import card,compact,notes
p1=next((r/'output/v5.3').glob('P1*.mp4'));prior1=next((r/'output/v5.1').glob('P1*.mp4'));out=w/'exports';p2=next(out.glob('P2*.mp4'));prior2=next((r/'output/v5.2').glob('P2*.mp4'));qa=out/'审片参考';qa.mkdir(exist_ok=True);book=v.data(w/'reading.json');tracks=sorted(v.data(r/'music/album.json')['tracks'],key=lambda q:q['no']);cuts=v.data(r/'scripts/preview_vertical_config.json')['cuts'];faces=v.Faces(r);spec=notes(r,faces)
def digest(p):
    with p.open('rb') as f:return hashlib.file_digest(f,'sha256').hexdigest()
assert digest(p1)==digest(prior1);m=v.streams(p2);prior=v.streams(prior2);assert m['chapters']==prior['chapters'] and len(m['chapters'])==12;vs=m['streams'][0];assert (vs['codec_name'],vs['width'],vs['height'],vs['time_base'],vs['nb_frames'],vs['r_frame_rate'])==('h264',1080,1920,'1/60000','170098','60/1');assert abs(float(m['format']['duration'])-float(prior['format']['duration']))<.002;h=v.aac_hash(p2);assert h==v.aac_hash(prior2);pts=sorted(map(int,sp.check_output(['ffprobe','-v','error','-select_streams','v:0','-show_entries','packet=pts','-of','csv=p=0',str(p2)]).decode().splitlines()));assert len(pts)==170098 and all(vv==1000*j for j,vv in enumerate(pts))
def take(p,at,ww=270,hh=480,crop=False):
    fl=('crop=916:765:82:535:exact=1,' if crop else '')+f'scale={ww}:{hh}:flags=area';raw=sp.check_output(['ffmpeg','-v','error','-ss',f'{at:.6f}','-i',str(p),'-frames:v','1','-vf',fl,'-f','rawvideo','-pix_fmt','rgb24','-']);return Image.frombytes('RGB',(ww,hh),raw)
def arr(x):return np.asarray(x,dtype='f4')
errs=[];hero=[];ends=[];board=[];shifts=[]
for n,t in enumerate(book,1):
    base=t['sample_start']/48000;duration=(t['sample_end']-t['sample_start'])/48000;ev=t['pages'];pages=spec[n];assert compact(''.join(e['added'] for e in ev))==compact(''.join(''.join(p['rows']) for p in pages));assert all(e['shown']==len(compact(''.join(e['rows']))) for e in ev if e['complete']);assert [e['page'] for e in ev if e['complete']]==list(range(1,len(pages)+1));assert ev[-1]['end']==duration and ev[-1]['start']+.55<=duration-12;gap=ev[0]['first_gap'];assert gap[0]<=ev[0]['start']<gap[1];tone=tuple(round(.68*c+.32*y) for c,y in zip(cuts[n-1]['color'],(241,222,190)));prev=None;oldpg=None
    # Before the first pen stroke the previous full-size hero layout must be intact (compare to its earlier, no-note source frame).
    a=arr(take(p2,base+ev[0]['start']-.8));b=arr(take(prior2,base+1.6));h_err=float(abs(a[40:266]-b[40:266]).mean());assert h_err<2.5,(n,'pre-note cover',h_err);hero.append(h_err)
    for i,e in enumerate(ev):
        after=min(e['end']-.22,e['start']+(1.4 if i==0 else .85));img=card(e,n,tracks[n-1],faces,tone);a=arr(img)
        if prev is not None and e['page']==oldpg:
            mask=(prev[90:,:,0]>100);diff=abs(prev[90:]-a[90:])[mask].mean();assert diff<.45,(n,i,diff);shifts.append(float(diff))
        prev=a;oldpg=e['page'];exp=arr(img.resize((229,191),Image.Resampling.BOX));got=arr(take(p2,base+after,229,191,True));err=float(abs(exp-got).mean());assert err<7,(n,i,err);errs.append(err)
    got=arr(take(p2,base+duration-1.4,229,191,True));delta=float(abs(exp-got).mean());assert delta<7,(n,'terminal page',delta);ends.append(delta);board.append(take(p2,base+duration-3))
print('Verified 12 silent starts, all additions, stationary old text, all final pages and source text.',flush=True)
# Five shots including the real final six seconds, not a mock-up or extra submission part.
def tm(n,func):q=book[n-1];return q['sample_start']/48000+func(q['pages'])
clips=[(tm(2,lambda p:p[0]['start']-2),8),(tm(5,lambda p:p[1]['start']-2),8),(tm(9,lambda p:next(s['start'] for s in p if s['page']==2)-2),8),(tm(12,lambda p:p[-1]['start']-2),6),((170098-360)/60,6)];cmd=['ffmpeg','-v','error','-nostdin','-y'];filters=[]
for j,(at,dur) in enumerate(clips):
    cmd+=['-ss',f'{at:.6f}','-t',str(dur),'-i',str(p2)];filters+=[f'[{j}:v]setpts=PTS-STARTPTS[v{j}]',f'[{j}:a]asetpts=PTS-STARTPTS,afade=in:d=0.05,afade=out:st={dur-.10:.2f}:d=0.10[a{j}]']
filters+=[''.join(f'[v{i}][a{i}]' for i in range(5))+'concat=n=5:v=1:a=1[v][a]'];review=qa/'P2-起笔添句翻页与曲终-36秒审片.mp4';sp.run(cmd+['-filter_complex',';'.join(filters),'-map','[v]','-map','[a]','-map_metadata','-1','-map_chapters','-1',*v.choose_encoder('auto'),'-r','60','-colorspace','bt709','-color_primaries','bt709','-color_trc','bt709','-c:a','aac','-b:a','256k','-movflags','+faststart',str(review)],check=True);assert v.streams(review)['streams'][0]['nb_frames']=='2160'
sheet=Image.new('RGB',(1152,1622),'#202222');dr=ImageDraw.Draw(sheet);dr.text((22,20),'曲终的十二页   /   月相手记',font=faces.get('song',39),fill='#e9e0d0');dr.text((1133,52),'V5.3  /  END PLATES',font=faces.get('mono',22),fill='#c0ad90',anchor='rs');
for i,im in enumerate(board):
    x=18+(i%4)*284;y=90+(i//4)*508;sheet.paste(im,(x,y));dr.text((x,y+485),f'{i+1:02}   '+tracks[i]['name'].replace('🥶',''),font=faces.get('kai',18),fill='#e0d8c8')
sheet.save(qa/'十二首曲尾-实帧总览.jpg',quality=94,subsampling=0)
for f in (p1,p2,review):
    print('Decoding:',f.name,flush=True);sp.run(['ffmpeg','-nostdin','-v','error','-xerror','-hwaccel','cuda','-hwaccel_output_format','cuda','-i',str(f),'-map','0:v:0','-map','0:a:0','-f','null','-'],check=True)
def stamp(s):i=round(s);return f'{i//60:02}:{i%60:02}'
chap=['P2 · 全专辑曲目导航（秒）','']+[stamp(t['sample_start']/48000)+'  '+t['title'] for t in book]+['','手记索引',stamp(book[0]['pages'][0]['start'])+'  开卷 · 专辑与传记',stamp(tm(12,lambda p:next(e['start'] for e in p if e['key']=='信')))+'  卷末 · 给听友的一封信'];(out/'P2-曲目时间轴.txt').write_text('\n'.join(chap)+'\n','utf-8-sig');shutil.copyfile(w/'reading.json',qa/'逐句与分页时间表.json');report=dict(p1_sha256=digest(p1),p1_byte_identical_v51=True,p2_aac=h.decode(),p2_source_duration=m['format']['duration'],p2_frames=len(pts),chapters=12,total_pages=sum(len(q) for q in spec.values()),reveals=len(errs),max_page_frame_error=round(max(errs),3),max_old_text_shift=round(max(shifts),5),minimum_final_full_hold=round(min(t['pages'][-1]['end']-t['pages'][-1]['start']-.55 for t in book),3),verified_full_decode=True,clips=clips);(qa/'验收.json').write_text(json.dumps(report,indent=2,ensure_ascii=False),'utf8');print(report,flush=True)
