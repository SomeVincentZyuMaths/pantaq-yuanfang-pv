from pathlib import Path
import sys,json,subprocess as sp,hashlib,shutil
from PIL import Image,ImageDraw
import numpy as np
r=Path(sys.argv[1]).resolve();w=Path(sys.argv[2]).resolve();sys.path.insert(0,str(r/'scripts'));import vertical_v3 as v
old=r/'output/v5.1';out=w/'exports';qa=out/'审片参考';qa.mkdir(exist_ok=True);t=v.data(w/'reading.json');assert t==v.data(old/'审片参考/阅读时间表.json');assert len(t)==12;files=[next(out.glob(f'P{i}*.mp4')) for i in (1,2)];prior=[next(old.glob(f'P{i}*.mp4')) for i in (1,2)];cuts=v.data(r/'scripts/preview_vertical_config.json')['cuts'];stats=[]
def shot(p,s,wh=(270,480)):
    raw=sp.check_output(['ffmpeg','-v','error','-nostdin','-ss',f'{s:.6f}','-i',str(p),'-frames:v','1','-vf',f'scale={wh[0]}:{wh[1]}:flags=area','-f','rawvideo','-pix_fmt','rgb24','-']);return np.frombuffer(raw,np.uint8).reshape(wh[1],wh[0],3)
for k,(new,prev) in enumerate(zip(files,prior)):
    m=v.streams(new);base=v.streams(prev);video=m['streams'][0];assert (video['codec_name'],video['pix_fmt'],video['width'],video['height'],video['r_frame_rate'],int(video['nb_frames']))==('h264','yuv420p',1080,1920,'60/1',(7200,170098)[k]);assert m['chapters']==base['chapters'];assert abs(float(m['format']['duration'])-float(base['format']['duration']))<.002;h=v.aac_hash(new);assert h==v.aac_hash(prev);stats.append({'file':new.name,'frames':video['nb_frames'],'seconds':m['format']['duration'],'aac_payload':h.decode()});print('Checked streams, chapters, AAC:',new.name,flush=True)
# Check every P2 presentation timestamp, every notes page, and compare the two encodes outside the changed panel.
pts=sorted(map(int,sp.check_output(['ffprobe','-v','error','-select_streams','v:0','-show_entries','packet=pts','-of','csv=p=0',str(files[1])]).decode().splitlines()));assert len(pts)==170098 and all(z==i*1000 for i,z in enumerate(pts));md=[];mdold=[];patches=[];margins=[];pre=[];snaps=[]
for i,tr in enumerate(t):
    base=tr['sample_start']/48000
    for j,page in enumerate(tr['pages']):
        sec=base+(page['start']+page['end'])/2;orig=shot(prior[1],sec);new=shot(files[1],sec);patch=new[147:307,27:246];med=np.median(patch,axis=(0,1));om=np.median(orig[147:307,27:246],axis=(0,1));assert max(abs(med-np.array([39,41,42])))<=6 and om.min()>175,(i,j,med,om);md.append(med.tolist());mdold.append(om.tolist());diff=abs(new.astype('f4')-orig.astype('f4'));err=float(np.mean(diff[:136]));margins.append(round(err,4));assert err<3,(i,j,err)
        if j==0:snaps.append(Image.fromarray(new))
    s=i*10+4.8;a=shot(files[0],s);b=shot(files[1],base+cuts[i]['start']+4.8);err=float(abs(a.astype('f4')-b.astype('f4')).mean());assert err<3,(i,err);pre.append(round(err,3))
assert len(md)==42
# Decode both files end-to-end; don't infer absence of corruption from probing headers.
for file in files:
    print('Fully decoding',file.name,flush=True);sp.run(['ffmpeg','-hide_banner','-nostdin','-v','error','-xerror','-hwaccel','cuda','-hwaccel_output_format','cuda','-i',str(file),'-map','0:v:0','-map','0:a:0','-f','null','-'],check=True)
canvas=Image.new('RGB',(1140,1600),'#1b1c1c');d=ImageDraw.Draw(canvas);F=v.Faces(r).get;d.text((20,24),'月相手记   /   深色阅读页',font=F('song',35),fill='#e1d8c9');d.text((1121,43),'V5.2    /    12 TRACKS',font=F('mono',23),fill='#ad9e84',anchor='rm')
for i,im in enumerate(snaps):canvas.paste(im,(16+284*(i%4),95+500*(i//4)))
canvas.save(qa/'P2-十二曲深色页实帧.jpg',quality=94,subsampling=0);shutil.copyfile(w/'reading.json',qa/'阅读时间表.json');shutil.copyfile(old/'P2-曲目时间轴.txt',out/'P2-曲目时间轴.txt');report={'outputs':stats,'full_decode':True,'twelve_chapters_match_v51':True,'all_42_pages_verified':True,'p2_background_rgb_median':np.median(md,axis=0).tolist(),'prior_background_rgb_median':np.median(mdold,axis=0).tolist(),'max_outside_panel_mean_error':max(margins),'p1_to_full_excerpt_mean_errors':pre,'all_full_pts_uniform':True};(qa/'验收.json').write_text(json.dumps(report,ensure_ascii=False,indent=2),'utf8');print(json.dumps(report,ensure_ascii=False),flush=True)
